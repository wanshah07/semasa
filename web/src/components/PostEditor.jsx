import { useEffect, useMemo, useRef, useState } from "react";
import { flagWords } from "../lib/complianceBm";
import { AlertTriangle, CalendarClock, Check, Eraser, ImagePlus, Info, RotateCcw, Save, Trash2, UploadCloud, X, XCircle } from "lucide-react";
import { TABLES, errText, supabase } from "../lib/SupabaseClient";
import { LIMITS, acceptRisk, charLen, hardCount, risksOf, normaliseSlides, platformsOf, scan, scanMedia, stripPromo, threadParts } from "../lib/compliance";
import { approvePosition, dueMs, duplicatesOf, handedOver, nextFreeSlot, refOf, slotGone, slotsOf, takenSet } from "../lib/slots";
import { withDecision } from "../lib/workflow";
import { fixNote } from "../lib/fixFull";
import { fitText } from "../lib/captionFit";
import PostWorkflow from "./PostWorkflow";
import PostPullBack from "./PostPullBack";
import PostRedraw from "./PostRedraw";
import PostResend from "./PostResend";
import PostStreamSwitch from "./PostStreamSwitch";
import { stampMYT } from "../lib/format";
import { refusal, removeReference, uploadReference } from "../lib/storage";
import { useLang } from "../lib/i18n";
import ImageLightbox, { useLightbox } from "./ImageLightbox";
import SlidesEditor, { fromRows, toRows } from "./SlidesEditor";
import { GROUNDS, bgUrlOf, defaultGround } from "../lib/cards/library";
import { isStudioLook } from "../lib/cards/studio";
import { lookValueOf, resolveLook, useDesigns } from "../lib/designs";
import { UnsplashCredit, UnsplashResults, UnsplashSearch, isUnsplash } from "./Unsplash";
import { startLook } from "../lib/lookChoice";
import Button from "./ui/Button";
import { Input, Label, Segmented, Select, TextArea } from "./ui/Field";

const PLAT_LABEL = { instagram: "Instagram", facebook: "Facebook", threads: "Threads", linkedin: "LinkedIn" };

/* One post, the way Studio's drawer worked: the words per language and platform, the source,
   the position, the pictures, and the same checks the publisher will run — live, as you type.
   Approve is offered only when nothing blocks. Changing an approved post sends it back to
   draft (the database does that, not this page), so what was approved is what goes out. */
