"""Media generator. Entry point: `python -m semasa.media_generator` (see .github/workflows/media.yml).

A run first hands any `new` ideas to the idea writer (semasa.ideas: Flow A), then takes
`pending` rows from media_generations, oldest first. Three modes:

  prompt    words only. An image comes straight from the words; a video is a still made
            from the words first, then animated from that still.
  recreate  a reference picture. The bot READS it first (VISION_MODEL describes it, and the
            description is stored in `reference_read`), then makes a new one:
              * Flow B, Wan's own reference: the picture itself goes to the image-edit /
                image-to-video model together with the words and the read;
              * Flow A, a picture found on a news page (meta.flow = "A"): only the READ goes
                forward and the picture is made from words. A publisher's photograph is
                somebody else's work — describing it and drawing afresh is a new picture;
                feeding the pixels to an edit model is a copy of theirs.
  slides    carousel slides drawn here from words (semasa.slides): no provider, no key, no
            cost. meta.slides is the snapshot of the words; the pictures are meta.slide_urls.

The result goes to bucket `semasa-generated`; the public address is written back. A failure
is stored ON THE ROW, and the row goes back to `pending` until `attempts` reaches
MEDIA_MAX_ATTEMPTS. A row left `processing` by a runner that died is put back to `pending`
after MEDIA_STALE_MINUTES. Nothing here deletes a row or a file.

MEDIA_ONLY_ID (from a repository_dispatch payload) narrows the media step to one row.
"""

from __future__ import annotations

import hashlib
import io
import os
import re
import sys
import time
from datetime import UTC, datetime, timedelta
from typing import Any

import requests

from . import api_status, db
from .config import LLMSettings, MediaSettings, SupabaseSettings
from .llm import LLM
from .log import get_logger
from .providers import Generated, OutOfTime, Provider, ProviderError
from .providers.common import fetch_reference

log = get_logger("semasa.media")

READ_MAX_BYTES = 600_000   # the picture travels base64 inside one request; gateways cap bodies near 1 MiB

READ_SYSTEM = (
    "You describe a reference picture so that an image model can make a NEW picture from your words. "
    "Answer with one JSON object only."
)
READ_PROMPT = (
    "Describe this picture for re-creation. JSON keys: "
    '"description" (4 to 7 sentences: subject, setting, composition and camera angle, lighting, colour palette, style, mood), '
    '"subject" (a few words), "style" (a few words), '
    '"text_in_image" (any words printed in the picture, verbatim, or ""), '
    '"people" (true if a recognisable real person is shown), "brands" (logos or brand names visible, or []).'
)
FLOW_A_GUARD = (
    "Make a new, original picture. Do not copy any photograph. No logos, no watermarks, no brand names, "
    "no printed text, and no recognisable real person."
)


def make_provider(name: str, s: MediaSettings, store: Any = None) -> Provider:
    if name == "replicate":
        from .providers.replicate import ReplicateProvider
        return ReplicateProvider(s)
    if name == "openai":
        from .providers.openai_images import OpenAIProvider
        return OpenAIProvider(s)
    if name == "cloudflare":
        from .providers.cloudflare import CloudflareProvider
        return CloudflareProvider(s)
    if name == "gemini":
        if store is None:
            raise ProviderError("Gemini pictures need the store (its keys live there)", kind="request")
        return GeminiImageProvider(store)
    if name == "chatgpt":
        if store is None:
            raise ProviderError("ChatGPT pictures need the store (the login lives there)", kind="request")
        return ChatGPTImageProvider(store)
    raise ProviderError(f"unknown provider {name!r}", kind="request")


# --- image provider failover (feature C, 8 Nov 2026) -----------------------------------------------------------------
# The provider a row was given (or Tetapan's default) goes first. When it cannot do the job for a reason that is ITS
# problem (down, out of neurons or credits, a refused key, a model it no longer serves), the next provider with
# credentials takes the row; a refusal about the picture itself (safety, a bad prompt) is final, because every provider
# would say the same and a retry elsewhere only spends more. The row's meta records which provider actually drew.

PROVIDER_CAPS: dict[str, dict[str, bool]] = {      # what each provider can take, known without constructing it
    "cloudflare": {"video": False, "edits": True},
    "openai": {"video": True, "edits": True},
    "replicate": {"video": True, "edits": True},
    "gemini": {"video": False, "edits": False},
    "chatgpt": {"video": False, "edits": False},
}
FAILOVER_KINDS = ("transient", "auth", "limit", "unavailable", "model", "filter")
_CONTENT_RE = re.compile(r"safety|content[_ ]?policy|moderation|nsfw|sensitive|flagged|violat|disallowed|inappropriate|"
                         r"prohibited", re.I)
_AUTH_RE = re.compile(r"refused the (key|token)|\bnot set\b|must both be set|unauthori[sz]ed|invalid api key|api key not valid|"
                      r"forbidden|\b40[13]\b", re.I)
_LIMIT_RE = re.compile(r"used up|quota|rate.?limit|limit reached|too many requests|insufficient|billing|\bcredits?\b|paid plan|"
                       r"overage|capacity|\b429\b|exhausted|every gemini key failed|no gemini key|switched off", re.I)
_UNAVAILABLE_RE = re.compile(r"\b50[0234]\b|unavailable|overloaded|timed? ?out|timeout|could not reach|connection|"
                             r"without (a picture|image data)|no bytes|returned no|internal error|bad gateway", re.I)
_MODEL_RE = re.compile(r"model|not supported|unsupported|does not exist|not found|deprecated", re.I)


def error_kind(exc: BaseException) -> str:
    """What a provider's failure means for the ROW: one of FAILOVER_KINDS (another provider may draw it), "content" or
    "request" (every provider would refuse: final), or "time" (the run is out of time). "filter" is one provider's own coarse
    prompt filter (Cloudflare's NSFW check on a food picture): another provider does not share it, so it moves on."""
    kind = getattr(exc, "kind", "")
    if kind:
        return kind
    if isinstance(exc, OutOfTime):
        return "time"
    if isinstance(exc, (requests.Timeout, requests.ConnectionError, TimeoutError, ConnectionError)):
        return "transient"
    if isinstance(exc, requests.HTTPError):
        code = getattr(getattr(exc, "response", None), "status_code", None) or 0
        if code == 429:
            return "limit"
        if code >= 500:
            return "unavailable"
        if code in (401, 403):
            return "auth"
        if code == 404:
            return "model"
    text = str(exc)
    if _CONTENT_RE.search(text):
        return "content"
    if _AUTH_RE.search(text):
        return "auth"
    if _LIMIT_RE.search(text):
        return "limit"
    if _UNAVAILABLE_RE.search(text):
        return "unavailable"
    if _MODEL_RE.search(text):
        return "model"
    return "request"


def has_credentials(name: str, s: MediaSettings, store: Any = None) -> bool:
    if name == "cloudflare":
        return bool(s.cloudflare_account_id and s.cloudflare_token)
    if name == "openai":
        from . import ai_team
        return bool(s.openai_key) and (store is None or ai_team.slug_of(s.openai_base_url) not in ai_team.read_off(store))
    if name == "replicate":
        return bool(s.replicate_token)
    if name == "gemini":
        if store is None:
            return False
        try:
            from .gemini_images import Drawer
            return Drawer(store).ready()         # switched on for pictures (settings.gemini.images) and a usable key
        except Exception as exc:  # noqa: BLE001 - a Gemini that cannot be read is a Gemini that is not there
            log.info("Gemini pictures not considered (%s)", str(exc)[:120])
            return False
    if name == "chatgpt":
        if store is None:
            return False
        try:
            from . import chatgpt_login
            # the main login, or any extra picture account (supabase/095) that is on and not resting after a used-up allowance
            return bool(chatgpt_login.picture_logins(store))
        except Exception as exc:  # noqa: BLE001 - a login that cannot be read is a login that is not there
            log.info("ChatGPT pictures not considered (%s)", str(exc)[:120])
            return False
    return False


# Wan, 8 Nov 2026: "for image generate make cloudflare > KioskAPI > ChatGPT > Gemini". KiosAPI is the OpenAI-dialect gateway
# ("openai" here). Replicate is not in his list, so it comes last. A picture row carries the provider Tetapan stamped on it when
# it was queued ("openai"), which is a default and not a choice, so the order below is used unless the row says its provider
# was picked (meta.provider_explicit).
# Wan, 24 Nov 2026: "KioskAPI is the last choice to save credit - prioritize chatgpt then cloudflare then unsplashed then
# kioskapi". ChatGPT (his login, words only) first, Cloudflare's free tier second, and KiosAPI ("openai", paid per picture)
# LAST. Unsplash is a photograph, not a drawing: it stands between Cloudflare and KiosAPI for a slide's illustration only
# (illustrated.ORDER), never for a picture somebody asked to be drawn. A job with a reference picture skips ChatGPT and Gemini
# (words only) and starts at Cloudflare.
IMAGE_PRIORITY = ("chatgpt", "cloudflare", "gemini", "replicate", "openai")
VIDEO_PRIORITY = ("openai", "replicate")           # a film is not what Wan reordered: the two video makers, as they were


def pinned_picture_maker(store: Any) -> str:
    """"chatgpt" when the API tab pins the picture maker to Wan's ChatGPT login (settings.ai_team.pins.image_gen), else ""
    (Wan, 24 Nov 2026: "chatgpt auth CLI for image generation"). Only ChatGPT is handled here: a pin on another gateway is
    route_media's."""
    if store is None:
        return ""
    try:
        from . import ai_team
        pin = ai_team.read_pins(store).get("image_gen") or {}
    except Exception as exc:  # noqa: BLE001 - no pin is IMAGE_PRIORITY as it was
        log.info("picture pin not read (%s)", str(exc)[:120])
        return ""
    return "chatgpt" if str(pin.get("gateway") or "") == "chatgpt" else ""


def provider_chain(s: MediaSettings, first: str, *, kind: str = "image", needs_edit: bool = False,
                   store: Any = None, explicit: bool = True) -> list[str]:
    """Provider names in the order a row tries them: the one it was given first (always, so an explicit choice that
    cannot do the job still says so), then Tetapan's default, then the rest that have credentials and can take the job
    (a video needs a video provider, a reference picture an edit model). Each name once. `explicit` False: the row's provider
    was only a default, so IMAGE_PRIORITY alone decides the order (the providers without credentials are left out)."""
    out = [first] if explicit else []
    pinned = pinned_picture_maker(store) if kind == "image" else ""     # ChatGPT first when Wan pinned it; the rest still follow
    for name in (*((pinned,) if pinned else ()), *(VIDEO_PRIORITY if kind == "video" else IMAGE_PRIORITY), s.provider):
        name = (name or "").lower()
        if not name or name in out or name not in PROVIDER_CAPS:
            continue
        caps = PROVIDER_CAPS[name]
        if (kind == "video" and not caps["video"]) or (needs_edit and not caps["edits"]):
            continue
        if has_credentials(name, s, store):
            out.append(name)
    return out or [first]               # nobody has credentials: the default is named, so the error says what is missing


def get_provider(providers: dict[str, Provider], name: str, s: MediaSettings, store: Any = None,
                 deadline: float | None = None) -> Provider:
    if name not in providers:
        # two arguments for the three providers that always took two (callers and tests stand in for make_provider that way)
        providers[name] = make_provider(name, s, store) if name in ("gemini", "chatgpt") else make_provider(name, s)
    provider = providers[name]
    if hasattr(provider, "deadline"):
        provider.deadline = deadline        # waits end, and the paid job is cancelled, before GitHub kills the run
    return provider


class GeminiImageProvider:
    """Gemini's native image model as a picture provider (semasa.gemini_images.Drawer picks the key): words only."""

    name = "gemini"
    video = False
    edits = False

    def __init__(self, store: Any):
        from .gemini_images import Drawer
        self.drawer = Drawer(store)
        if not self.drawer.ready():
            raise ProviderError("Gemini pictures are off, or no Gemini key can be used right now", kind="limit")

    def generate(self, kind: str, reference_url: str, prompt: str, options: dict[str, Any]) -> Generated:
        raise ProviderError("Gemini draws from words only here: a reference picture goes to Cloudflare, OpenAI or Replicate",
                            kind="request")

    def generate_from_text(self, prompt: str, options: dict[str, Any]) -> Generated:
        from .gemini_images import GeminiError
        from .providers.cloudflare import content_type_of
        try:
            data = self.drawer.draw(prompt, resolution=str(options.get("resolution") or "square"))
        except GeminiError as exc:
            raise ProviderError(str(exc), kind="limit" if exc.limit else "unavailable") from exc
        return Generated(data, content_type_of(data), self.drawer.model, {"gemini_model": self.drawer.model})


class ChatGPTImageProvider:
    """Wan's ChatGPT login as a picture provider (chatgpt_login.Login.draw): words only, like Gemini.

    More than one account (Wan, 24 Nov 2026: "add multiple accounts to support image gen using chatgpt"): the main login is
    asked first, then each extra picture account (supabase/095). An account that says its allowance is used up rests and the
    next one draws (chatgpt_login.draw_any); only when none draws does the job go on to the next maker."""

    name = "chatgpt"
    video = False
    edits = False

    def __init__(self, store: Any):
        from . import chatgpt_login
        self.store = store
        self.logins = chatgpt_login.picture_logins(store)      # the main login first, then the extra picture accounts
        self.spent: set[str] = set()                           # accounts that failed in this run: not asked again
        if not self.logins:
            raise ProviderError("ChatGPT is not connected: log in on the API page", kind="auth")
        self.login = self.logins[0]

    def pinned_model(self) -> str:
        """The model of a picture-maker pin on ChatGPT (settings.ai_team.pins.image_gen), or "" when there is none."""
        try:
            from . import ai_team
            pin = ai_team.read_pins(getattr(self, "store", None)).get("image_gen") or {}
        except Exception:  # noqa: BLE001 - no pin is the saved model
            return ""
        return str(pin.get("model") or "") if pin.get("gateway") == "chatgpt" else ""

    def generate(self, kind: str, reference_url: str, prompt: str, options: dict[str, Any]) -> Generated:
        raise ProviderError("ChatGPT draws from words only here: a reference picture goes to Cloudflare, OpenAI or Replicate",
                            kind="request")

    def generate_from_text(self, prompt: str, options: dict[str, Any]) -> Generated:
        from . import chatgpt_login as cgl
        from .providers.cloudflare import content_type_of
        size = cgl.SIZES.get(str(options.get("resolution") or "square"), cgl.SIZES["square"])
        # the model Wan picked for the picture maker (a pin on ChatGPT with a model), else the login's saved one. Before
        # 24 Nov 2026 this drew with DEFAULT_MODEL whatever was saved, and then reported the saved one. A refused model still
        # falls over to the next the account allows (Login._with_model), and that one is saved.
        pinned = self.pinned_model()
        # a pinned PICTURE model (gpt-image-2...) is the image tool's model, drawn through the login's saved chat model; a pinned
        # chat model is the one that calls the tool, with the tool's own default picture model
        tool_model = pinned if cgl.IMAGE_TOOL_RE.search(pinned or "") else ""
        # "" lets each account draw with its own saved chat model (an extra account's plan may allow other models)
        ask = "" if tool_model else pinned
        try:
            data, login, model = cgl.draw_any(self.store, prompt, size=size, model=ask, image_model=tool_model,
                                              logins=self.logins, skip=self.spent)
        except cgl.ChatGPTError as exc:
            kind = "limit" if exc.limit else "auth" if exc.auth else "model" if exc.model else "unavailable"
            raise ProviderError(str(exc), kind=kind) from exc
        meta = {"chatgpt_model": model, "chatgpt_account": cgl.name_of(login)}
        if tool_model:
            return Generated(data, content_type_of(data), tool_model, {**meta, "chatgpt_image_model": tool_model})
        return Generated(data, content_type_of(data), model, meta)


IMAGE_EXTENSIONS = (".png", ".jpg", ".jpeg", ".webp", ".gif")


def reference_is_image(row: dict[str, Any]) -> bool:
    """Both providers generate FROM a picture. A PDF or text reference used to reach
    the provider and fail there (after the job was claimed, sometimes after credits
    were spent), so it is refused here with a message the page can show."""
    mime = str(((row.get("meta") or {}).get("mime")) or "").lower()
    if mime:
        return mime.startswith("image/")
    path = str(row.get("reference_url") or "").split("?")[0].lower()
    return path.endswith(IMAGE_EXTENSIONS)


def shrink_for_read(data: bytes, mime: str, budget: int = READ_MAX_BYTES) -> tuple[bytes, str]:
    """A picture small enough to send inline. Longest side 1024, JPEG, quality stepped down
    until it fits. Returns the input untouched when it already fits and is not a GIF."""
    if len(data) <= budget and mime in ("image/jpeg", "image/png", "image/webp"):
        return data, mime

    from .images import open_upright
    img = open_upright(data).convert("RGB")       # a phone photo the right way up, as it was seen in the browser
    img.thumbnail((1024, 1024))
    for quality in (85, 75, 65, 50, 40):
        buf = io.BytesIO()
        img.save(buf, "JPEG", quality=quality)
        if buf.tell() <= budget:
            return buf.getvalue(), "image/jpeg"
    img.thumbnail((640, 640))
    buf = io.BytesIO()
    img.save(buf, "JPEG", quality=60)
    return buf.getvalue(), "image/jpeg"


def read_reference(llm: LLM | None, url: str) -> dict[str, Any] | None:
    """The READ step. None when there is no model that can see, or it would not answer:
    the row then says "not read", never an invented description."""
    if llm is None or not getattr(llm, "can_see", llm.configured):
        return None
    try:
        data, ct, _ = fetch_reference(url)
        small, small_ct = shrink_for_read(data, ct)
    except Exception as exc:  # noqa: BLE001 - a read that fails must not fail the job
        log.warning("could not load the reference for reading: %s", exc)
        return None
    out = llm.describe_image(READ_SYSTEM, READ_PROMPT, small, small_ct)
    if not out:
        return None
    desc = out.get("description")
    # asked for "4 to 7 sentences", a model may answer with a list of them: one string, or compose_prompt crashed
    # and every retry paid for the read again
    desc = " ".join(str(x).strip() for x in desc if str(x).strip()) if isinstance(desc, list) else str(desc or "")
    if not desc.strip():
        return None
    return {**out, "description": desc.strip()}


def compose_prompt(row: dict[str, Any], read: dict[str, Any] | None) -> str:
    """The words the generator gets. Wan's own words first: they are the instruction."""
    words = (row.get("prompt") or "").strip()
    flow_a = (row.get("meta") or {}).get("flow") == "A"
    parts: list[str] = []
    if row.get("mode") == "recreate":
        if flow_a:
            parts.append("Draw a new picture of this scene." if read else "")
        else:
            parts.append("Recreate the reference picture." + (f" Changes wanted: {words}" if words else ""))
    if words and not (row.get("mode") == "recreate" and not flow_a):
        parts.append(words)
    if read:
        parts.append(f"What the reference shows: {read['description'].strip()}")
    if flow_a:
        parts.append(FLOW_A_GUARD)
    return "\n\n".join(p for p in parts if p).strip()


def _read_text(read: dict[str, Any] | None) -> str | None:
    return (str(read.get("description") or "").strip() or None) if read else None


def _store(store: Any, row_id: str, gen: Generated, suffix: str = "") -> tuple[str, str]:
    day = datetime.now(UTC).strftime("%Y/%m")
    path = f"{day}/{row_id}{suffix}.{gen.extension}"
    return db.upload_generated(store, path, gen.data, gen.content_type), path