export default function PostEditor({ post, posts = [], mediaById, mediaRows, log, brand, user, indoExtra, onToast, onChanged, onClose }) {
  const { t, lang: uiLang } = useLang();
  const [text, setText] = useState(post.text || {});
  const [lang, setLang] = useState(post.lang || (post.stream === "linkedin" ? "en" : "bm"));
  const [view, setView] = useState(post.lang || (post.stream === "linkedin" ? "en" : "bm"));
  const [citation, setCitation] = useState(post.citation || "");
  const [date, setDate] = useState(post.date || "");
  const [slot, setSlot] = useState(post.slot || "");
  const [mediaIds, setMediaIds] = useState(post.media_ids || []);
  const [slideRows, setSlideRows] = useState(toRows(post.slides));
  // the set's background: the last drawing's, else Studio's default for this domain or angle (Wan's own photographs)
  const [bg, setBg] = useState(() => (mediaRows.filter((m) => m.mode === "slides" && m.post_id === post.id && !m.meta?.design)
    .sort((a, b) => String(b.created_at).localeCompare(String(a.created_at)))[0]?.meta?.bg) || "none");
  // the carousel's look: the one its last drawing used, Semasa's own drawing when there is none
  // (a set the Canva bot built is not a look this page can draw, so it is skipped here)
  const { designs, defaultId, hiddenLooks } = useDesigns();
  const lastMeta = () => mediaRows.filter((m) => m.mode === "slides" && m.post_id === post.id && !m.meta?.design && m.meta?.look !== "canva")
    .sort((a, b) => String(b.created_at).localeCompare(String(a.created_at)))[0]?.meta;
  // a design the last drawing used comes back as that design; a post never drawn starts on the DEFAULT of My designs (else Semasa's own drawing)
  const lastLook = () => (lastMeta() ? lookValueOf(lastMeta(), designs) : startLook({ designs, defaultId, hidden: hiddenLooks }));
  const [look, setLook] = useState(lastLook);
  // "fit the design to each slide": on unless the last drawing was explicitly made with it off (a drawing from before
  // the option existed carries no flag, and gets the varied designs when it is drawn again)
  const [fit, setFit] = useState(() => (mediaRows.filter((m) => m.mode === "slides" && m.post_id === post.id && !m.meta?.design && m.meta?.look !== "canva")
    .sort((a, b) => String(b.created_at).localeCompare(String(a.created_at)))[0]?.meta?.fit) !== false);
  const [lookBlocked, setLookBlocked] = useState(null);
  const [rejecting, setRejecting] = useState(false);   // the Reject… form (drawn by PostWorkflow), opened from the action bar
  const [busy, setBusy] = useState(false);
  const [risking, setRisking] = useState(false);          // the second click of "approve with risk"
  const [newPic, setNewPic] = useState("");
  const [ownAlt, setOwnAlt] = useState("");
  const ownRef = useRef(null);

  // Reset only when this post changes in the database (another save, the worker attaching slides), never on a poll
  // that hands back the same row: that used to wipe an unsaved caption every 90 seconds.
  // A change to the SAME post takes a field from the database only where nothing was typed into it since the last
  // copy: the worker attaching a picture or slides bumps updated_at, and that used to throw away an unsaved caption.
  // New pictures are added to the ones being edited, so an attach is never lost either.
  const base = useRef(null);
  useEffect(() => {
    const l = post.lang || (post.stream === "linkedin" ? "en" : "bm");
    const fresh = { text: post.text || {}, lang: l, citation: post.citation || "", date: post.date || "",
      slot: post.slot || "", mediaIds: post.media_ids || [], slideRows: toRows(post.slides) };
    const old = base.current;
    base.current = { id: post.id, ...fresh };
    const same = (a, b) => JSON.stringify(a) === JSON.stringify(b);
    const take = (k, setter, now) => { if (!old || old.id !== post.id || same(now, old[k])) setter(fresh[k]); };
    take("text", setText, text); take("citation", setCitation, citation);
    take("date", setDate, date); take("slot", setSlot, slot); take("slideRows", setSlideRows, slideRows);
    if (!old || old.id !== post.id || same(lang, old.lang)) { setLang(l); setView(l); }
    if (!old || old.id !== post.id || same(mediaIds, old.mediaIds)) setMediaIds(fresh.mediaIds);
    else {
      const added = fresh.mediaIds.filter((id) => !old.mediaIds.includes(id) && !mediaIds.includes(id));
      if (added.length) setMediaIds((ids) => [...ids, ...added]);
    }
  }, [post.id, post.updated_at]); // eslint-disable-line react-hooks/exhaustive-deps
  useEffect(() => { setLook(lastLook()); }, [post.id]); // eslint-disable-line react-hooks/exhaustive-deps

  const reg = brand.regulab;
  const plats = platformsOf(post);                   // only the platforms this post was queued to (a Motion film), else its stream's
  const locked = post.status === "scheduled" || post.status === "posted";
  // a channel already in Buffer or LinkedIn: Buffer keeps that slot, those pictures and those words whatever the page does, so
  // the position, pictures, language and the captions already sent are frozen (supabase/072 refuses the same writes)
  const inBuffer = handedOver(post);
  const frozen = locked || inBuffer;
  const sentPlats = Object.keys(post.published || {});
  const capFrozen = (p) => locked || (inBuffer && view === lang && sentPlats.includes(p));
  // every caption inside its platform's limit (Wan, 22 Nov 2026: "caption untuk semua platform di bawah maksimum aksara"): what
  // Save and Approve write, and what the checks read. A caption a platform already holds is left as it is.
  const fittedText = useMemo(() => fitText(text, post.stream || "regulab", inBuffer ? sentPlats : []),
    [JSON.stringify(text), post.stream, inBuffer, sentPlats.join(",")]); // eslint-disable-line react-hooks/exhaustive-deps
  const chosen = mediaIds.map((id) => mediaById[id]).filter(Boolean);
  // a chosen picture opens in place, a slide set opens its slides one after another (never a blank new tab)
  const lbStart = {};
  const lbItems = [];
  for (const m of chosen) {
    if (m.type === "video") continue;
    const urls = m.mode === "slides" && m.meta?.slide_urls?.length ? m.meta.slide_urls : [m.generated_media_url || m.reference_url].filter(Boolean);
    lbStart[m.id] = lbItems.length;
    urls.forEach((u, i) => lbItems.push({ url: u, alt: m.meta?.alt || "", title: urls.length > 1 ? `${i + 1} / ${urls.length}` : (m.meta?.alt || "") }));
  }
  const lb = useLightbox(lbItems);
  const candidates = mediaRows.filter((m) => m.status === "done" && m.generated_media_url && !mediaIds.includes(m.id)
    && m.mode !== "slides" && (m.post_id === post.id || (post.idea_id && m.idea_id === post.idea_id)));
  const pending = mediaRows.filter((m) => (m.post_id === post.id) && m.mode !== "slides" && !isUnsplash(m)
    && (m.status === "pending" || m.status === "processing"));
  // this post's Unsplash searches still waiting for a pick (a picked one is an ordinary candidate picture)
  const unsplashOpen = mediaRows.filter((m) => m.post_id === post.id && isUnsplash(m) && !m.generated_media_url)
    .sort((a, b) => String(b.created_at).localeCompare(String(a.created_at))).slice(0, 2);
  // `slides` exists once supabase/006_slides.sql has run; before that the editor says so and saves nothing new
  const hasSlides = post.slides !== undefined;
  const slides = normaliseSlides(fromRows(slideRows));
  const slideJobs = mediaRows.filter((m) => m.mode === "slides" && m.post_id === post.id && !m.meta?.design)
    .sort((a, b) => String(b.created_at).localeCompare(String(a.created_at)));
  const pictures = mediaRows.filter((m) => m.post_id === post.id && m.type === "image" && m.mode !== "slides" && m.status === "done"
    && m.generated_media_url);
  // what the look preview draws on: the same picture the worker will fetch for this background choice
  const firstPicture = pictures.slice().sort((a, b) => String(a.created_at).localeCompare(String(b.created_at)))[0];
  const resolveBg = (token) => bgUrlOf(token, { postImage: firstPicture?.generated_media_url || "",
    mediaUrl: (id) => pictures.find((m) => m.id === id)?.generated_media_url || mediaById[id]?.generated_media_url || "" });
  const bgUrl = resolveBg(bg);
  const eyebrow = post.stream === "linkedin" ? (brand.linkedin?.angles?.[post.angle] || "") : (brand.regulab?.domains?.[post.domain] || "");
  const bgOptions = [["none", t("Kertas", "Paper")], ["post_image", t("Gambar pertama post", "Post's first picture")],
    ...pictures.map((m, i) => [m.id, `${t("Gambar {n}", "Picture {n}", { n: i + 1 })}${m.prompt ? `: ${m.prompt.slice(0, 28)}` : ""}`]),
    ...(bg && !["none", "post_image"].includes(bg) && !bg.startsWith("lib:") && !pictures.some((m) => m.id === bg)
      ? [[bg, t("Latar lukisan terakhir", "The last drawing's background")]] : []),
    ...GROUNDS.map((g) => [`lib:${g.k}`, `${t("Foto Wan", "Wan's photo")}: ${g.name}`])];

  // what the background picker (SlidesEditor) offers: this post's finished pictures with the photographer where Unsplash,
  // the searches still waiting for a pick, and the generations still being drawn
  const picker = {
    pictures: pictures.map((m, i) => ({ id: m.id, url: m.generated_media_url, credit: isUnsplash(m) ? m.meta?.credit?.name || "Unsplash" : "",
      creditMeta: isUnsplash(m) ? m.meta?.credit : null, label: m.prompt ? m.prompt.slice(0, 40) : t("Gambar {n}", "Picture {n}", { n: i + 1 }) })),
    unsplashOpen, pending, user, post, busy, onToast, onQueued: onChanged, onGenerate: (prompt) => queuePicture(prompt),
  };
  const current = { ...post, text: fittedText, lang, citation, date: date || null, slot: slot || null, media_ids: mediaIds,
    ...(hasSlides ? { slides } : {}),
    media: chosen.filter((m) => m.status === "done").map(scanMedia) };
  const flags = useMemo(() => scan(current, reg, reg.schedule, indoExtra), [JSON.stringify(current), reg, indoExtra]); // eslint-disable-line
  const [mediaState, setMediaState] = useState({ key: "", rows: [] });
  const idsKey = mediaIds.join(",");
  const rowsSig = mediaIds.map((id) => `${id}:${mediaById[id]?.status || "?"}`).join(",");
  useEffect(() => {
    let live = true;
    if (!mediaIds.length || !supabase) { setMediaState({ key: idsKey, rows: [] }); return undefined; }
    supabase.from(TABLES.media).select("id,status,generated_media_url").in("id", mediaIds)
      .then(({ data, error }) => { if (live && !error) setMediaState({ key: idsKey, rows: data || [] }); });
    return () => { live = false; };
  }, [idsKey, rowsSig]); // eslint-disable-line react-hooks/exhaustive-deps
  const checked = mediaState.key === idsKey;
  const gone = checked ? mediaIds.filter((id) => !mediaState.rows.some((m) => m.id === id)) : [];
  const unready = checked ? mediaState.rows.filter((m) => mediaIds.includes(m.id) && (m.status !== "done" || !m.generated_media_url)) : [];
  const hard = hardCount(flags);
  // a slot the publisher will no longer send (publisher.py: ws.regulab 45 minutes late, LinkedIn past li_send_day), and a slot
  // another post holds (one post to a slot, Wan 3 Oct 2026: supabase/026 refuses it, guard.py never sends the second). Neither
  // blocks any more (Wan, 22 Nov 2026: "kalau terlepas tarikh dan masa, auto cari next slot"): Approve puts the post on the next
  // free slot of its stream (approvePosition), and the publisher moves an approved post whose slot went by (rollforward.py).
  // Both are notes about the clock and the other posts, never saved in hard_flags.
  const past = ["draft", "approved", "rejected"].includes(post.status) && slotGone(post.stream, date, slot);
  const clash = date && slot ? posts.filter((p) => p.id !== post.id && (p.stream || "regulab") === (post.stream || "regulab")
    && p.status !== "rejected" && p.date === date && p.slot === slot) : [];
  const dups = useMemo(() => duplicatesOf({ ...post, text, lang, date: date || null }, posts), [post, text, lang, date, posts]);
  const movedPosition = (date || "") !== (post.date || "") || (slot || "") !== (post.slot || "");
  const willGo = post.status === "approved" ? null : approvePosition({ post, date, slot, posts, brand });
  const goesTo = willGo?.moved ? t("Lulus akan memindahkannya ke slot kosong seterusnya: {d} {s}.", "Approve moves it to the next free slot: {d} {s}.",
    { d: willGo.date, s: willGo.slot }) : !willGo && post.status !== "approved" ? t("Tiada slot kosong dalam 60 hari: pilih tarikh.",
    "No free slot in the next 60 days: pick a date.") : "";
  const shownFlags = !date || !slot
    ? [...flags, { hard: false, where: t("Kedudukan", "Position"), msg: `${t("belum ada tarikh dan slot.", "no date and slot yet.")} ${goesTo}`.trim() }]
    : past ? [...flags, { hard: false, where: t("Kedudukan", "Position"), msg: `${post.stream === "linkedin"
      ? t("slot ini sudah lepas: penerbit tidak menghantar post LinkedIn selepas harinya (slot selepas 19:20 dihantar pada 06:20 esoknya).",
        "this slot has passed: the publisher never sends a LinkedIn post after its day (a slot after 19:20 goes at 06:20 the next day).")
      : t("slot ini sudah lepas: penerbit tidak menghantar post yang lewat lebih 45 minit.",
        "this slot has passed: the publisher never sends a post more than 45 minutes late.")} ${post.status === "approved"
      ? t("Penerbit memindahkannya ke slot kosong seterusnya pada lariannya yang berikut.", "The publisher moves it to the next free slot at its next run.")
      : goesTo}`.trim() }]
      : [...flags];
  if (clash.length && !locked) shownFlags.push({ hard: false, where: t("Kedudukan", "Position"), msg: `${t(
    "slot ini sudah dipegang oleh: {h}. Satu slot, satu post.",
    "this slot is already held by: {h}. One post to a slot.", { h: clash.map((p) => p.hook || p.id.slice(0, 8)).join(" · ") })} ${goesTo}`.trim() });
  if (dups.length && !locked) shownFlags.push({ hard: true, where: t("Duplikasi", "Duplicate"), msg: t(
    "perkataan yang sama sudah ada pada: {h}. Ubah ayatnya atau tolak salah satu post.",
    "these words are already in: {h}. Change the wording or reject one of the two posts.", { h: dups.map((p) => `${p.hook || p.id.slice(0, 8)} (${p.date || "-"})`).join(" · ") }) });
  // the publisher refuses a post whose attached picture was deleted or never finished (publisher.py not_ready/gone);
  // read from the database, because the Media list holds only the newest rows
  // Wan, 22 Nov 2026: "fix any blocker or remove blocker": a deleted or failed picture is a note, not a block. The publisher sends
  // the post with the pictures that are ready (backend publisher.py), and the buttons below keep or remove the failed ones.
  const failedPics = unready.filter((m) => m.status === "error");
  if (gone.length) shownFlags.push({ hard: false, where: t("Gambar", "Pictures"), msg: t("{n} gambar yang dilampirkan sudah dipadam: post dihantar tanpanya",
    "{n} attached picture(s) were deleted: the post goes without them", { n: gone.length }) });
  if (unready.length) shownFlags.push({ hard: false, where: t("Gambar", "Pictures"), msg: failedPics.length
    ? t("{n} gambar gagal: post dihantar dengan gambar yang siap. Simpan atau buang di bawah.", "{n} picture(s) failed: the post goes with the pictures that are ready. Keep or remove them below.", { n: failedPics.length })
    : t("{n} gambar masih dilukis: post menunggunya", "{n} picture(s) still being drawn: the post waits for them", { n: unready.length }) });
  // ARTWORK STILL BEING DRAWN STOPS THE APPROVAL (12 Dec 2026). A carousel job is never on media_ids until it is done, so
  // nothing above saw it, and a post approved meanwhile never got its pictures (the worker attaches to a draft only).
  const drawing = post.status === "draft" ? mediaRows.filter((m) => m.post_id === post.id && !isUnsplash(m)
    && (m.status === "pending" || m.status === "processing")) : [];
  if (drawing.length) shownFlags.push({ hard: true, where: t("Gambar", "Pictures"), msg: t("{n} gambar masih dilukis: luluskan selepas ia siap",
    "{n} picture(s) still being drawn: approve once they are ready", { n: drawing.length }) });
  const blocking = hard + (dups.length ? 1 : 0) + (drawing.length ? 1 : 0);   // a passed or held slot moves at Approve

  function setCaption(lg, plat, v) {
    setText((prev) => ({ ...prev, [lg]: { ...(prev[lg] || {}), [plat]: v } }));
  }

  async function write(patch, msg) {
    setBusy(true);
    const { data, error } = await supabase.from(TABLES.posts).update(patch).eq("id", post.id).select().single();
    setBusy(false);
    if (error) return onToast(errText(error), "danger");
    if (post.status === "approved" && patch.status === undefined && data.status === "draft") {
      onToast(t("Disimpan. Post ini diubah selepas diluluskan, jadi ia kembali ke draf: luluskan semula.",
        "Saved. This post was changed after approval, so it went back to draft: approve it again."), "warn");
    } else onToast(msg, "ok");
    onChanged();
  }

  // Wan, 23 Nov 2026: "if got blocker, put the fix button so your worker can fix the blocker". The hard blockers go to the worker as a
  // revise note (the same job as "Revise with a note": the caption and hook are written again, the facts are never changed).
  const workerCanFix = blocking > 0 && !locked && post.status === "draft" && "revise_state" in post && !post.revise_state;
  async function askWorkerFix() {
    if (dirty) return onToast(t("Simpan suntingan anda dahulu: Semasa membetulkan perkataan yang disimpan.", "Save your edits first: Semasa fixes the saved words."), "warn");
    setBusy(true);
    const { error } = await supabase.from(TABLES.posts).update({ revise_note: fixNote(shownFlags), revise_state: "new", revise_error: null }).eq("id", post.id);
    setBusy(false);
    if (error) return onToast(errText(error), "danger");
    onToast(t("Dihantar. Semasa membetulkan perkara yang menyekat; perkataan lama disimpan dalam Sejarah.", "Sent. Semasa is fixing what blocks it; the old words are kept in History."), "ok");
    onChanged();
  }

  const content = () => ({ text: fittedText, lang, citation, date: date || null, slot: slot || null, media_ids: mediaIds,
    ...(hasSlides ? { slides } : {}), flags, hard_flags: hard });
  // the decision record rides on the same write, only once 021 has added the column (a row read before it has no key)
  const decided = (action, note = "") => ("decisions" in post ? { decisions: withDecision(post, action, note) } : {});
  const dirty = JSON.stringify(text) !== JSON.stringify(post.text || {}) || citation !== (post.citation || "")
    || (date || "") !== (post.date || "") || (slot || "") !== (post.slot || "")
    || JSON.stringify(mediaIds) !== JSON.stringify(post.media_ids || []);

  // Approve keeps the post's own slot while it is still usable; with no slot, a slot gone by or a slot another post holds it
  // goes on the next free slot of its stream (Wan, 22 Nov 2026: "auto cari next slot"). The slots are re-read from the database
  // first (the list on screen can be a poll behind), and the database's own slot guard (supabase/026) still has the last word.
  // APPROVE WITH RISK (Wan, 23 Dec 2026): when the fact checker is the only thing in the way, Wan may approve over it. The statements
  // he was shown are recorded on the post and in its history; any other blocker still stops it.
  const riskFacts = blocking === hard ? risksOf(flags) : [];
  async function approve(withRisk = false) {
    const fact = withRisk === true && riskFacts.length ? acceptRisk(post.fact_check, riskFacts, "page", new Date().toISOString()) : null;
    const riskFlags = fact ? scan({ ...current, fact_check: fact }, reg, reg.schedule, indoExtra) : null;
    setBusy(true);
    const { data: live, error } = await supabase.from(TABLES.posts).select("id,stream,status,date,slot")
      .eq("stream", post.stream || "regulab").neq("status", "rejected").gte("date", new Date(Date.now() + 8 * 3600_000).toISOString().slice(0, 10));
    setBusy(false);
    if (error) return onToast(errText(error), "danger");
    const pos = approvePosition({ post, date, slot, posts: live || posts, brand });
    if (!pos) return onToast(t("Tiada slot kosong dalam 60 hari: pilih tarikh dahulu.", "No free slot in the next 60 days: pick a date first."), "warn");
    if (pos.moved) { setDate(pos.date); setSlot(pos.slot); }
    const was = `${pos.from?.date || "-"} ${pos.from?.slot || ""}`.trim();
    const moveNote = pos.moved ? `moved from ${was} to ${pos.date} ${pos.slot}: ${{ none: "it had no date or slot", past: "its slot had passed", taken: "its slot was held by another post" }[pos.why]}` : "";
    const note = [fact ? `with risk: ${riskFacts.join(" | ")}`.slice(0, 700) : "", moveNote].filter(Boolean).join("; ");
    await write({ ...content(), ...(fact ? { fact_check: fact, flags: riskFlags, hard_flags: hardCount(riskFlags) } : {}),
      date: pos.date, slot: pos.slot, status: "approved", ...decided("approved", note) },
      pos.moved ? t("Diluluskan, dan dipindah ke {d} {s} (slot kosong seterusnya).", "Approved, and moved to {d} {s} (the next free slot).", { d: pos.date, s: pos.slot })
        : t("Diluluskan.", "Approved."));
  }

  // Restore goes back on its own slot while that is still ahead and free, else on the next free one for the stream
  // (Studio's restoreDraft put two posts on one slot until it asked claimSlot; the slot is re-read from the database
  // first, since the list on screen can be a poll behind)
  async function restore() {
    setBusy(true);
    const { data: live, error } = await supabase.from(TABLES.posts).select("id,stream,status,date,slot")
      .eq("stream", post.stream || "regulab").neq("status", "rejected").gte("date", new Date(Date.now() + 8 * 3600_000).toISOString().slice(0, 10));
    setBusy(false);
    if (error) return onToast(errText(error), "danger");
    const all = live || posts;
    const ownFree = post.date && post.slot && dueMs(post.date, post.slot) > Date.now() + 30 * 60_000
      && !takenSet(all, post.stream || "regulab", post.id).has(`${post.date} ${post.slot}`);
    const pos = ownFree ? { date: post.date, slot: post.slot }
      : nextFreeSlot({ posts: all, brand, stream: post.stream || "regulab", domain: post.domain, skipId: post.id, fromDate: post.date });
    const moved = pos && (pos.date !== post.date || pos.slot !== post.slot);
    await write({ status: "draft", ...(pos ? { date: pos.date, slot: pos.slot } : {}),
      ...decided("restored", moved ? `from ${post.date || "-"} ${post.slot || ""}` : "") },
    moved ? t("Dipulihkan ke draf, dipindah ke {d} {s} (slot asal sudah lepas atau diambil).", "Restored to draft, moved to {d} {s} (its slot had passed or was taken).", { d: pos.date, s: pos.slot })
      : pos ? t("Dipulihkan ke draf.", "Restored to draft.") : t("Dipulihkan ke draf. Tiada slot kosong dalam 60 hari: pilih tarikh.", "Restored to draft. No free slot in 60 days: pick a date."));
  }

  // Studio's "Fix →": from a flag to the field it is about (the other language's caption opens that language first)
  function fixTarget(where) {
    const w = String(where || "");
    const plat = (w.match(/\((instagram|facebook|threads|linkedin)\)/) || [])[1];
    if (plat) return { id: `cap-${post.id}-${plat}`, other: /variant/.test(w) };
    if (/^(Slide|Carousel|Slides|Sources)/.test(w)) return { id: `slides-${post.id}` };
    if (/^(Position|Kedudukan|Rota)/.test(w)) return { id: `date-${post.id}` };
    if (/^(Pictures|Gambar|Post|Design)/.test(w)) return { id: `pics-${post.id}` };
    return null;
  }
  function jump(where) {
    const to = fixTarget(where);
    if (!to) return;
    if (to.other) setView(lang === "bm" ? "en" : "bm"); else if (/^cap-/.test(to.id)) setView(lang);
    window.setTimeout(() => {
      const el = document.getElementById(to.id);
      if (!el) return;
      el.scrollIntoView({ behavior: "smooth", block: "center" });
      if (el.focus && /^(cap|date)-/.test(to.id)) el.focus({ preventScroll: true });
    }, 60);
  }

  function takeNextFree() {
    const pos = nextFreeSlot({ posts, brand, stream: post.stream || "regulab", domain: post.domain, skipId: post.id });
    if (!pos) return onToast(t("Tiada slot kosong dalam 60 hari.", "No free slot in the next 60 days."), "warn");
    setDate(pos.date); setSlot(pos.slot);
    onToast(t("{d} {s} dipilih. Tekan Simpan.", "{d} {s} chosen. Press Save.", { d: pos.date, s: pos.slot }), "info");
  }

  // the ask and the brand's website out of every caption, in one click; the words stay on screen until Save
  const promo = (() => {
    let n = 0;
    for (const lg of Object.keys(text || {})) for (const v of Object.values(text[lg] || {})) n += stripPromo(v, reg).removed.length;
    return n;
  })();
  function stripAll() {
    const out = {};
    for (const [lg, byPlat] of Object.entries(text || {})) {
      out[lg] = {};
      for (const [p, v] of Object.entries(byPlat || {})) out[lg][p] = stripPromo(v, reg).text;
    }
    setText(out);
    onToast(t("{n} ayat seruan atau laman web dibuang. Semak, kemudian Simpan.", "{n} ask or website sentence(s) removed. Check, then Save.", { n: promo }), "info");
  }

  async function renderSlides(refresh = false) {
    if (!slides.length) return onToast(t("Tulis sekurang-kurangnya satu slaid.", "Write at least one slide."), "warn");
    if (lookBlocked) return onToast(lookBlocked === "photo"
      ? t("Reka bentuk Foto perlu gambar latar.", "The Photo design needs a background picture.")
      : t("Ada slaid terlalu penuh untuk reka bentuk ini.", "A slide is too full for this design."), "warn");
    setBusy(true);
    const rl = resolveLook(look, designs);                         // "d:<id>": the saved design rides on the job as a snapshot
    const saved = await supabase.from(TABLES.posts).update(content()).eq("id", post.id).select().single();
    if (saved.error) { setBusy(false); return onToast(errText(saved.error), "danger"); }
    const { error } = await supabase.from(TABLES.media).insert({
      mode: "slides", type: "image", prompt: "", status: "pending", created_by: user.id,
      post_id: post.id, idea_id: post.idea_id,
      meta: { flow: "B", slides, stream: post.stream, citation, domain: post.domain, angle: post.angle,
        bg: bg === "none" && rl.pack?.bg ? rl.pack.bg : bg, look: rl.look, fit: fit && rl.look !== "classic",
        ...(refresh === true ? { refresh: true } : {}),                // a new job draws the cover and every illustration again
        ...(rl.pack ? { design_pack: rl.pack, design_id: rl.id } : {}) },
    });
    setBusy(false);
    if (error) {
      return onToast(/mode_check/.test(errText(error))
        ? t("Slaid belum disediakan dalam pangkalan data: jalankan supabase/006_slides.sql sekali.",
          "Slides are not set up in the database yet: run supabase/006_slides.sql once.") : errText(error), "danger");
    }
    onToast(post.status === "approved" && saved.data.status === "draft"
      ? t("Disimpan (post kembali ke draf) dan slaid dalam giliran untuk dilukis.",
        "Saved (post went back to draft) and slides queued for drawing.")
      : t("Disimpan. Slaid dalam giliran untuk dilukis.", "Saved. Slides queued for drawing."), "ok");
    onChanged();
  }

  // "Build from the caption and draw": the slides are built in the editor, and the next render (after they are in `slides`) queues the
  // worker to draw the cover and an illustration for each slide from its words
  const [drawNext, setDrawNext] = useState(0);
  useEffect(() => { if (drawNext) { setDrawNext(0); renderSlides(true); } }, [drawNext]); // eslint-disable-line react-hooks/exhaustive-deps

  // one carousel per post: a set chosen here replaces the post's earlier set, in the same place
  function chooseSet(id) {
    // the carousel's own sets only: a Design-tab poster is also mode "slides" and must stay on the post
    const old = new Set(mediaRows.filter((m) => m.mode === "slides" && !m.meta?.design).map((m) => m.id));
    setMediaIds((ids) => {
      const at = Math.max(0, ids.findIndex((x) => old.has(x)));
      const kept = ids.filter((x) => !old.has(x));
      kept.splice(Math.min(at, kept.length), 0, id);
      return kept;
    });
    onToast(t("Set slaid dipilih. Tekan Simpan.", "Slide set chosen. Press Save."), "info");
  }

  // the Pictures section's own box and the background picker's Generate tab both queue the same job; true = queued
  async function queuePicture(promptIn) {
    const prompt = (typeof promptIn === "string" ? promptIn : newPic).trim();
    if (!prompt || busy) return false;
    setBusy(true);                      // a double click queued two jobs
    const { error } = await supabase.from(TABLES.media).insert({
      mode: "prompt", type: "image", prompt, status: "pending", created_by: user.id,
      post_id: post.id, idea_id: post.idea_id, meta: { alt: "", flow: "B" },
    });
    setBusy(false);
    if (error) { onToast(errText(error), "danger"); return false; }
    if (typeof promptIn !== "string") setNewPic("");
    onToast(t("Gambar baharu dalam giliran.", "New picture queued."), "ok"); onChanged();
    return true;
  }

  // Wan's own picture, used as it is (supabase/022, backend/semasa/own_picture.py): the worker checks it, makes a clean
  // JPEG, hosts it for good and attaches it to this draft. Nothing is generated and nothing is paid for.
  async function uploadOwn(files) {
    const list = [...(files || [])];
    if (!list.length || busy) return;
    setBusy(true);
    let queued = 0;
    for (const f of list) {
      const why = refusal(f);
      if (why) { onToast(`${f.name}: ${why}`, "warn"); continue; }
      let up;
      try { up = await uploadReference(user, f); } catch (e) { onToast(e.message, "danger"); continue; }
      const { error } = await supabase.from(TABLES.media).insert({
        mode: "upload", type: "image", prompt: "", status: "pending", created_by: user.id, reference_url: up.url,
        reference_path: up.path, post_id: post.id, idea_id: post.idea_id, meta: { flow: "B", alt: ownAlt.trim(), name: f.name },
      });
      if (error) {
        await removeReference(up.path);          // no orphan file for a job that was never queued
        onToast(/mode_check/.test(errText(error))
          ? t("Muat naik gambar sendiri belum disediakan: jalankan supabase/022_studio_extras.sql sekali.",
            "Uploading your own picture is not set up yet: run supabase/022_studio_extras.sql once.") : errText(error), "danger");
        break;
      }
      queued++;
    }
    setBusy(false);
    if (ownRef.current) ownRef.current.value = "";
    if (queued) {
      setOwnAlt("");
      onToast(t("{n} gambar anda dalam giliran: ia disemak, dihoskan dan masuk ke post ini sendiri.",
        "{n} picture(s) of yours queued: checked, hosted and added to this post by themselves.", { n: queued }), "ok");
      onChanged();
    }
  }

  const slots = slotsOf(brand, post.stream || "regulab");
  const myLog = log.filter((l) => l.post_id === post.id).slice(0, 12);

  return (
    <div className="space-y-4">
      <PostPullBack post={post} onToast={onToast} onChanged={onChanged} />
      <PostRedraw post={post} media={mediaState.rows.filter((m) => mediaIds.includes(m.id))} onToast={onToast} onChanged={onChanged} />
      <PostResend post={post} posts={posts} brand={brand} onToast={onToast} onChanged={onChanged} />
      <PostStreamSwitch post={post} user={user} onToast={onToast} onChanged={onChanged} />
      <div className="flex flex-wrap items-center gap-3">
        <Segmented value={view} onChange={setView} options={[["bm", "BM"], ["en", "EN"]]} />
        <span className="text-xs text-muted">{t("Bahasa yang dihantar:", "Language sent:")}</span>
        <Select value={lang} onChange={setLang} options={[["bm", "BM"], ["en", "EN"]]} disabled={frozen} aria-label={t("Bahasa dihantar", "Language sent")} />
        {onClose && <button type="button" onClick={onClose} className="ml-auto text-sm text-muted hover:text-ink" aria-label={t("Tutup", "Close")}><X size={16} /></button>}
      </div>

      {plats.map((p) => {
        const v = ((text[view] || {})[p]) || "";
        const lim = (LIMITS[post.stream] || {})[p];
        // a thread (Threads): the posts are separated by a line holding only ---, each has the limit (Wan, 10 Nov 2026)
        const parts = lim?.parts ? threadParts(v, lim.separator || "---") : null;
        const over = lim && (parts ? parts.length > lim.parts || parts.some((x) => charLen(x) > lim.max) : charLen(v) > lim.max);
        const fitted = ((fittedText[view] || {})[p]) ?? v;
        const shortens = !capFrozen(p) && fitted !== v;
        return (
          <label key={p} className="block">
            <Label hint={parts && parts.length > 1
              ? `${t("{n} post berantai", "{n} posts in the thread", { n: parts.length })}: ${parts.map((x) => charLen(x)).join(" · ")} / ${lim.max}${view !== lang ? ` · ${t("tidak dihantar", "not sent")}` : ""}`
              : `${charLen(v)}${lim ? ` / ${lim.max}` : ""} ${t("aksara", "characters")}${view !== lang ? ` · ${t("tidak dihantar", "not sent")}` : ""}`}>{PLAT_LABEL[p]}</Label>
            {lim?.parts && <p className="mb-1 text-[11px] text-muted">{t("Asingkan setiap post dengan satu baris yang hanya ada ---. Post pertama membawa gambar.", "Separate each post with a line holding only ---. The first post carries the picture.")}</p>}
            <TextArea id={`cap-${post.id}-${p}`} rows={p === "threads" ? 10 : 7} value={v} disabled={capFrozen(p)} onChange={(e) => setCaption(view, p, e.target.value)}
              className={over ? "border-danger" : ""} />
            {shortens && (
              <p className="mt-1 flex flex-wrap items-center gap-2 text-[11px] text-warn">
                {lim?.parts
                  ? t("Melebihi had Threads ({m} aksara setiap post, {n} post). Bila Simpan atau Luluskan, ia disusun semula dan perenggan hujung dibuang supaya muat.",
                    "Over the Threads limit ({m} characters a post, {n} posts). On Save or Approve it is rearranged and the last paragraphs come out so it fits.", { m: lim.max, n: lim.parts })
                  : t("Melebihi had {m} aksara ({c} sekarang). Bila Simpan atau Luluskan, perenggan hujung dibuang supaya muat ({f}).",
                    "Over the {m}-character limit ({c} now). On Save or Approve the last paragraphs come out so it fits ({f}).", { m: lim?.max, c: v.length, f: fitted.length })}
                <button type="button" className="underline hover:text-ink" onClick={() => setCaption(view, p, fitted)}>
                  {t("Pendekkan sekarang", "Shorten now")}</button>
              </p>
            )}
          </label>
        );
      })}

      <label className="block"><Label hint={t("instrumen / pengawal selia, bukan portal berita", "instrument / regulator, not a news portal")}>
        {t("Sumber", "Source")}</Label>
        <Input value={citation} disabled={locked} onChange={(e) => setCitation(e.target.value)} /></label>

      <div className="flex flex-wrap items-end gap-3">
        <label><Label>{t("Tarikh (MYT)", "Date (MYT)")}</Label><Input id={`date-${post.id}`} type="date" value={date || ""} disabled={frozen} onChange={(e) => setDate(e.target.value)} className="w-44" /></label>
        <label><Label>Slot</Label><Select value={slot && !slots.includes(slot) ? "other" : slot || ""} disabled={frozen}
          onChange={(v) => setSlot(v === "other" ? (slot && !slots.includes(slot) ? slot : "10:00") : v)}
          options={[["", t("Tiada", "None")], ...slots.map((s) => [s, s]), ["other", t("Masa lain…", "Another time…")]]} /></label>
        {slot && !slots.includes(slot) && (
          <label><Label>{t("Masa (MYT)", "Time (MYT)")}</Label><Input type="time" value={slot} disabled={frozen} onChange={(e) => setSlot(e.target.value)} className="w-32" /></label>
        )}
        {!frozen && <Button type="button" size="sm" variant="ghost" onClick={takeNextFree}><CalendarClock size={12} /> {t("Slot kosong seterusnya", "Next free slot")}</Button>}
        {date && slot && <span className="self-center text-[11px] text-muted">{refOf({ ...post, date, slot }, brand)}</span>}
      </div>
      {inBuffer && !locked && (
        <p className="-mt-2 flex items-start gap-1.5 text-[12px] text-muted"><Info size={12} className="mt-0.5 shrink-0" />
          {t("Sudah diserahkan kepada Buffer atau LinkedIn: {c}. Buffer memegang slot, gambar dan kapsyen itu, jadi tarikh, slot, gambar, bahasa dan kapsyen saluran itu dikunci, dan post ini tidak boleh dikembalikan ke draf, ditolak atau dilepaskan slotnya. Kapsyen saluran yang belum dihantar masih boleh diubah.",
            "Already handed to Buffer or LinkedIn: {c}. Buffer holds that slot, those pictures and that caption, so the date, slot, pictures, language and those channels' captions are locked, and this post cannot go back to draft, be rejected or have its slot released. The captions of channels not sent yet can still be changed.",
            { c: sentPlats.map((c) => PLAT_LABEL[c] || c).join(", ") })}</p>
      )}
      {clash.length > 0 && !locked && (
        <p className="-mt-2 text-[12px] text-muted">{t("Slot ini sudah dipegang oleh: {h}. Satu slot, satu post: Lulus akan meletakkannya pada slot kosong seterusnya.",
          "This slot is already held by: {h}. One post to a slot: Approve puts it on the next free slot instead.", { h: clash.map((p) => p.hook || p.id.slice(0, 8)).join(" · ") })}</p>
      )}

      {dups.length > 0 && !locked && (
        <p className="-mt-2 text-[12px] text-danger">{t("Perkataan yang sama sudah ada pada: {h}. Ia tidak boleh diluluskan; ubah ayatnya atau tolak salah satu.",
          "These words are already in: {h}. It cannot be approved; change the wording or reject one of the two.",
          { h: dups.map((p) => `${p.hook || p.id.slice(0, 8)} (${p.date || "-"} ${p.slot || ""}, ${p.status})`).join(" · ") })}</p>
      )}

      <div id={`pics-${post.id}`}>
        <Label hint={t("urutan = urutan dihantar", "order = order sent")}>{t("Gambar", "Pictures")}</Label>
        <div className="flex flex-wrap gap-2">
          {chosen.map((m) => (
            <span key={m.id} className="relative">
              {m.mode === "slides" && <span className="absolute bottom-1 left-1 z-10 rounded bg-ink/80 px-1 text-[10px] text-bg">{t("{n} slaid", ["{n} slide", "{n} slides"], { n: m.meta?.count || "?" })}</span>}
              {m.meta?.film_purged_at || m.meta?.files_purged_at
                ? <span className="flex h-36 w-36 items-center justify-center rounded-tile bg-surface-2 p-2 text-center text-[11px] text-muted sm:h-32 sm:w-32 lg:h-24 lg:w-24"
                  title={m.meta.film_purged_at || m.meta.files_purged_at}>{t("{kind} dipadam kekal {n} jam selepas diterbitkan.", "{kind} deleted for good {n} hours after posting.",
                    { kind: m.type === "video" ? "Video" : t("Gambar", "Picture"), n: m.meta.purge_hours || 72 })}</span>
                : m.type === "video"
                ? <video src={m.generated_media_url} className="h-36 w-36 rounded-tile bg-black object-cover sm:h-32 sm:w-32 lg:h-24 lg:w-24" muted />
                : <button type="button" onClick={() => lbStart[m.id] !== undefined && lb.open(lbStart[m.id])} className="block cursor-zoom-in"
                  title={t("Klik untuk melihat besar", "Click to view large")}>
                  <img src={m.generated_media_url || m.reference_url} alt={m.meta?.alt || ""} className="h-36 w-36 rounded-tile object-cover sm:h-32 sm:w-32 lg:h-24 lg:w-24" /></button>}
              {!frozen && <button type="button" aria-label={t("Buang gambar", "Remove picture")} onClick={() => setMediaIds((ids) => ids.filter((x) => x !== m.id))}
                className="absolute -right-1 -top-1 rounded-full bg-ink p-0.5 text-bg"><X size={11} /></button>}
            </span>
          ))}
          {!chosen.length && <span className="text-xs text-muted">{t("Belum ada gambar dipilih.", "No picture chosen yet.")}</span>}
        </div>
        {!frozen && candidates.length > 0 && (
          <div className="mt-2 flex flex-wrap items-center gap-2">
            <span className="text-[11px] text-muted">{t("Tambah:", "Add:")}</span>
            {candidates.map((m) => (
              <button type="button" key={m.id} onClick={() => setMediaIds((ids) => [...ids, m.id])} title={m.prompt}>
                {m.type === "video"
                  ? <video src={m.generated_media_url} className="h-24 w-24 rounded-tile bg-black object-cover opacity-80 hover:opacity-100 lg:h-14 lg:w-14" muted />
                  : <img src={m.generated_media_url} alt="" className="h-24 w-24 rounded-tile object-cover opacity-80 hover:opacity-100 lg:h-14 lg:w-14" />}
              </button>
            ))}
          </div>
        )}
        {pending.length > 0 && <p className="mt-1 text-[11px] text-muted">
          {t("{n} gambar sedang dijana; ia masuk ke sini sendiri selagi post ini draf.",
            "{n} pictures being generated; they come in here by themselves while this post is a draft.", { n: pending.length })}</p>}
        {!frozen && (
          <div className="mt-2 flex gap-2">
            <Input value={newPic} onChange={(e) => setNewPic(e.target.value)} placeholder={t("Jana gambar lain: terangkan gambarnya…", "Generate another picture: describe it…")} />
            <Button type="button" size="sm" variant="soft" onClick={queuePicture} disabled={!newPic.trim() || busy}><ImagePlus size={12} /> {t("Jana", "Generate")}</Button>
          </div>
        )}
        {!frozen && (
          <div className="mt-2 flex flex-col gap-2 sm:flex-row sm:items-center">
            <Input value={ownAlt} onChange={(e) => setOwnAlt(e.target.value)} maxLength={300}
              placeholder={t("Teks alt untuk gambar anda (pilihan)", "Alt text for your picture (optional)")} />
            <input ref={ownRef} type="file" accept="image/png,image/jpeg,image/webp,image/gif" multiple className="hidden"
              onChange={(e) => uploadOwn(e.target.files)} aria-label={t("Muat naik gambar sendiri", "Upload your own picture")} />
            <Button type="button" size="sm" variant="soft" disabled={busy} onClick={() => ownRef.current?.click()} className="shrink-0">
              <UploadCloud size={12} /> {t("Muat naik gambar sendiri", "Upload your own picture")}</Button>
          </div>
        )}
        {!frozen && (
          <div className="mt-2">
            <UnsplashSearch user={user} postId={post.id} ideaId={post.idea_id} stream={post.stream} onToast={onToast} onQueued={onChanged} compact />
            {unsplashOpen.map((m) => (
              <div key={m.id} className="mt-2 rounded-tile border border-line"><UnsplashResults row={m} onToast={onToast} onPicked={onChanged} /></div>
            ))}
          </div>
        )}
        {chosen.filter(isUnsplash).map((m) => <UnsplashCredit key={m.id} row={m} className="mt-1" />)}
      </div>

      {hasSlides ? (
        <div id={`slides-${post.id}`}><SlidesEditor post={post} rows={slideRows} setRows={setSlideRows} locked={frozen} jobs={slideJobs}
          attachedIds={mediaIds} bg={bg} setBg={setBg} bgOptions={bgOptions} busy={busy}
          onRender={() => renderSlides(false)} onRefresh={() => renderSlides(true)} onBuildAndDraw={() => setDrawNext(Date.now())} onUse={chooseSet} look={look} fit={fit} setFit={setFit}
          setLook={(k) => { setLook(k); if (isStudioLook(k) && bg === "none" && defaultGround(post)) setBg(defaultGround(post)); }}
          preview={{ eyebrow, citation, bgUrl, brand: reg }} blocked={lookBlocked} setBlocked={setLookBlocked} resolveBg={resolveBg}
          onToast={onToast} picker={picker} captionPost={{ stream: post.stream, hook: post.hook || "",
            caption: ((text[lang] || {})[post.stream === "linkedin" ? "linkedin" : "instagram"]) || ((text[lang] || {}).facebook) || "" }} /></div>
      ) : (
        <p className="rounded-tile border border-dashed border-line p-3 text-[12px] text-muted">
          {t("Slaid carousel belum tersedia: jalankan", "Carousel slides are not available yet: run")} <code>supabase/006_slides.sql</code>{" "}
          {t("sekali di Supabase SQL editor.", "once in the Supabase SQL editor.")}
        </p>
      )}

      <div className="rounded-tile border border-line p-3">
        <p className={`flex items-center gap-1.5 text-sm font-medium ${blocking ? "text-danger" : "text-ok"}`}>
          {blocking ? <AlertTriangle size={14} /> : <Check size={14} />}
          {blocking ? t("{n} perkara menyekat kelulusan", ["{n} item blocking approval", "{n} items blocking approval"], { n: blocking }) : t("Semakan lulus", "Checks passed")}
        </p>
        <ul className="mt-2 space-y-1 text-[12px]">
          {shownFlags.map((f, i) => (
            <li key={i} className={f.hard ? "text-danger" : "text-muted"}>
              {f.hard ? "■" : "□"} <b>{flagWords(f, uiLang).where}</b>: {flagWords(f, uiLang).msg}
              {!locked && fixTarget(f.where) && <button type="button" className="ml-1 underline decoration-dotted hover:text-ink"
                onClick={() => jump(f.where)}>{t("Betulkan →", "Fix →")}</button>}
            </li>
          ))}
        </ul>
        {post.fact_check?.key && !locked && <p className="mt-2 text-[12px] text-muted" data-fact-check>{post.fact_check.read === "none"
          ? t("Semakan fakta: tiada sumber untuk dibandingkan.", "Fact check: there is no source to compare with.")
          : t("Semakan fakta: {n} kenyataan dibandingkan dengan sumbernya oleh {m}.", "Fact check: {n} statement(s) compared with the source by {m}.",
            { n: post.fact_check.checked || 0, m: post.fact_check.model || "AI" })}
          {riskFacts.length > 0 && ` ${t("Betulkan ayatnya, atau luluskan dengan risiko.", "Fix the sentence, or approve with risk.")}`}</p>}
        {workerCanFix && <Button size="sm" className="mt-2 mr-2" data-worker-fix disabled={busy} onClick={askWorkerFix}
          title={t("Semasa menulis semula kapsyen dan hook supaya perkara ini hilang, tanpa mengubah fakta", "Semasa rewrites the caption and hook so these go, without changing a fact")}>
          {t("Betulkan dengan Semasa", "Fix with Semasa")}</Button>}
        {post.revise_state === "new" || post.revise_state === "working" ? <p className="mt-2 text-[12px] text-muted">
          {t("Semasa sedang membetulkan post ini…", "Semasa is fixing this post…")}</p> : null}
        {promo > 0 && !locked && <Button size="sm" variant="soft" className="mt-2 mr-2" onClick={stripAll}>
          <Eraser size={12} /> {t("Buang {n} ayat seruan / laman web", "Remove {n} ask / website sentence(s)", { n: promo })}</Button>}
        {gone.length > 0 && !locked && <Button size="sm" variant="soft" className="mt-2"
          onClick={() => setMediaIds((ids) => ids.filter((id) => !gone.includes(id)))}>
          <Trash2 size={12} /> {t("Buang gambar yang sudah dipadam", "Remove the deleted pictures")}</Button>}
        {failedPics.length > 0 && !locked && <Button size="sm" variant="soft" className="mt-2 ml-2" data-drop-failed
          onClick={() => setMediaIds((ids) => ids.filter((id) => !failedPics.some((m) => m.id === id)))}>
          <Trash2 size={12} /> {t("Buang {n} gambar yang gagal", "Remove {n} failed picture(s)", { n: failedPics.length })}</Button>}
        {post.errors?.scan && <p className="mt-2 text-[12px] text-danger">
          {t("Penerbit menyekat pada {at}", "The publisher blocked it at {at}", { at: stampMYT(post.errors.at) })}: {post.errors.scan.join(" · ")}</p>}
      </div>

      {post.status === "posted" && (
        <p className="rounded-tile bg-surface-2/60 p-2 text-[12px] text-muted">
          {post.archived_at
            ? t("Diarkibkan {at}: hanya kapsyen yang dihantar disimpan. Post ini tidak akan ditulis semula sebagai draf baharu.",
              "Archived {at}: only the captions that were sent are kept. This post will not be written again as a new draft.",
              { at: stampMYT(post.archived_at) })
            : t("Diterbitkan {at}. Ia diarkibkan secara automatik 24 jam selepas itu, dan tidak akan ditulis semula sebagai draf baharu.",
              "Published {at}. It is archived automatically 24 hours later, and will not be written again as a new draft.",
              { at: stampMYT(post.posted_at || post.updated_at) })}
        </p>
      )}

      {/* the decisions in one row: Approve, Save and Reject… together, Delete apart on the right. On a phone the row stays on
          screen above the bottom tab bar while the caption scrolls (--tabbar-h is 0 on a wide screen; index.css), and the
          words drop their icons so the four fit one line of a 390 px screen. */}
      {!locked && <div data-post-actions className="sticky z-10 -mx-4 flex flex-wrap items-center border-t border-line bg-surface/95 px-4 py-2 backdrop-blur sm:static sm:mx-0 sm:border-0 sm:bg-transparent sm:p-0 sm:backdrop-blur-none gap-1.5 [&>button]:min-h-[44px] [&>button]:px-3 sm:gap-2 sm:[&>button]:min-h-0 sm:[&>button]:px-4 [&>button:not([data-icon-only])>svg]:hidden sm:[&>button:not([data-icon-only])>svg]:inline"
        style={{ bottom: "var(--tabbar-h, 0px)" }}>
        {post.status !== "approved" && !locked && (
          <Button disabled={busy || blocking > 0} onClick={() => approve()}
            title={blocking ? t("Selesaikan perkara bertanda ■ dahulu", "Resolve the items marked ■ first")
              : willGo?.moved ? goesTo : ""}>
            <Check size={13} /> {t("Luluskan", "Approve")}
          </Button>
        )}
        {post.status === "draft" && riskFacts.length > 0 && (risking
          ? <Button variant="danger" disabled={busy} data-approve-risk-yes onClick={() => { setRisking(false); approve(true); }}>
              {t("Ya, luluskan dengan risiko", "Yes, approve with risk")}</Button>
          : <Button variant="soft" disabled={busy} data-approve-risk onClick={() => setRisking(true)}
              title={t("Semakan fakta tidak sepadan dengan sumber. Anda boleh luluskan juga; keputusan ini direkodkan.",
                "The fact check does not match the source. You can approve anyway; it is recorded.")}>
              {t("Luluskan dengan risiko…", "Approve with risk…")}</Button>)}
        {!locked && <Button variant="ghost" disabled={busy || (clash.length > 0 && movedPosition)}
          title={clash.length && movedPosition ? t("Slot itu sudah dipegang: pilih slot lain", "That slot is already held: choose another") : ""}
          onClick={() => write(content(), t("Disimpan.", "Saved."))}><Save size={13} /> {t("Simpan", "Save")}</Button>}
        {(post.status === "draft" || post.status === "approved") && !frozen && (
          <Button variant="ghost" disabled={busy} aria-expanded={rejecting} onClick={() => setRejecting((x) => !x)}>
            <XCircle size={13} /> {t("Tolak…", "Reject…")}</Button>
        )}
        {post.status === "approved" && !inBuffer && <Button variant="soft" disabled={busy} onClick={() => write({ status: "draft", ...decided("back to draft") }, t("Kembali ke draf.", "Back to draft."))}>
          <RotateCcw size={13} /> {t("Kembali ke draf", "Back to draft")}</Button>}
        {post.status === "rejected" && <Button variant="soft" disabled={busy} onClick={restore}>
          {t("Pulihkan", "Restore")}</Button>}
        {(post.status === "draft" || post.status === "rejected") && (
          <Button variant="danger" className="ml-auto" data-icon-only disabled={busy} aria-label={t("Padam post ini", "Delete this post")} title={t("Padam post ini", "Delete this post")} onClick={async () => {
            const { error } = await supabase.from(TABLES.posts).delete().eq("id", post.id);
            if (error) onToast(errText(error), "danger"); else { onToast(t("Dipadam.", "Deleted."), "info"); onChanged(); onClose?.(); }
          }}><Trash2 size={13} /></Button>
        )}
      </div>}

      <PostWorkflow post={post} dirty={dirty} locked={frozen} mediaById={mediaById} lastLook={look} user={user}
        onToast={onToast} onChanged={onChanged} rejecting={rejecting} onRejecting={setRejecting} />

      {myLog.length > 0 && (
        <div>
          <Label>{t("Log penerbit", "Publisher log")}</Label>
          <ul className="space-y-1 text-[12px] text-muted">
            {myLog.map((l) => (
              <li key={l.id} className="flex gap-2">
                <Info size={12} className="mt-0.5 shrink-0" />
                <span>{stampMYT(l.at)} · <b>{l.channel}</b> · {({ dry_run: t("cubaan kering: akan dihantar", "dry run: would send"), sent: t("dihantar", "sent"),
                  error: t("ralat", "error"), blocked: t("disekat", "blocked") })[l.action] || l.action}
                  {l.detail?.why ? `: ${[].concat(l.detail.why).join("; ")}` : ""}
                  {l.detail?.would_send ? ` ${t("pada {at}, {c} aksara, {m} gambar", "at {at}, {c} characters, {m} pictures", {
                    at: stampMYT(l.detail.would_send.due_at), c: l.detail.chars, m: l.detail.would_send.media.length })}` : ""}</span>
              </li>
            ))}
          </ul>
        </div>
      )}
      <ImageLightbox {...lb.props} />
    </div>
  );
}