def slide_ground(store: Any, row: dict[str, Any]) -> tuple[bytes | None, str | None]:
    """The background picture a slide job asked for: (bytes, the media id used) or (None, None).
    meta.bg is "none", "post_image" (the post's first finished picture), "reference" (the job's own uploaded
    picture) or a media id (a picture made for it, such as the Design tab's AI background). A ws.regulab house carousel with
    "none" stands on its topic's photograph (cards_library.house_ground), never on the Canva template's sample one."""
    from . import cards_library
    meta = row.get("meta") or {}
    bg = str(meta.get("bg") or "none")
    return ground_for(store, row, (cards_library.house_ground(meta) or bg) if bg == "none" else bg)


def ground_for(store: Any, row: dict[str, Any], bg: str) -> tuple[bytes | None, str | None]:
    """One background token as bytes: "none", "post_image", "reference", "lib:<photo>" (Wan's own photographs, Studio's
    grounds) or a media id. The set's background and each slide's own go through here alike."""
    if not bg or bg == "none":
        return None, None
    if bg.startswith("lib:"):
        from . import cards_library
        data = cards_library.ground_bytes(bg)
        return (data, bg) if data else (None, None)
    if bg == "reference":
        # the Design tab: a picture Wan uploaded for this artwork, stored as the job's reference
        if not row.get("reference_url"):
            return None, None
        data, _, _ = fetch_reference(row["reference_url"])
        return data, "reference"
    q = store.table(db.MEDIA).select("id,status,type,mode,generated_media_url,created_at")
    if bg == "post_image":
        if not row.get("post_id"):
            return None, None
        rows = q.eq("post_id", row["post_id"]).eq("status", "done").order("created_at").execute().data or []
    else:
        rows = q.eq("id", bg).execute().data or []
    pick = next((r for r in rows if r.get("type") == "image" and r.get("mode") != "slides"
                 and r.get("status") == "done" and r.get("generated_media_url")), None)
    if not pick:
        return None, None
    data, _, _ = fetch_reference(pick["generated_media_url"])
    return data, pick["id"]


def own_grounds(store: Any, row: dict[str, Any], items: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Each slide that names its own background gets it as a data address (`bg_url`) for the Studio renderer, fetched
    once per distinct picture. A picture that cannot be had leaves that slide on the set's background, and says so in
    the log; it never stops the drawing. The words kept on the job are the slides as written, without the addresses."""
    import base64

    from .providers.cloudflare import content_type_of
    cache: dict[str, str] = {}
    out = []
    for it in items:
        tok = str(it.get("bg") or "")
        if tok and tok != "none":
            if tok not in cache:
                try:
                    data, _ = ground_for(store, row, tok)
                except Exception as exc:  # noqa: BLE001 - one slide's picture must not cost the whole set
                    log.warning("%s: slide background %s could not be read: %s", row["id"], tok, str(exc)[:160])
                    data = None
                cache[tok] = (f"data:{content_type_of(data)};base64," + base64.b64encode(data).decode("ascii")) if data else ""
            if cache[tok]:
                it = {**it, "bg_url": cache[tok]}
        out.append(it)
    return out


def own_photos(store: Any, items: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Speaker photos for the event poster (Wan, 4 Oct 2026): each `ref:<user id>/<file>` token in a slide's `photos` is read
    from the reference bucket, cropped square, shrunk to PHOTO_EDGE and handed to the renderer as a data address in
    `photo_urls`, in the order of the slide's points. A photo that cannot be had leaves that speaker on their initials, says
    so in the log, and never stops the drawing."""
    import base64
    import io

    from PIL import Image

    from .compliance import photo_tokens
    from .images import open_upright
    cache: dict[str, str] = {}
    out = []
    for it in items:
        toks = photo_tokens(it.get("photos"))
        if not any(toks):
            out.append(it)
            continue
        urls = []
        for tok in toks:
            if tok and tok not in cache:
                try:
                    img = open_upright(store.storage.from_("semasa-reference").download(tok[4:]))
                    w, h = img.size
                    e = min(w, h)
                    img = img.convert("RGB").crop(((w - e) // 2, (h - e) // 2, (w - e) // 2 + e, (h - e) // 2 + e))
                    img = img.resize((PHOTO_EDGE, PHOTO_EDGE), Image.LANCZOS)
                    buf = io.BytesIO()
                    img.save(buf, "JPEG", quality=88)
                    cache[tok] = "data:image/jpeg;base64," + base64.b64encode(buf.getvalue()).decode("ascii")
                except Exception as exc:  # noqa: BLE001 - one speaker's photo must not cost the whole set
                    log.warning("speaker photo %s could not be read: %s", tok[:60], str(exc)[:160])
                    cache[tok] = ""
            urls.append(cache.get(tok, "") if tok else "")
        out.append({**it, "photo_urls": urls})
    return out


def thread_photos(store: Any, row: dict[str, Any], items: list[dict[str, Any]],
                  ground: bytes | None) -> list[bytes | None]:
    """Picture for each page: its own `bg`, the job background, or an original drawing.

    One page's unreadable picture never costs the set.
    """
    cache: dict[str, bytes | None] = {}
    out: list[bytes | None] = []
    for it in items:
        tok = str(it.get("bg") or "")
        data = ground
        if tok and tok != "none":
            if tok not in cache:
                try:
                    cache[tok] = ground_for(store, row, tok)[0]
                except Exception as exc:  # noqa: BLE001 - one page's picture must not cost the whole set
                    log.warning("%s: page picture %s could not be read: %s", row["id"], tok, str(exc)[:160])
                    cache[tok] = None
            data = cache[tok] or ground
        out.append(data)
    return out


PHOTO_EDGE = 480
MAX_CLASSIC_POINTS = 5


def classic_words(items: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Semasa's own drawing has a headline and points only: a slide's lead goes first and its note last, so a word
    typed for another design is never silently left off when the set is drawn this way."""
    out = []
    for it in items:
        words = [it.get("lead"), *(it.get("points") or []), it.get("note")]
        pts = [" ".join(str(p).split()) for p in words if str(p or "").strip()]
        if len(pts) > MAX_CLASSIC_POINTS:            # the drawing takes five: the rest share the fifth line, never cut
            pts = pts[:MAX_CLASSIC_POINTS - 1] + [" · ".join(pts[MAX_CLASSIC_POINTS - 1:])]
        out.append({"title": it.get("title") or "", "points": pts, **({"foot": it["foot"]} if it.get("foot") else {})})
    return out


def reference_ground(store: Any, row_id: str, meta: dict[str, Any], s: MediaSettings,
                     note: str = "") -> tuple[bytes | None, str | None]:
    """An ORIGINAL background in the reference's mood (the review's words), made once by the image provider and kept
    on the job, so a redraw that changes only the words does not spend the picture again."""
    if meta.get("ground_url"):
        data, _, _ = fetch_reference(meta["ground_url"])
        return data, "from_ref"
    from .design import background_prompt
    prompt = background_prompt(meta.get("review"), note)
    if not prompt:
        meta["bg_missing"] = "the reference was not read, so there was no background to make: drawn on paper"
        return None, None
    try:
        gen, _used, _tried = generate_with_failover(
            {}, provider_chain(s, s.provider, store=store, explicit=False), s, store, lambda p: p.generate_from_text(prompt, {}))
    except Exception as exc:  # noqa: BLE001 - the words still get drawn, on paper, and the card says why
        meta["bg_missing"] = f"the background picture could not be made ({str(exc)[:160]}): drawn on paper"
        return None, None
    old_ground = meta.get("ground_path")
    # a new name each time: the storage CDN keeps a file an hour under its name, so a redrawn background written to
    # the old name showed the old picture (and Wan could confirm what he never saw)
    url, path = _store(store, row_id, gen, f"-ground-{datetime.now(UTC).strftime('%d%H%M%S')}")
    meta.update(ground_url=url, ground_path=path, ground_model=gen.model)
    try:
        # kept on the row now: a drawing that fails after this reuses the paid picture instead of buying another
        store.table(db.MEDIA).update({"meta": meta}).eq("id", row_id).execute()
    except Exception as exc:  # noqa: BLE001 - then the old ground stays too, rather than a row pointing at nothing
        log.warning("%s: new background not recorded yet (%s)", row_id, str(exc)[:160])
        return gen.data, "from_ref"
    if old_ground and old_ground != path:
        _drop_files(store, row_id, [old_ground])
    return gen.data, "from_ref"


def _drop_files(store: Any, row_id: str, paths: list[str]) -> None:
    """Files a redraw replaced. Housekeeping: a file left behind is never a failure of the job."""
    if not paths:
        return
    try:
        store.storage.from_(db.GENERATED_BUCKET).remove(paths)
    except Exception as exc:  # noqa: BLE001
        log.info("%s: could not delete %d replaced file(s): %s", row_id, len(paths), str(exc)[:120])


SLIDES_WAIT = timedelta(hours=2)


def picture_pending(store: Any, row: dict[str, Any]) -> bool:
    """True while slides meant to sit on a picture would be drawn before that picture exists: a picture job for the
    same post (bg "post_image"), or the picture made for this artwork (bg = its media id), is still pending or
    running. The picture and the slide job are queued together, so their order is otherwise undefined. After
    SLIDES_WAIT the slides are drawn anyway (on paper, and bg_missing says so) rather than wait for ever."""
    meta = row.get("meta") or {}
    bg = str(meta.get("bg") or "none")
    if bg in ("none", "reference", "from_ref") or (bg == "post_image" and not row.get("post_id")):
        return False
    try:
        made = datetime.fromisoformat(str(row.get("created_at")).replace("Z", "+00:00"))
        if datetime.now(UTC) - made > SLIDES_WAIT:
            return False
    except (TypeError, ValueError):
        return False
    try:
        q = store.table(db.MEDIA).select("id,mode,status").in_("status", ["pending", "processing"])
        # the post's picture, or the one picture made for this artwork (a media id)
        q = q.eq("post_id", row["post_id"]) if bg == "post_image" else q.eq("id", bg)
        rows = q.execute().data or []
    except Exception as exc:  # noqa: BLE001 - never block the slides on a failed look-up
        log.info("could not check the post's picture (%s)", str(exc)[:80])
        return False
    return any(r.get("mode") != "slides" and r.get("id") != row["id"] for r in rows)


def comic_page_state(store: Any, row: dict[str, Any]) -> tuple[str, list[bytes], str]:
    """The comic page or pages a carousel was asked to open with (meta.comic_page_jobs, else the one in meta.comic_page_job):
    ("none", [], "") when it asked for none, ("wait", [], why) while any is still queued or being drawn (for at most
    SLIDES_WAIT), ("ready", [pictures in page order], "") when all are drawn, and ("missing", [], why) when one failed, is gone
    or is late: the carousel is then drawn without any of them, as an ordinary one (a story with a missing page is not told)."""
    meta = row.get("meta") or {}
    ids = [str(x) for x in (meta.get("comic_page_jobs") or []) if x] or ([str(meta["comic_page_job"])]
                                                                         if meta.get("comic_page_job") else [])
    if not ids:
        return "none", [], ""
    try:
        found = {r["id"]: r for r in (store.table(db.MEDIA).select("id,status,error,meta").in_("id", ids).execute().data or [])}
    except Exception as exc:  # noqa: BLE001 - a look-up that fails never blocks the carousel
        return "missing", [], f"the comic could not be looked up ({str(exc)[:80]})"
    from . import comic as comic_page
    from . import house_frame
    pics: list[bytes] = []
    for n, job in enumerate(ids, 1):
        comic = found.get(job)
        if not comic:
            return "missing", [], f"comic page {n} is gone"
        if comic.get("status") in ("pending", "processing"):
            try:
                made = datetime.fromisoformat(str(row.get("created_at")).replace("Z", "+00:00"))
                if datetime.now(UTC) - made <= SLIDES_WAIT:
                    return "wait", [], f"comic page {n} is still being drawn"
            except (TypeError, ValueError):
                pass
            return "missing", [], f"comic page {n} was not drawn in time"
        cm = comic.get("meta") or {}
        drawn = cm.get("comic") or {}
        square = (drawn.get("page_square") or {}).get("path")
        paths = [square] if square else [x for x in (cm.get("slide_paths") or []) if x]
        regulab = str(meta.get("stream") or "regulab") == "regulab"
        if comic.get("status") != "done" or not paths:
            return "missing", [], f"comic page {n}: {str(comic.get('error') or 'not drawn')[:160]}"
        try:
            data = store.storage.from_(db.GENERATED_BUCKET).download(paths[0])
            # framed again from its kept drawing, so its header and footer are always today's (Lora titles since 23 Dec 2026)
            fresh = _square_from_art(store, cm) if regulab else None
            data = fresh or (house_frame.refooted(data) if square and regulab else data if square else comic_page.squared(data))
            pics.append(data)
        except Exception as exc:  # noqa: BLE001
            return "missing", [], f"comic page {n} could not be read ({str(exc)[:80]})"
    return "ready", pics, ""


def _square_from_art(store: Any, cm: dict[str, Any]) -> bytes | None:
    """The comic page framed now from the comic already drawn (comic_job.picture_of), so its page carries the same header, title
    face and footer as the set and nothing is drawn again (Wan, 22 Dec 2026). None when it cannot be; the page as it was drawn is
    then used."""
    from . import comic as comic_page
    from . import comic_job
    drawn = cm.get("comic") or {}
    try:
        script = comic_job.script_of(cm)
        picture = comic_job.picture_of(store.storage.from_(db.GENERATED_BUCKET), cm, script)
        if picture is None:
            return None
        return comic_page.frame_square(picture, script, episode=str(drawn.get("episode_line") or ""),
                                       theme=str(drawn.get("frame") or "teal"))
    except Exception as exc:  # noqa: BLE001 - the poster as drawn still tells the story
        log.info("comic page not reframed (%s)", str(exc)[:120])
        return None


def _canva_looks() -> tuple[str, ...]:
    from . import canva_render
    return canva_render.LOOKS


def _canva_ready(store: Any) -> bool:
    from . import canva_render
    return canva_render.ready(store)


# The domain's label as the ws.regulab artwork prints it, in Malaysian Malay (the Settings labels stay the page's English).
ARTWORK_LABELS = {
    "kosmetik": "Kosmetik (NPRA)",
    "halal_my": "Halal Malaysia (JAKIM/JAIN)",
    "fatwa": "Fatwa (MKI / Mufti Negeri)",
    "makanan": "Makanan & minuman (BKKM)",
    "farmaseutikal": "Farmaseutikal & suplemen (NPRA/PBKD)",
    "kajian_kes": "Kajian kes",
    "sains_kosmetik": "Sains kosmetik (kajian terkini)",
}


def canva_carousel(store: Any, s: MediaSettings, row: dict[str, Any], meta: dict[str, Any], written: list[dict[str, Any]],
                   look: str, eyebrow: str, ground: bytes | None, comic_pics: list[bytes], llm: LLM | None = None,
                   kind: str = "") -> list[bytes]:
    """The carousel as Canva draws it from Wan's template (canva_render.py), every page in order, or [] when Canva's pages cannot
    hold it or Canva fails: the reason is kept in meta.canva_fallback and Semasa's own house renderer draws it instead."""
    from . import canva_render, compliance, stickers
    row_id = row["id"]
    try:
        if kind and written[0].get("ayat"):
            raise canva_render.Skip("the card is an ayat al-Quran, which only Semasa's own renderer can draw")
        paged, verses = (written, []) if kind else canva_render.without_verses(written)
        # a Canva-only redraw (rerender --canva) spends no picture credit: the post's kept sticker or none, never a new one
        sticker = None if meta.get("canva_only") and not meta.get("sticker_url") else stickers.ensure(store, s, row_id, meta)
        citation = str(meta.get("citation") or "")
        if kind:        # a single card (ideas.poster_job): the 4:5 card page of the single template
            plan = canva_render.plan_card(written[0], look=look, eyebrow=eyebrow, citation=citation,
                                          has_ground=bool(ground), has_sticker=bool(sticker), strict=False)
        else:
            # Wan, 22 Dec 2026: no SUMBER page, the follow card closes the set, and the comic is its own whole square page
            plan = canva_render.plan(paged, look=look, eyebrow=eyebrow, citation=citation, sumber=False,
                                     inserted=len(comic_pics), appended=1,
                                     most=compliance.MAX_PICTURES - len(verses),
                                     has_ground=bool(ground), has_sticker=bool(sticker), strict=False)
        # Canva does not shrink type: a word too long for its box is shortened by the writer first, or Semasa draws it
        if was := meta.pop("canva_keep", None):
            canva_render.reuse(plan, was)
        if was := meta.pop("canva_prefer", None):
            canva_render.prefer(plan, was)
        order = canva_render.placed(plan, verses, len(comic_pics)) if verses else []       # the page counts `fit` reads
        verse_pics = [verse_page(v, look, str(meta.get("stream") or "regulab")) for _, v in verses]    # before Canva is asked
        canva_render.fit(plan, llm)
        if verses:                    # `fit` may have run a long page on to a second one: every page has its place again
            order = canva_render.placed(plan, verses, len(comic_pics))
        pics = canva_render.render(canva_render.Canva(store), plan, ground=ground, sticker=sticker, comic_art=None,
                                   title=f"Semasa {row_id} ({look})")
        if not kind:
            from . import carousel
            total = len(pics) + len(comic_pics) + len(verse_pics) + 1
            made = {"canva": pics, "comic": comic_pics, "verse": verse_pics}
            pics = [made[what][i] for what, i in order] if verses else [pics[0], *comic_pics, *pics[1:]]
            pics.append(carousel.follow_jpeg(total - 1, total))
        meta.pop("canva_fallback", None)
        meta["grid_v"], meta["table_v"] = canva_render.GRID_V, canva_render.TABLE_V
        meta["canva"] = {"pages": plan.pages, "look": look, "at": datetime.now(UTC).isoformat(),
                         **({"verses": len(verse_pics)} if verse_pics else {}),
                         **({"shortened": {n: plan.text[n] for n in plan.shortened}} if plan.shortened else {})}
        return pics
    except Exception as exc:  # noqa: BLE001 - Canva is never worth a failed carousel: Semasa draws it
        meta["canva_fallback"] = f"{type(exc).__name__}: {str(exc)[:280]}"
        meta.pop("canva", None)
        log.info("%s: drawn by Semasa, not Canva (%s)", row_id, meta["canva_fallback"])
        return []


def verse_page(slide: dict[str, Any], look: str, stream: str, side: int = 1080) -> bytes:
    """A slide that names an ayat al-Quran as a square page of the Canva carousel: Studio's verse card, with the Quran face and
    the text process_slides has just checked against its published source, above the footer band every page carries. Raises
    SlideError when the verse is missing or does not fit; Semasa's own renderer then draws the whole set."""
    from PIL import Image

    from . import house_frame, studio_cards
    band = round(house_frame.FOOT_H * side / 1080)
    card = studio_cards.render([slide], look=look, stream=stream, size=(side, side - band), final=True)[0]
    page = Image.new("RGB", (side, side), house_frame.PAPER)
    with Image.open(io.BytesIO(card)) as im:
        page.paste(im.convert("RGB"), (0, 0))
    house_frame.footer(page, stream)
    out = io.BytesIO()
    page.save(out, "JPEG", quality=92, optimize=True)
    return out.getvalue()


def draw_house_poster(row_id: str, meta: dict[str, Any], words: list[dict[str, Any]], look: str, eyebrow: str,
                      ground: bytes | None = None, deck: bool = False) -> list[bytes]:
    """The poster, or a LinkedIn carousel (`deck`), as house_poster.py draws it in the look's theme; [] with the reason in
    meta.poster_fallback when it cannot, and the older renderer draws it then."""
    from . import house_poster
    stream = str(meta.get("stream") or "regulab")
    source = str(meta.get("citation") or "")
    try:
        ground = ground or house_poster.ground_for(meta, stream)
        if deck:
            pics = house_poster.render_deck(words, look=look, eyebrow=eyebrow, source=source, stream=stream, ground=ground)
        else:
            pics = [house_poster.render(words[0], look=look, eyebrow=str(words[0].get("eyebrow") or eyebrow), source=source,
                                        stream=stream, ground=ground)]
    except Exception as exc:  # noqa: BLE001 - never worth a failed poster: the card of the single template stands in
        meta["poster_fallback"] = f"{type(exc).__name__}: {str(exc)[:280]}"
        log.warning("%s: no house poster (%s)", row_id, meta["poster_fallback"])
        return []
    meta.pop("poster_fallback", None)
    meta["house_poster"] = True
    return pics


def eyebrow_of(meta: dict[str, Any], stream: str, reg: dict[str, Any], li: dict[str, Any]) -> str:
    """The small label over the title: the job's own, else the LinkedIn angle's or the ws.regulab domain's."""
    if own := str(meta.get("eyebrow") or "").strip():
        return own
    if stream == "linkedin":
        return str((li.get("angles") or {}).get(meta.get("angle") or "", "") or "")
    # the artwork speaks Malay; the Settings labels are English UI words (17 Dec 2026: "COSMETICS (NPRA)")
    dom = str(meta.get("domain") or "")
    return str((reg.get("artwork_labels") or {}).get(dom) or ARTWORK_LABELS.get(dom)
               or (reg.get("domains") or {}).get(dom, "") or "")


def process_slides(store: Any, row: dict[str, Any], s: MediaSettings, llm: LLM | None = None) -> bool:
    """Mode `slides`: draw the snapshot of words in meta.slides with semasa.slides. No provider,
    no key, no cost. Too long to fit is a final error that names the slide, never a cut.
    A Design-tab job (meta.design) may bring only an idea (meta.brief): the writer turns it into words first, and
    those words are saved on the job before drawing, so a retry draws them again instead of writing new ones."""
    from . import carousel, compliance, design, house_poster, ideas, illustrated, slides, studio_cards

    row_id = row["id"]
    meta = dict(row.get("meta") or {})
    if meta.get("confirm") == "save":
        # Wan confirmed a reference design's preview: it is kept and attached, nothing is drawn again
        meta.pop("confirm", None)
        meta.update(saved=True, awaiting_confirm=False, saved_at=datetime.now(UTC).isoformat())
        db.finish_media(store, row_id, status="done", error=None, meta=meta)
        if row.get("post_id"):
            db.attach_media_to_draft(store, row["post_id"], row_id)
        log.info("%s: design confirmed and saved", row_id)
        return True
    if picture_pending(store, row):
        # drawn on the post's picture, which is still being made: wait for it rather than draw on paper
        store.table(db.MEDIA).update({"status": "pending", "attempts": max(0, int(row.get("attempts") or 1) - 1),
                                      "error": None}).eq("id", row_id).eq("status", "processing").execute()
        log.info("%s: waiting for the post's picture before drawing the slides", row_id)
        return True
    comic_state, comic_pics, comic_why = comic_page_state(store, row)
    if comic_state == "wait":
        # the comic page goes right after the cover: wait for it rather than draw the carousel without it
        store.table(db.MEDIA).update({"status": "pending", "attempts": max(0, int(row.get("attempts") or 1) - 1),
                                      "error": None}).eq("id", row_id).eq("status", "processing").execute()
        log.info("%s: waiting for the comic page before drawing the carousel", row_id)
        return True
    if comic_state == "missing":
        meta["comic_page_missing"] = comic_why             # the ordinary carousel stands (Wan, 7 Dec 2026)
        log.info("%s: no comic page (%s); the carousel is drawn without it", row_id, comic_why)
    try:
        items = slides.normalise(meta.get("slides"))
        raw = meta.get("slides")
        if items and isinstance(raw, list) and raw and isinstance(raw[0], dict) and raw[0].get("front_cover"):
            items[0]["front_cover"] = True      # normalise drops it, and a redraw then read as different words (22 Dec 2026)
        stream = meta.get("stream") or "regulab"
        kind = str(meta.get("design") or "")
        style = meta.get("style_ref") if isinstance(meta.get("style_ref"), dict) else {}
        # the request stays on the job until the redraw is DONE: taken off at the start, a retry after a passing
        # fault redrew without Wan's change and reported "done"
        revise = meta.get("revise") if isinstance(meta.get("revise"), dict) else None
        note = str((revise or {}).get("note") or "").strip()[:600]
        if revise:
            # "Ubah & render semula": the words are written again with the note (when the bot wrote them) and the
            # background made again; the earlier version is noted, not kept
            if str(meta.get("brief") or "").strip():
                items = []
            meta.pop("ground_url", None)
            if revise.get("review_again"):
                meta.pop("review", None)
        if style.get("url") and "review" not in meta:
            try:
                ref, ref_ct, _ = fetch_reference(style["url"])
                meta["review"] = design.review(llm, ref, ref_ct, kind, stream, note) or {
                    "unread": "no model that can see answered, so the design follows your own choices"}
            except Exception as exc:  # noqa: BLE001 - an unreadable reference must not stop the drawing
                meta["review"] = {"unread": f"the reference could not be opened: {str(exc)[:160]}"}
            store.table(db.MEDIA).update({"meta": meta}).eq("id", row_id).execute()
        rev = meta.get("review") if isinstance(meta.get("review"), dict) else {}
        if kind and not items and str(meta.get("brief") or "").strip():
            brief = str(meta["brief"])
            if rev.get("words_note"):
                brief += f"\n\nShape of the words (from the reference): {rev['words_note']}"
            if note:
                brief += f"\n\nChanges Wan asked for on the last version: {note}"
            items, cit = design.write(llm, brief, kind, stream)
            meta.update(slides=items, written_by=getattr(llm, "last_model", "") or None)
            if not str(meta.get("citation") or "").strip():
                meta["citation"] = cit
            store.table(db.MEDIA).update({"meta": meta}).eq("id", row_id).execute()
        if not items:
            raise slides.SlideError("no slides to draw: write at least one slide" + ("" if kind else " in the post"))
        if kind:
            design.check(items, kind, design.size_of(meta, stream))
            # the words are judged by the rules a post is judged by; a hard flag is shown on the artwork and blocks
            # the post it is attached to, and the drawing still goes ahead so Wan can see what he is fixing
            meta["flags"] = [f for f in compliance.scan({"stream": stream, "citation": meta.get("citation") or "",
                                                         "media": [{"artwork": items}]})
                             if f["where"].startswith(("Design", "Source"))]
        brand = (ideas.load_settings(store).get("brand") or {})
        reg, li = brand.get("regulab") or {}, brand.get("linkedin") or {}
        eyebrow = eyebrow_of(meta, stream, reg, li)
        website = str(reg.get("website") or "www.kkmhalalconsultant.com")
        if meta.get("bg") == "from_ref":
            ground, ground_id = reference_ground(store, row_id, meta, s, note)
        else:
            ground, ground_id = slide_ground(store, row)
        if meta.get("bg") not in (None, "none") and ground is None:
            meta["bg_missing"] = "the background picture was not ready, so the slides were drawn on paper"
        size = design.size_of(meta, stream) if kind else None
        look = str(meta.get("look") or "classic")
        if look == "journal" and kind and kind != "carousel":
            # a Design-tab poster, card, comic or Threads set has its own single picture: Diari's per-slide pictures are for
            # a carousel
            meta["look_fallback"] = "journal: a poster or card has one picture, drawn in the Hand-drawn look"
            look = "hand"
        # AYAT AL-QURAN (16 Nov 2026): a slide that names a verse is drawn by the Studio renderer, the only one with a Quran
        # face. Its stored words are checked against the published source first, and it is never handed to a renderer that
        # would draw the slide without its verse.
        has_ayat = any(isinstance(s, dict) and s.get("ayat") for s in items)
        if has_ayat:
            from . import quran
            if kind == "threads":
                raise slides.SlideError("a slide carries an ayat al-Quran, which the Threads-style set cannot draw: "
                                        "use a carousel or a single card")
            try:
                quran.verify(items, stream)
            except quran.QuranError as exc:
                raise slides.SlideError(str(exc)) from exc
            if not studio_cards.is_studio_look(look) and look != "auto":
                # Hand-drawn, not Grid (Wan, 5 Dec 2026: no automatic slide in Grid, Info ERA, Photo or Image). The verse card is
                # the same card in every Studio look; only the slides around it take the look.
                meta["look_ayat"] = f"{look}: drawn in the Hand-drawn look, which can draw the verse"
                look = "hand"
        # a saved "My design" (my_designs.py), carried on the job as a snapshot
        saved = meta.get("design_pack") if isinstance(meta.get("design_pack"), dict) else None
        if saved and studio_cards.is_studio_look(saved.get("look")):
            look = str(saved["look"])
        else:
            saved = None
        if look == "auto":
            # "let the reference decide": the art director's nearest look; Photo needs a picture under it
            look = str(rev.get("look") or "grid")
            if look == "photo" and not ground:
                look = "grid"
            meta["look_chosen"] = look
        # a post's own carousel (not a Design-tab artwork): more than six pictures are squeezed by joining neighbouring slides
        # (what is DRAWN only: the words on the job and on the post stay as written), and a ws.regulab carousel ends on the
        # logo card. A render that fails squeezed is drawn again as written.
        if not kind:
            # the caption's follow line is never a slide: the closing card carries it (Wan, 22 Nov 2026)
            items = [s for s in items if not (isinstance(s, dict) and carousel.is_follow_slide(s))] or items
            items = carousel.with_front_cover(items, stream)     # a content first slide gets a hook in front, for the cover
        # The brand cover goes IN FRONT of the first page (Wan, 23 Nov 2026: the cover carries a short title and its own
        # illustration; the long hook is the first page after it), so the pages are numbered from the second picture
        cover_words = (carousel.cover_words(items[0]) if items else None) if (not kind and stream != "linkedin"
                                                                               and len(items) >= 2) else None
        # THE COVER IS THE HOOK, SO SLIDE 1 SAYS SOMETHING ELSE (Wan, 25 Nov 2026: "make sure cover and slide 1 content is
        # different"): the cover's title is the hook, and the hook slide that followed it repeated the same words as page one.
        # The hook slide is no longer drawn as a page; the first content slide is page one. The words on the job and the caption
        # stay as written (the cover and its illustration are still made from this slide). A set of only a hook and one more
        # slide still gets its cover: cover + that page + the logo card.
        written = items                                           # the words on the job, hook slide included
        hook_item = items[0] if cover_words and len(items) >= 2 else None
        if hook_item is not None:
            items = items[1:]
        # CANVA RENDERS THE HOUSE CAROUSELS (Wan, 16 Dec 2026: "Canva renders it"): a teal, green or black ws.regulab carousel is
        # Wan's own Canva template, filled and exported by Canva (canva_render.py). Anything Canva's pages cannot hold, or a
        # Canva failure, leaves canva_pics empty and the carousel is drawn below by Semasa's own house renderer.
        canva_pics: list[bytes] = []
        meta.pop("house_poster", None)
        if (house_poster.wants(kind, stream, look) and not (saved or has_ayat or meta.get("canva_only"))
                and size in (None, house_poster.SIZE) and not (written[0].get("chip") or written[0].get("note"))):
            # THE HOUSE POSTER (Wan, 23 Dec 2026): a table, a numbered list or a flow in the carousel's own frame. An event poster
            # (chip and note: organiser, date, venue) has no room here and keeps its own design.
            canva_pics = draw_house_poster(row_id, meta, [written[0]], look, eyebrow, ground)
            look = look if look in house_poster.THEMES else "teal"      # the hand-drawn poster is gone for ws.regulab
        elif house_poster.wants_deck(kind, stream, look) and not (saved or has_ayat) and len(items) >= 2:
            canva_pics = draw_house_poster(row_id, meta, items, look, eyebrow, ground, deck=True)
        if (not canva_pics and kind in ("", "poster", "card") and stream == "regulab" and look in _canva_looks()
                and _canva_ready(store)):
            # (16 Dec 2026) a single card too: page 1 of the 4:5 single template ("buat template canva untuk ... single card")
            canva_pics = canva_carousel(store, s, row, meta, written, look, eyebrow, ground, comic_pics, llm, kind)
        if meta.get("canva_only") and not canva_pics:
            # rerender --canva (Wan, 17 Dec 2026: "render semua draft guna canva design"): Canva or nothing. Stopping here, before
            # Semasa's own renderer, means no illustration or picture credit is spent; the caller puts the old artwork back.
            raise slides.SlideError("Canva could not draw it: " + str(meta.get("canva_fallback") or "Canva is not ready"))
        # the cover, the logo card and every comic page are pictures too (compliance.MAX_PICTURES)
        room = min(carousel.text_target(stream), compliance.MAX_PICTURES - 2 - len(comic_pics)) if stream != "linkedin" else None
        squeeze, joined = (carousel.compact(items, stream, room) if not kind and kind != "threads" else (items, 0))
        attempts = [(squeeze, joined)] + ([(items, 0)] if joined else [])
        spread = carousel.split_full(items) if not kind else items       # a crowded slide drawn as two, when nothing else fits
        if len(spread) != len(items):
            attempts.append((spread, 0))
        art_used = False
        drawn: list[dict[str, Any]] = []
        pics = list(canva_pics)
        for n, (words_in, joined_here) in enumerate(attempts if not canva_pics else []):
            joined = joined_here
            try:
                if kind == "threads":
                    # the Threads-style text + picture set (threads_slides.py): drawn here with Pillow, one picture per page
                    from . import threads_slides
                    look = "threads"
                    pics = threads_slides.render(classic_words(words_in), stream=stream, eyebrow=eyebrow,
                                                 source=str(meta.get("citation") or ""),
                                                 website=website, photos=thread_photos(store, row, words_in, ground),
                                                 size=size or slides.SIZES.get(stream, slides.SIZES["regulab"]))
                elif studio_cards.is_studio_look(look):
                    # ws.regulab Studio's own designs, drawn by Studio's own code in headless Chrome
                    from . import cards_library
                    from .providers.cloudflare import content_type_of
                    drawn = own_photos(store, own_grounds(store, row, words_in))
                    journal = illustrated.wants(look, kind)
                    if journal:
                        # A hand-inked picture for every slide, made once and kept on the job (illustrated.py): in the middle of
                        # the page in the Journal look, in a band at the foot in every other Studio look. The picture is
                        # MANDATORY (Wan, 25 Nov 2026: "for slide/carousel/single card/cover wajib ada illustration based on
                        # the content"): when it cannot be made the job fails with the reason and tries again, keeping what
                        # it made. It never ships a card drawn without it, on the last try or for want of a maker; before
                        # this it did (meta.art_missing) and Diari was quietly redrawn in the Image look with no picture.
                        drawn = illustrated.with_art(store, s, row, meta, drawn, stream, llm, cut=False,
                                                     covered=not kind and stream != "linkedin" and hook_item is None)
                        art_used = True
                    pics = studio_cards.render(drawn, look=look, stream=stream, eyebrow=eyebrow,
                                               source=str(meta.get("citation") or ""), ground=ground,
                                               ground_mime=content_type_of(ground) if ground else "image/jpeg", size=size,
                                               mascots=cards_library.mascots(store), fit=bool(meta.get("fit")), design=saved,
                                               final=True, offset=int(bool(cover_words)) + len(comic_pics),
                                               total=len(drawn) + int(carousel.has_logo_card(stream, len(drawn)))
                                               + int(bool(cover_words)) + len(comic_pics))
                else:
                    look = "classic"
                    full = size or slides.SIZES.get(stream, slides.SIZES["regulab"])
                    arts = None
                    if illustrated.wants("classic", kind):
                        # Semasa's own look draws the slide's cut-out in a band at the foot too (illustrated.compose_band); the
                        # picture is mandatory here as well: a failure fails the job, never a card without it
                        got = illustrated.with_art(store, s, row, meta, [dict(x) for x in words_in], stream, llm, cut=False,
                                                   covered=not kind and stream != "linkedin" and hook_item is None)
                        arts = [illustrated.art_bytes(x) for x in got]
                        art_used = True
                    with_art_band = bool(arts) and all(arts)
                    cut_h = round(full[1] * illustrated.ART_BAND)
                    pics = slides.render(classic_words(words_in), stream=stream, eyebrow=eyebrow,
                                         source=str(meta.get("citation") or ""), website=website, ground=ground,
                                         size=(full[0], full[1] - cut_h) if with_art_band else size)
                    if with_art_band:
                        pics = [illustrated.compose_band(p, a, full) for p, a in zip(pics, arts, strict=True)]
                break
            except slides.SlideError as exc:
                if n == len(attempts) - 1:
                    if kind or has_ayat or look in ("threads", "classic") or "fuller than the card" not in str(exc):
                        raise                    # (the classic look would draw a verse slide without its verse)
                    # a Studio look that cannot fit a slide's words: the classic look shrinks its type to fit, so the post
                    # still gets its pictures instead of failing the whole job on every run
                    # the pictures already made for the Studio look are kept: the classic fallback draws the same band at the foot
                    full = size or slides.SIZES.get(stream, slides.SIZES["regulab"])
                    kept = [illustrated.art_bytes(x) for x in drawn] if art_used and len(drawn) == len(words_in) else []
                    band = bool(kept) and all(kept)
                    try:
                        pics = slides.render(classic_words(words_in), stream=stream, eyebrow=eyebrow,
                                             source=str(meta.get("citation") or ""), website=website, ground=ground,
                                             size=(full[0], full[1] - round(full[1] * illustrated.ART_BAND)) if band else size)
                        if band:
                            pics = [illustrated.compose_band(p, a, full) for p, a in zip(pics, kept, strict=True)]
                    except slides.SlideError:
                        raise exc from None
                    meta["look_fallback"] = f"{look}: {str(exc)[:200]}"
                    look = "classic"
                    break
                log.info("%s: the squeezed carousel did not fit; drawn as written", row_id)
        if kind not in ("comic", "threads") and look != "threads" and not canva_pics:
            # a small picture with a transparent background on the poster and the slides (Wan, 22 Nov 2026), where it fits
            from . import stickers
            pics = stickers.on_slides(pics, stickers.ensure(store, s, row_id, meta))
        cover = bool(canva_pics) and not kind         # Wan's Canva page 1 IS the branded cover (Instagram asks for one)
        if canva_pics and not kind:
            meta["comic_pages"] = len(comic_pics)
        if cover_words and not canva_pics and (len(pics) >= 2 or hook_item is not None):
            # picture 1 is the branded cover: logo, a SHORT title and the hook's illustration as a transparent cut-out. It is
            # what Instagram's profile grid shows for the post, and the first slide (the long hook) follows it as page one.
            title = str(meta.get("cover_title") or "").strip()
            if len(title.replace("*", "").split()) > carousel.COVER_TITLE_WORDS:     # a title kept from before the 5-word limit
                title = ""
            if not title:
                title = carousel.short_title(llm, cover_words[0], stream)
                meta["cover_title"] = title
            cover_png = None
            if art_used:
                # the cover's illustration is mandatory too: if it cannot be made the job fails and tries again (the slides'
                # pictures are kept on the job, so the retry pays only for the cover)
                cover_png = illustrated.cover_art(store, s, row, meta, hook_item or items[0], stream, llm)
            try:
                # the page count the house styles print, "01 / 09": the cover, the pages, any comic page, the logo card
                count = len(pics) + 1 + len(comic_pics) + int(carousel.has_logo_card(stream, len(pics) + 1))
                pics = [carousel.cover_jpeg(title, "", eyebrow, ground=ground, size=size, art=cover_png,
                                             theme=carousel.theme_of(look), pager=(1, count)), *pics]
                cover = True
            except Exception as exc:  # noqa: BLE001 - the pages as drawn stand: a cover is never worth a failed render
                log.info("%s: no cover (%s); the first slide stands", row_id, str(exc)[:120])
        if comic_pics and not kind and not canva_pics:
            pics = [*pics[:1], *comic_pics, *pics[1:]] if cover else [*comic_pics, *pics]     # the comic right after the cover
            meta["comic_pages"] = len(comic_pics)
        closing = not kind and not canva_pics and carousel.has_logo_card(stream, len(pics))
        if closing:
            from PIL import Image
            edge = Image.open(io.BytesIO(pics[0])).size       # the follow card is the size of the pages before it
            pics = [*pics, carousel.follow_jpeg(len(pics), len(pics) + 1, size=edge)]
        closing = closing or (bool(canva_pics) and not kind and not meta.get("house_poster"))     # LinkedIn ends on its takeaway
        day = datetime.now(UTC).strftime("%Y/%m")
        stamp = datetime.now(UTC).strftime("%d%H%M%S")      # a redraw is a new file, never an hour-old cached one
        before = [x for x in (meta.get("slide_paths") or []) if x]
        urls, paths, sums = [], [], []
        for i, data in enumerate(pics, 1):
            path = f"{day}/{row_id}-{stamp}-slide{i:02d}.jpg"
            urls.append(db.upload_generated(store, path, data, "image/jpeg"))
            paths.append(path)
            sums.append(hashlib.sha256(data).hexdigest())
        if revise:
            meta.pop("revise", None)
            meta.setdefault("revisions", []).append({"note": note, "at": datetime.now(UTC).isoformat()})
        meta.pop("undrawn", None)                                 # the pictures now carry the words on the job
        meta.update(slides=written, slide_urls=urls, slide_paths=paths, sha256=sums, count=len(urls), look=look,
                    cover=cover, cover_v=(carousel.COVER_VERSION if cover else None), closing_logo=closing,
                    squeezed_from=(len(written) if joined else None), bg_used=ground_id,
                    content_type="image/jpeg", bytes=sum(len(p) for p in pics),
                    finished_at=datetime.now(UTC).isoformat())
        if style.get("url"):
            meta["awaiting_confirm"] = not meta.get("saved")     # waits for Wan's Simpan; never attached before it
        db.finish_media(store, row_id, status="done", generated_media_url=urls[0], provider="semasa",
                        model=("house-poster" if meta.get("house_poster") else f"canva-{look}" if canva_pics else
                               {"classic": "slides-v1", "threads": "threads-v1"}.get(look, f"studio-{look}")),
                        error=None, meta=meta)
        _drop_files(store, row_id, [x for x in before if x not in paths])     # the last version's slides, all of them
        if illustrated.wants(look, kind):
            _drop_files(store, row_id, illustrated.stale_paths(meta, written, stream, not kind and stream != "linkedin"))
        if row.get("post_id") and not meta.get("awaiting_confirm"):
            # a Design artwork is added to the post's pictures; a post's own carousel replaces its earlier one
            (db.attach_media_to_draft if kind else db.attach_slides_to_draft)(store, row["post_id"], row_id)
        log.info("%s: %d slides drawn (%s)", row_id, len(urls), look)
        return True
    except Exception as exc:  # noqa: BLE001 - the row records it; the run continues
        from .slides import SlideError
        attempts = int(row.get("attempts") or 0)
        final = isinstance(exc, SlideError) or attempts >= s.max_attempts
        msg = f"{type(exc).__name__}: {str(exc)[:600]}"
        log.error("%s: %s (attempt %d)", row_id, msg, attempts)
        db.finish_media(store, row_id, status="error" if final else "pending", error=msg, provider="semasa")
        return False


def generate_with_failover(providers: dict[str, Provider], names: list[str], s: MediaSettings, store: Any, draw: Any, *,
                           deadline: float | None = None, row_id: str = "") -> tuple[Generated, str, list[dict[str, Any]]]:
    """Run `draw(provider)` on the providers named, in order, moving to the next when the failure is the provider's own
    (error_kind in FAILOVER_KINDS). Returns (picture, the provider that drew it, [{provider, why, kind}] for those that
    could not). The last failure is raised, carrying `also_failed` with the ones before it; a refusal about the picture
    itself is raised at once, because the next provider would refuse it too."""
    tried: list[dict[str, Any]] = []
    for i, name in enumerate(names):
        try:
            provider = get_provider(providers, name, s, store, deadline)
            return draw(provider), name, tried
        except OutOfTime:
            raise
        except Exception as exc:  # noqa: BLE001 - classified below: the next provider, or the row's error
            kind = error_kind(exc)
            if kind in FAILOVER_KINDS and i < len(names) - 1:
                tried.append({"provider": name, "why": str(exc)[:200], "kind": kind})
                log.warning("%s: %s could not draw it (%s: %s); %s is asked instead", row_id or "picture", name, kind,
                            str(exc)[:120], names[i + 1])
                continue
            if tried:
                exc.also_failed = tried          # type: ignore[attr-defined]
            raise
    raise ProviderError("no picture provider is configured", kind="request")


def locked_by_post(store: Any, media_id: str) -> dict[str, Any] | None:
    """The approved, scheduled or posted post this picture is already in. A job redrawn after that (a Design
    "render again" queued while the post was a draft, then the post approved before the runner got to it) would change
    artwork Wan had already approved: the worker is service_role, so 017's page gate never sees it."""
    try:
        got = (store.table(db.POSTS).select("id,status").contains("media_ids", [media_id])
               .in_("status", ["approved", "scheduled", "posted"]).limit(1).execute().data or [])
        return got[0] if got else None
    except Exception as exc:  # noqa: BLE001 - unsure means go ahead, as before
        log.info("could not check %s against approved posts: %s", media_id, str(exc)[:120])
        return None


def _pinterest_reference(store: Any, row: dict[str, Any]) -> None:
    """A Pinterest pin link as the reference (Wan, 10 Nov 2026): the pin's own picture is read from the page and used from then
    on, with the pin's address kept in meta. The poster is drawn afresh from it, as from any reference picture."""
    from . import pinterest
    link = str(row.get("reference_url") or "")
    if not pinterest.is_pinterest(link):
        return
    try:
        found = pinterest.resolve(link)
    except ValueError as exc:
        raise ProviderError(str(exc), kind="request") from exc
    meta = dict(row.get("meta") or {})
    meta.update(pinterest_pin=found["pin"], pinterest_title=found["title"])
    row["reference_url"], row["meta"] = found["image"], meta
    try:
        store.table(db.MEDIA).update({"reference_url": found["image"], "meta": meta}).eq("id", row["id"]).execute()
    except Exception as exc:  # noqa: BLE001 - the picture is already in hand; only the record of it failed
        log.warning("%s: pin picture not recorded (%s)", row.get("id"), str(exc)[:120])


def process_row(store: Any, row: dict[str, Any], s: MediaSettings, providers: dict[str, Provider],
                llm: LLM | None = None, deadline: float | None = None) -> bool:
    held = locked_by_post(store, row["id"])
    if held:
        # the approved artwork stays exactly as approved: "done" again when its file is still there
        db.finish_media(store, row["id"], status="done" if row.get("generated_media_url") else "error",
                        provider=row.get("provider"),
                        error=f"this picture is in a post that is already {held['status']}: nothing was redrawn. "
                              "Put the post back to draft, then run it again.")
        return False
    if row.get("mode") == "slides":
        if (row.get("meta") or {}).get("design") == "comic":
            # a dialogue comic: its people are drawn by a picture maker, so it has its own job (semasa.comic_job)
            from . import comic_job
            return comic_job.process(store, row, s, llm, providers=providers, deadline=deadline)
        return process_slides(store, row, s, llm)
    if row.get("mode") == "fragrance":
        # a perfume ad in steps: concepts, two renders, Wan's pick (semasa.fragrance)
        from . import fragrance
        return fragrance.process(store, row, s, llm)
    if row.get("mode") == "upload":
        # Wan's own picture, used as it is: checked, made a clean JPEG and hosted (semasa.own_picture, 022)
        from . import own_picture
        return own_picture.process(store, row, s.max_attempts)
    if row.get("mode") == "clip":
        # a short cut from a long video (semasa.video)
        from . import video
        return video.process_clip(store, row, s.max_attempts)
    if (row.get("provider") or "").lower() == "unsplash":
        # a search, then a pick: not a generation (semasa.unsplash)
        from . import unsplash
        return unsplash.process(store, row, s.max_attempts)
    row_id = row["id"]
    kind = row.get("type") or "image"
    mode = row.get("mode") or "recreate"
    name = (row.get("provider") or s.provider).lower()
    # a provider the row names that does not exist is never "just a default": it is reported, as before
    explicit = bool((row.get("meta") or {}).get("provider_explicit")) or name not in PROVIDER_CAPS
    options = dict((row.get("meta") or {}).get("options") or {})
    flow_a = (row.get("meta") or {}).get("flow") == "A"
    extra: dict[str, Any] = {}
    read: dict[str, Any] | None = None
    try:
        if mode == "recreate":
            if not row.get("reference_url"):
                raise ProviderError("recreate needs a reference picture")
            _pinterest_reference(store, row)
            if not reference_is_image(row):
                raise ProviderError("reference must be an image (PNG, JPG, WEBP or GIF); put text in the prompt instead")
        elif not (row.get("prompt") or "").strip():
            raise ProviderError("a words-only job needs a prompt")
        needs_edit = mode == "recreate" and not flow_a
        names = provider_chain(s, name, kind=kind, needs_edit=needs_edit, store=store, explicit=explicit)
        if not explicit:
            name = names[0] if names else name        # Wan's order (IMAGE_PRIORITY), not the default Tetapan stamped on the row
        provider = get_provider(providers, name, s, store, deadline)
        if kind == "video" and not getattr(provider, "video", True):
            # stopped before the still is drawn: a picture made for a video nobody can make is spent for nothing
            raise ProviderError(f"{name} makes pictures only: choose Replicate or OpenAI for a video", kind="request")

        read = read_reference(llm, row["reference_url"]) if mode == "recreate" else None
        if mode == "recreate":
            extra["read"] = read or None
            extra["read_model"] = (llm.last_model or llm.s.vision_model or llm.s.model) if (read and llm) else None
            if flow_a and not read and not (row.get("prompt") or "").strip():
                raise ProviderError("the news picture could not be read and there are no words to draw from; "
                                    "set VISION_MODEL to a model that sees pictures, or add a prompt")
        prompt = compose_prompt(row, read)
        log.info("%s: %s/%s via %s — %s", row_id, mode, kind, name, prompt[:80])

        def draw(provider: Provider) -> Generated:
            if needs_edit:
                return provider.generate(kind, row["reference_url"], prompt, options)
            kept = (row.get("meta") or {}) if kind == "video" else {}
            if kept.get("still_url"):
                # the still a failed try already paid for: only the video half is tried again
                still_url, still_path = kept["still_url"], kept.get("still_path")
                extra.update(still_url=still_url, still_path=still_path)
                return provider.generate("video", still_url, (row.get("prompt") or prompt), options)
            still = provider.generate_from_text(prompt, options)
            if kind != "video":
                return still
            still_url, still_path = _store(store, row_id, still, "-still")
            extra.update(still_url=still_url, still_path=still_path)
            try:
                store.table(db.MEDIA).update({"meta": {**(row.get("meta") or {}), "still_url": still_url,
                                                       "still_path": still_path}}).eq("id", row_id).execute()
            except Exception as exc:  # noqa: BLE001 - a retry then draws the still again, as before
                log.warning("%s: still not recorded (%s)", row_id, str(exc)[:160])
            return provider.generate("video", still_url, (row.get("prompt") or prompt), options)

        gen, name, tried = generate_with_failover(providers, names, s, store, draw, deadline=deadline, row_id=row_id)
        if not gen.data:
            raise ProviderError("provider returned no bytes")
        url, path = _store(store, row_id, gen)
        meta = {**(row.get("meta") or {}), **gen.meta, **extra, "bytes": len(gen.data),
                "sha256": hashlib.sha256(gen.data).hexdigest(), "content_type": gen.content_type,
                "generated_path": path, "final_prompt": prompt, "finished_at": datetime.now(UTC).isoformat(),
                "provider": name}
        if tried:
            meta["failover"] = tried              # who was asked first and why it could not, for the page
        db.finish_media(store, row_id, status="done", generated_media_url=url, provider=name, model=gen.model,
                        error=None, meta=meta, reference_read=_read_text(read))
        if row.get("post_id"):
            db.attach_media_to_draft(store, row["post_id"], row_id)
        log.info("%s: done → %s (%d bytes)", row_id, url, len(gen.data))
        return True
    except OutOfTime as exc:
        # the run's time, not the job, ran out: back to the queue with the attempt given back
        log.warning("%s: %s; handed back to the next run", row_id, exc)
        db.release_media(store, row)
        return False
    except Exception as exc:  # noqa: BLE001 - the row records it; the run continues
        attempts = int(row.get("attempts") or 0)
        final = isinstance(exc, ProviderError) or attempts >= s.max_attempts
        status = "error" if final else "pending"
        msg = f"{type(exc).__name__}: {str(exc)[:600]}"
        also = getattr(exc, "also_failed", None)
        if also:
            msg += " | also failed: " + "; ".join(f"{t['provider']}: {t['why'][:120]}" for t in also)[:600]
        log.error("%s: %s (attempt %d, → %s)", row_id, msg, attempts, status)
        # The row keeps the provider it was GIVEN: writing the runner's default here pinned every later Retry to it,
        # so three jobs kept asking Replicate for a key it never had after Cloudflare became the default (25 Sep 2026)
        db.finish_media(store, row_id, status=status, error=msg, provider=row.get("provider"),
                        reference_read=_read_text(read))
        return False


STOP_MARGIN = 60           # seconds past MEDIA_RUN_BUDGET a provider may still wait; downloads and uploads come after


def need_seconds(row: dict[str, Any], s: MediaSettings) -> int:
    """The least time left worth starting this job in. Less than that and it is handed back unstarted, since a job
    GitHub kills mid-way loses its attempt, and at a paid provider keeps running (and billing) with nobody to collect."""
    if row.get("mode") == "slides" and (row.get("meta") or {}).get("design") == "comic":
        return 2 * min(s.max_wait_image, 300) + 120     # a comic may be drawn twice and read back before it is lettered
    if row.get("mode") in ("slides", "clip", "fragrance", "upload") or (row.get("provider") or "").lower() == "unsplash":
        return 120
    if (row.get("type") or "image") == "video":
        return min(s.max_wait_video, 900) + 120
    return min(s.max_wait_image, 300) + 60


def main() -> int:
    started = time.monotonic()               # the ideas, FAQ, video and sweep steps below count against the budget too
    store = db.client(SupabaseSettings.load())
    from . import ai_config
    cfg = ai_config.read(store)                          # the AI settings Wan saved in the page (016), over GitHub's
    log.info(ai_config.describe(cfg))
    github_media, github_llm = MediaSettings.load(), LLMSettings.load()
    ai_config.record_github(store, "media", github_llm, github_media)   # shown under Settings → AI settings
    s = ai_config.media_for(store, github_media, cfg)
    api_status.attach(store, "media")
    llm = LLM(ai_config.llm_for(store, github_llm, job="ideas"))    # the ideas job may use Gemini (gemini_keys.py)
    from . import faq, ideas, trial
    trial_on = trial.start(store, llm, "media")         # the page's "Try Mireld for one run": Mireld is asked first

    # Flow A first, so the pictures an idea asks for are made in this same run.
    idea_note = ideas.run_all(store, llm)               # new ideas, then drafts Wan asked to revise (021)
    faq_note = faq.run(store, llm)
    from . import video
    video_note = video.run(store, llm)                 # long videos waiting to be read (supabase/011_video.sql)
    from . import watch
    watch_note = watch.run_if_due(store, llm, only_forced=True)   # the page's "sweep now" (the scrape keeps the daily clock)
    paste_note = watch.process_pasted(store, llm)       # links pasted in Regulatory / Latest publication (013)
    watch_note = "\n\n".join(x for x in (watch_note, paste_note) if x)

    from . import design as design_mod
    cleared = design_mod.purge_unconfirmed(store)       # design previews nobody confirmed within 7 days
    if cleared:
        log.info("%d unconfirmed design preview(s) cleared", cleared)
    from . import fragrance
    gone = fragrance.purge_unsaved(store)                # fragrance designs never saved within 7 days
    if gone:
        log.info("%d unsaved fragrance design(s) cleared", gone)
    recovered = db.recover_stale_media(store, s.stale_minutes, s.max_attempts)
    only_id = (os.environ.get("MEDIA_ONLY_ID") or "").strip() or None
    rows = db.claim_pending(store, s.batch, only_id)
    done = 0
    if rows:
        providers: dict[str, Provider] = {}
        # pictures first (slides may be drawn on them), the long clips last
        rows.sort(key=lambda r: {"slides": 1, "clip": 2}.get(r.get("mode"), 0))
        deadline = time.monotonic() + max(60, s.run_budget - (time.monotonic() - started))
        # the last moment a provider may still be WAITING: the run budget plus room for the download, the upload and
        # the steps after this loop, all inside media.yml's 40-minute job (MEDIA_RUN_BUDGET 1800 → about 35 minutes)
        stop_waiting = time.time() + (started + s.run_budget + STOP_MARGIN - time.monotonic())
        handed_back = []
        for r in rows:
            short = stop_waiting - time.time() < need_seconds(r, s)
            if time.monotonic() > deadline or short:
                db.release_media(store, r)          # the next run takes it, with no attempt spent
                handed_back.append(r)
                continue
            done += bool(process_row(store, r, s, providers, llm, deadline=stop_waiting))
        if handed_back:
            log.info("%d job(s) handed back unstarted: the run's time budget (%ds) is spent", len(handed_back), s.run_budget)
        rows = [r for r in rows if r not in handed_back]
        log.info("%d/%d generated", done, len(rows))
    else:
        log.info("nothing pending")
    trial_note = trial.finish(store, llm, "media") if trial_on else ""
    from . import sheet
    sheet_note = sheet.sync_log(store)
    summary_path = os.environ.get("GITHUB_STEP_SUMMARY")
    if summary_path:
        with open(summary_path, "a", encoding="utf-8") as fh:
            fh.write(f"## Semasa worker\n\n{idea_note}\n\n{faq_note}\n\n{video_note}\n\n{watch_note}\n\n"
                     f"{done}/{len(rows)} media jobs generated "
                     f"(default provider {s.provider}); {recovered} stuck job(s) put back in the queue\n\n{sheet_note}\n"
                     + (f"\n{trial_note}\n" if trial_note else ""))
    return 0 if done == len(rows) else 1


if __name__ == "__main__":
    sys.exit(main())
