import { useEffect, useMemo, useState } from "react";
import { AlertTriangle, Loader2, Palette, Plus, RotateCcw, Trash2, X, ZoomIn } from "lucide-react";
import { LOOKS, coverWords, ensureFonts, isStudioLook, renderClosingCard, renderCoverCard, renderSlides, setLogo, withFrontCover } from "../lib/cards/studio";
import { GROUNDS, groundOf } from "../lib/cards/library";
import { resolveLook, useDesigns } from "../lib/designs";
import { hide, offered, restore } from "../lib/lookChoice";
import { THREADS, THREADS_LOOK, isThreads, threadsProblems, threadsSample } from "../lib/threadsSlides";
import { useLang } from "../lib/i18n";
import useSlideArt from "../lib/useSlideArt";
import { coverArtUrl, coverTitleFor, dataUrlOf } from "../lib/slideArt";
import ImageLightbox, { useLightbox } from "./ImageLightbox";
import ThreadsStrip, { ThreadsPage } from "./ThreadsPreview";

/* Pick how a carousel (or a single card) is drawn (Wan, 26 Sep 2026: "copy the code design that already in ws.regulab
   studio, so we can choose the design"). Semasa's own drawing, or one of Studio's three: Grid, Info ERA, Photo.
   Studio's looks are previewed here with the SAME file the worker draws with (web/src/lib/cards/studio.js), so a
   slide the preview calls too full is the slide the worker would refuse: the parent is told, and blocks Generate.

   `threads` (Wan, 9 Nov 2026) adds one more entry, Threads-style: 2 to 5 pages of short text over a picture, drawn by the worker
   with its own code (backend/semasa/threads_slides.py). A caller that makes a carousel passes it; the post editor does not, so a
   post's own slides are never offered a design they would not be drawn in. Its preview is a light CSS one (ThreadsPreview.jsx),
   and the page count, the points, the length and the size are checked here with the worker's own numbers (lib/threadsSlides.js). */

const BASE = `${import.meta.env.BASE_URL}cards/`;
const NO_PICTURE = "This design is built on a picture";

function sizeOf(stream, size) {
  if (Array.isArray(size)) return size;
  return stream === "linkedin" ? [1080, 1350] : [1080, 1080];
}

/* Draw slides in one look, debounced, in this browser. Nothing leaves the page. */
function usePreview(slides, opts, enabled) {
  const [state, setState] = useState({ pics: [], busy: false, error: "" });
  const key = JSON.stringify([slides, opts, enabled]);
  useEffect(() => {
    if (!enabled || !slides.length) { setState({ pics: [], busy: false, error: "" }); return undefined; }
    let live = true;
    setState((s) => ({ ...s, busy: true }));
    const timer = setTimeout(async () => {
      try {
        setLogo(`${BASE}logo.png`);
        await ensureFonts(BASE);
        const pics = await renderSlides(slides, opts);
        if (live) setState({ pics, busy: false, error: "" });
      } catch (e) {
        if (live) setState({ pics: [], busy: false, error: e?.message || String(e) });
      }
    }, 350);
    return () => { live = false; clearTimeout(timer); };
  }, [key]); // eslint-disable-line react-hooks/exhaustive-deps
  return state;
}

/* The branded cover a ws.regulab carousel opens on (the worker draws it and puts it first): the same card, so slide 1 of the preview is
   what is posted. A first slide that is a hook is replaced by it; a content first slide gets it in front. */
const COVER_BLOBS = new Map();                                // a kept cover illustration's address → its blob address, fetched once
function useCover(enabled, first, size, jobs = null) {
  const [pic, setPic] = useState(null);
  const jobKey = (jobs || []).map((j) => `${j.id}:${j.status}:${j.meta?.cover_title || ""}:${Object.keys(j.meta?.art || {}).length}`).join("|");
  const key = JSON.stringify([enabled, first?.title, first?.lead, first?.points, size, jobKey]);
  useEffect(() => {
    const w = enabled ? coverWords(first) : null;
    if (!w) { setPic(null); return undefined; }
    let live = true;
    (async () => {
      try {
        setLogo(`${BASE}logo.png`);
        await ensureFonts(BASE);
        let p;
        // as the worker draws it (Wan, 23 Nov 2026): a SHORT title, no supporting line (the long hook is page one) and the hook's own
        // cut-out illustration at the foot when the worker has drawn one for these very words
        const title = coverTitleFor(first, jobs);
        const artSrc = await coverArtUrl(first, jobs);
        if (artSrc && !COVER_BLOBS.has(artSrc)) COVER_BLOBS.set(artSrc, await dataUrlOf(artSrc));
        const art = artSrc ? COVER_BLOBS.get(artSrc) : "";
        p = await renderCoverCard({ title, lead: "", size, logo: `${BASE}cover-logo.png`, ...(art ? { art } : {}) });
        if (live) setPic(p);
      } catch { if (live) setPic(null); }
    })();
    return () => { live = false; };
  }, [key]); // eslint-disable-line react-hooks/exhaustive-deps
  return pic;
}

/* The standard last page a ws.regulab carousel ends on (the worker adds it): shown at the end of the preview strip. */
function useClosing(enabled, size) {
  const [pic, setPic] = useState(null);
  const key = JSON.stringify([enabled, size]);
  useEffect(() => {
    if (!enabled) { setPic(null); return undefined; }
    let live = true;
    (async () => {
      try {
        setLogo(`${BASE}logo.png`);
        await ensureFonts(BASE);
        const p = await renderClosingCard({ size });
        if (live) setPic(p);
      } catch { if (live) setPic(null); }
    })();
    return () => { live = false; };
  }, [key]); // eslint-disable-line react-hooks/exhaustive-deps
  return pic;
}

/* A stand-in cut-out (public/cards/sample-art.png: a plain picture frame with a sun and two hills, transparent round a white sticker border)
   so a tile shows where the illustration goes when the slide has no drawing yet (Wan, 23 Nov 2026: "tiada illustration", then "illustration
   based on content, not fix conical flask"): a slide the worker HAS drawn shows its own drawing instead (useSlideArt). Never saved. */
const SAMPLE_ART = `${BASE}sample-art.png`;
const SAMPLE_PAGE = `${BASE}sample-art-page.png`;       // Diari's picture is the whole drawn page (opaque), the other looks' is a cut-out
const asPage = (list) => list.map((s) => (s && s.art_page ? { ...s, art_url: s.art_page } : s && s.art_url === SAMPLE_ART ? { ...s, art_url: SAMPLE_PAGE } : s));
const withSampleArt = (list) => list.map((s) => (s && !s.art_url && !s.art_skip ? { ...s, art_url: SAMPLE_ART } : s));

/* No words yet (a post with no slides written): the designs are shown on sample words rather than as blank tiles. */
function sampleWords(stream) {
  const en = stream === "linkedin";
  return [
    { title: en ? "Your *headline* here" : "Tajuk *anda* di sini", points: [en ? "One supporting line under the title." : "Satu baris sokongan di bawah tajuk."] },
    { title: en ? "What the rule says" : "Apa kata peraturan", points: en ? ["One fact per slide.", "Short and cited."] : ["Satu fakta satu slaid.", "Ringkas dan bersumber."] },
  ];
}

/* One saved design (My designs) as a tile: its cover on the words in hand, drawn by the same code as everything else. */
function DesignTile({ d, opts, cover, ratio, on, onPick, onRemove, disabled, defaultId }) {
  const { t } = useLang();
  const g = d.bg && d.bg.startsWith("lib:") ? GROUNDS.find((x) => `lib:${x.k}` === d.bg) : null;
  const pic = usePreview(cover, { ...opts, bg: g?.url || opts.bg, look: d.look, design: d }, true).pics[0];
  const box = useLightbox(pic ? [{ url: pic.url, title: d.name }] : []);
  return (
    <div className="relative min-w-0">
    <button type="button" role="radio" aria-checked={on} disabled={disabled} onClick={onPick}
      className={`min-w-0 overflow-hidden rounded-tile border text-left transition ${on ? "border-accent ring-2 ring-accent/30" : "border-line hover:border-ink/30"} disabled:opacity-50`}>
      <div className="relative w-full bg-surface-2" style={{ aspectRatio: ratio }}>
        {pic ? <img src={pic.url} alt={d.name} className="h-full w-full object-cover" />
          : <span className="absolute inset-0 flex items-center justify-center text-muted"><Loader2 size={16} className="animate-spin" /></span>}
      </div>
      <div className="px-2 py-1.5">
        <div className="truncate text-sm font-semibold leading-none lg:text-[12px]">{d.name}</div>
        <div className="mt-1 text-[10.5px] leading-snug text-muted">{defaultId === d.id ? t("reka bentuk lalai", "default design") : t("reka bentuk saya", "my design")}</div>
      </div>
    </button>
    {pic && <button type="button" onClick={() => box.open(0)} aria-label={t("Zum kad", "Zoom the card")} title={t("Zum kad", "Zoom the card")}
      className="absolute right-1.5 top-1.5 grid h-7 w-7 place-items-center rounded-full bg-ink/70 text-bg hover:bg-ink"><ZoomIn size={14} /></button>}
    {/* a saved design can be deleted from here (Wan, 9 Nov 2026: "why some slide design cannot delete"): only the built-in looks had a button */}
    {onRemove && <button type="button" onClick={onRemove} data-remove-design={d.id}
      aria-label={t("Padam reka bentuk {n}", "Delete the design {n}", { n: d.name })} title={t("Padam reka bentuk ini", "Delete this design")}
      className="absolute right-10 top-1.5 grid h-7 w-7 place-items-center rounded-full bg-ink/70 text-bg hover:bg-danger"><Trash2 size={14} /></button>}
    <ImageLightbox {...box.props} />
    </div>
  );
}

export default function LookPicker({ value, onChange, slides: given, sample: givenSample = false, stream = "regulab", eyebrow = "",
  citation = "", bgUrl = "", bgChosen = false, size = null, full = true, onBlocked, onFix = null, disabled = false, mascots = [],
  fit = false, onFit = null, threads = false, onDropSlide = null, artJobs = null }) {
  const { t, lang } = useLang();
  const { designs, defaultId, hiddenLooks, setHiddenLooks, saveDesigns, setDefault } = useDesigns();
  const chosen = resolveLook(value, designs);                    // "d:<id>" is one of My designs: its family, colours and layouts
  const sample = givenSample || !given.length;
  const words = useMemo(() => (given.length ? given : sampleWords(stream)), [given, stream]);
  const slides = withSampleArt(useSlideArt(words, artJobs));
  const [W, H] = sizeOf(stream, size);
  const ratio = `${W} / ${H}`;
  const opts = { stream, eyebrow, citation, bg: bgUrl || "", size: Array.isArray(size) ? size : undefined,
    mascots: mascots.map((m) => ({ k: m.k, url: m.url })), ...(fit ? { fit: true } : {}) };
  const cover = slides.slice(0, 1);
  // one cover per Studio look for the tiles, and the whole set in the chosen look
  const grid = usePreview(cover, { ...opts, look: "grid" }, true);
  const era = usePreview(cover, { ...opts, look: "era" }, true);
  const photo = usePreview(cover, { ...opts, look: "photo" }, true);
  // The Image look puts the picture ON the slide, so its tile shows one even before the post has a picture (Wan, 9 Nov 2026: "add
  // sample picture to the Gambar tile"): the post's own picture when there is one, else one of the library photographs as a sample.
  const sampleBg = bgUrl || groundOf("g_makmal02")?.url || GROUNDS[0]?.url || "";
  const image = usePreview(cover, { ...opts, look: "image", bg: sampleBg }, true);
  const hand = usePreview(cover, { ...opts, look: "hand" }, true);
  // the four poster looks (Wan, 16 Nov 2026), one cover each like the others
  const marker = usePreview(cover, { ...opts, look: "marker" }, true);
  const torn = usePreview(cover, { ...opts, look: "torn" }, true);
  const block = usePreview(cover, { ...opts, look: "block" }, true);
  const neon = usePreview(cover, { ...opts, look: "neon" }, true);
  // four more (16 Nov 2026): card board, chalkboard, line map, torn strips
  const deck = usePreview(cover, { ...opts, look: "deck" }, true);
  const chalk = usePreview(cover, { ...opts, look: "chalk" }, true);
  const metro = usePreview(cover, { ...opts, look: "metro" }, true);
  const strip = usePreview(cover, { ...opts, look: "strip" }, true);
  // Diari had no tile of its own: `tiles.journal` was undefined, so its square showed a bare dot (Wan, 23 Nov 2026: "why journal not appear")
  const journal = usePreview(asPage(cover), { ...opts, look: "journal" }, true);
  // the teal house style (Wan, 16 Dec 2026): its tile shows the front page, so it gets a picture as the Image tile does
  const teal = usePreview(cover, { ...opts, look: "teal", bg: sampleBg }, true);
  const green = usePreview(cover, { ...opts, look: "green", bg: sampleBg }, true);
  const black = usePreview(cover, { ...opts, look: "black", bg: sampleBg }, true);
  const tiles = { teal, green, black, journal, grid, era, photo, image, hand, marker, torn, block, neon, deck, chalk, metro, strip };
  // a design can be removed from the choices (hidden, never deleted: old drafts still re-render) and brought back
  const studioShown = offered(LOOKS, hiddenLooks);
  const shownLooks = threads ? [...studioShown, THREADS_LOOK] : studioShown;     // Threads-style is never hidden, and never counted as the last look left
  const hiddenList = LOOKS.filter((l) => !studioShown.includes(l));
  const canHide = !disabled && !!setHiddenLooks && studioShown.length > 1;
  const [delErr, setDelErr] = useState("");
  // delete one saved design (settings.designs); drafts already drawn do not change. The default is cleared with it, and a post that had it
  // chosen falls back to the first look still offered.
  const removeDesign = async (d) => {
    if (!window.confirm(t("Padam reka bentuk \"{n}\"? Draf yang sudah dilukis tidak berubah.", "Delete the design \"{n}\"? Drafts already drawn do not change.", { n: d.name }))) return;
    setDelErr("");
    try {
      await saveDesigns(designs.filter((x) => x.id !== d.id));
      if (defaultId === d.id && setDefault) await setDefault("");
      if (value === `d:${d.id}`) onChange(studioShown[0]?.k || "image");
    } catch (e) { setDelErr(e?.message || String(e)); }
  };
  const hideLook = (k) => { setHiddenLooks(hide(hiddenLooks, k, LOOKS.map((l) => l.k))); if (value === k) onChange(studioShown.find((l) => l.k !== k)?.k || "image"); };
  // Threads-style: its own words check, size check and light preview (the worker draws the real pages)
  const onThreads = threads && isThreads(chosen.look);
  const tRatio = Array.isArray(size) ? ratio : "1080 / 1350";                    // the idea flow draws it 4:5 whatever the stream
  const tShown = sample ? (slides.length >= THREADS.minPages ? slides.slice(0, THREADS.maxPages) : threadsSample(stream)) : slides.slice(0, THREADS.maxPages);
  const tProblems = useMemo(() => (onThreads ? threadsProblems(sample ? threadsSample(stream) : slides, Array.isArray(size) ? size : null) : []),
    [onThreads, sample, stream, JSON.stringify(slides), JSON.stringify(size)]); // eslint-disable-line react-hooks/exhaustive-deps
  const dBg = chosen.design?.bg && chosen.design.bg.startsWith("lib:") ? GROUNDS.find((x) => `lib:${x.k}` === chosen.design.bg)?.url : "";
  const all = usePreview(chosen.look === "journal" ? asPage(slides) : slides, { ...opts, look: chosen.look, bg: bgUrl || dBg || "", ...(chosen.design ? { design: chosen.design } : {}) },
    full && isStudioLook(chosen.look));
  // a ws.regulab carousel ends on the standard closing card (big logo + the follow tagline), drawn by the worker: shown last
  const branded = full && !sample && stream !== "linkedin" && slides.length >= 2 && isStudioLook(chosen.look);
  const closing = useClosing(branded, [W, H]);
  // the cover: the worker's rule (carousel.py with_front_cover + cover_words): a hook first slide is replaced by the branded cover,
  // a content first slide keeps its own card and gets the cover in front of it
  const framed = withFrontCover(slides, stream);
  const brandCover = useCover(branded, framed[0], [W, H], artJobs);
  const front = framed.length > slides.length;
  let body = all.pics;
  if (brandCover && body.length) body = front ? [{ ...brandCover, cover: true }, ...body] : [{ ...brandCover, cover: true }, ...body.slice(1)];
  const setPics = closing && body.length ? [...body, { ...closing, closing: true }] : body;
  const box = useLightbox(setPics.map((p, i) => ({ url: p.url, title: t("Slaid {n} daripada {m}", "Slide {n} of {m}", { n: i + 1, m: setPics.length }) })));

  // Studio's own warnings, minus "no picture" while a picture is chosen but not made yet (the worker waits for it)
  const problems = useMemo(() => all.pics.map((p, i) => ({ n: i + 1,
    warn: (p.warn || []).filter((w) => !(bgChosen && w.startsWith(NO_PICTURE))) })).filter((p) => p.warn.length),
  [all.pics, bgChosen]);
  const photoNeedsPicture = chosen.look === "photo" && !bgChosen && !chosen.design?.bg;
  const blocked = photoNeedsPicture ? "photo" : onThreads ? (tProblems.length ? "threads" : null)
    : isStudioLook(chosen.look) && !sample && problems.length ? "full" : null;
  useEffect(() => { onBlocked?.(blocked); }, [blocked]); // eslint-disable-line react-hooks/exhaustive-deps

  const name = (l) => (lang === "bm" ? l.bm : l.en);
  const hint = (l) => (lang === "bm" ? l.hintBm : l.hintEn);

  return (
    <div className="min-w-0">
      <p className="flex items-center gap-1.5 text-[12px] font-medium"><Palette size={13} /> {t("Reka bentuk slaid", "Slide design")}
        {sample && <span className="font-normal text-muted">· {t("pratonton dengan contoh perkataan", "preview with sample words")}</span>}</p>
      <div role="radiogroup" aria-label={t("Reka bentuk slaid", "Slide design")} className="mt-2 grid grid-cols-1 gap-3 sm:grid-cols-2 lg:grid-cols-4 lg:gap-2">
        {shownLooks.map((l) => {
          const on = value === l.k;
          const tile = tiles[l.k];
          const pic = tile?.pics?.[0];
          const needs = l.k === "photo" && !bgChosen;
          const isT = l.k === THREADS_LOOK.k;
          return (
            <div key={l.k} className="relative min-w-0">
            <button type="button" role="radio" aria-checked={on} disabled={disabled}
              onClick={() => onChange(l.k)} title={hint(l)}
              className={`min-w-0 overflow-hidden rounded-tile border text-left transition ${on ? "border-accent ring-2 ring-accent/30" : "border-line hover:border-ink/30"} disabled:opacity-50`}>
              <div className="relative w-full bg-surface-2" style={{ aspectRatio: isT ? tRatio : ratio }}>
                {isT ? (
                  <ThreadsPage page={tShown[0]} index={0} total={tShown.length} ratio={tRatio} label={eyebrow} />
                ) : l.k === "classic" ? (
                  <div className="flex h-full w-full flex-col justify-center gap-1 bg-[#FAF7F2] p-3">
                    <span className="h-1.5 w-8 rounded bg-[#B0792A]" />
                    <span className="line-clamp-3 [overflow-wrap:anywhere] font-serif text-2xl font-semibold leading-tight text-[#1C1917] lg:text-[13px]">
                      {(cover[0]?.title || "Semasa").replace(/\*/g, "")}</span>
                  </div>
                ) : pic ? (
                  <img src={pic.url} alt={name(l)} className="h-full w-full object-cover" />
                ) : (
                  <span className="absolute inset-0 flex items-center justify-center text-muted">
                    {tile?.busy ? <Loader2 size={16} className="animate-spin" /> : "·"}</span>
                )}
                {needs && <span className="absolute inset-x-1 bottom-1 rounded bg-ink/80 px-1 py-0.5 text-center text-[10px] text-bg">
                  {t("perlu gambar latar", "needs a background")}</span>}
              </div>
              <div className="px-2 py-1.5">
                <div className="text-sm font-semibold leading-none lg:text-[12px]">{name(l)}</div>
                <div className="mt-1 line-clamp-2 text-[12px] leading-snug text-muted lg:text-[10.5px]">{hint(l)}</div>
              </div>
            </button>
            {canHide && !isT && (
              <button type="button" onClick={() => hideLook(l.k)} data-remove-look={l.k}
                aria-label={t("Buang {n} daripada pilihan", "Remove {n} from the choices", { n: name(l) })}
                title={t("Buang daripada pilihan (boleh dipulihkan)", "Remove from the choices (can be restored)")}
                className="absolute right-1.5 top-1.5 grid h-7 w-7 place-items-center rounded-full bg-ink/70 text-bg hover:bg-danger"><X size={14} /></button>
            )}
            </div>
          );
        })}
        {designs.map((d) => {
          const r = resolveLook(`d:${d.id}`, designs);
          return (
            <DesignTile key={d.id} d={r.design ? { ...r.design, id: d.id, name: d.name } : { look: "grid", id: d.id, name: d.name }}
              opts={opts} cover={cover} ratio={ratio} on={value === `d:${d.id}`} defaultId={defaultId} disabled={disabled} onPick={() => onChange(`d:${d.id}`)}
              onRemove={!disabled && saveDesigns ? () => removeDesign(d) : null} />
          );
        })}
        {!disabled && (
          <button type="button" onClick={() => window.dispatchEvent(new Event("semasa:my-designs"))}
            className="grid min-w-0 place-items-center rounded-tile border border-dashed border-line p-3 text-center text-[12px] text-accent hover:border-accent"
            style={{ minHeight: "6rem" }}>
            <span><Plus size={16} className="mx-auto mb-1" />{t("Reka bentuk saya daripada gambar rujukan", "My design from a reference picture")}</span>
          </button>
        )}
      </div>

      {delErr && <p className="mt-2 text-[12px] text-danger" role="alert">{delErr}</p>}
      {hiddenList.length > 0 && !disabled && setHiddenLooks && (
        <p className="mt-2 flex flex-wrap items-center gap-2 text-[12px] text-muted" data-hidden-looks>
          {t("Dibuang daripada pilihan:", "Removed from the choices:")}
          {hiddenList.map((l) => (
            <button type="button" key={l.k} onClick={() => setHiddenLooks(restore(hiddenLooks, l.k))}
              className="inline-flex items-center gap-1 rounded-pill border border-line px-2 py-0.5 text-ink hover:border-accent"><RotateCcw size={11} /> {name(l)}</button>
          ))}
        </p>
      )}

      {onFit && isStudioLook(chosen.look) && (
        <label className="mt-2 flex cursor-pointer items-start gap-2 text-[12px]">
          <input type="checkbox" checked={!!fit} disabled={disabled} onChange={(e) => onFit(e.target.checked)} className="mt-0.5 accent-[var(--accent)]" />
          <span><span className="font-medium">{t("Padankan reka bentuk dengan setiap slaid", "Fit the design to each slide")}</span>
            <span className="block text-muted">{t("Dalam keluarga yang dipilih, setiap slaid mendapat templat yang sesuai dengan isinya: angka, mitos dan fakta, langkah, senarai semak atau panel bernombor. Dimatikan, semua slaid tengah guna satu templat. Templat yang anda pilih sendiri pada satu slaid sentiasa menang.",
              "Inside the chosen family, each slide gets the template that suits its words: a figure, myth and fact, steps, a checklist or numbered panels. Off, every middle slide uses one template. A template you pick yourself on a slide always wins.")}</span></span>
        </label>
      )}

      {photoNeedsPicture && (
        <p className="mt-2 flex items-start gap-1.5 text-[12px] text-warn"><AlertTriangle size={13} className="mt-0.5 shrink-0" />
          {t("Foto dilukis di atas gambar. Pilih latar (gambar post atau muat naik) dahulu, atau pilih Grid / Info ERA.",
            "Photo is drawn on a picture. Choose a background (the post's picture or an upload) first, or pick Grid / Info ERA.")}</p>
      )}

      {full && isStudioLook(chosen.look) && slides.length > 0 && (
        <div className="mt-3">
          <p className="flex items-center gap-1.5 text-[11px] text-muted">
            {all.busy && <Loader2 size={11} className="animate-spin" />}
            {sample ? t("Contoh sahaja: Semasa menulis slaid sebenar kemudian, dalam reka bentuk ini.",
              "A sample only: Semasa writes the real slides later, in this design.")
              : t("Pratonton setiap slaid, dilukis dengan kod yang sama seperti Semasa.", "Every slide previewed, drawn by the same code as Semasa.")}
            {bgChosen && !bgUrl && ` ${t("Gambar latar belum siap: pratonton tanpa gambar.", "The background is not ready: previewed without it.")}`}
          </p>
          <div className="mt-1.5 flex gap-2 overflow-x-auto pb-1" style={{ scrollSnapType: "x mandatory" }}>
            {setPics.map((p, i) => {
              const bad = problems.find((x) => x.n === i + 1);
              return (
                <div key={i} className="relative shrink-0" style={{ scrollSnapAlign: "start" }}>
                  <button type="button" onClick={() => box.open(i)} className="block cursor-zoom-in"
                    title={p.closing ? t("Halaman penutup standard: logo dan tagline, ditambah oleh Semasa", "The standard last page: the logo and the tagline, added by Semasa")
                      : p.cover ? t("Muka depan berjenama: logo dan tajuk, ditambah oleh Semasa", "The branded front page: the logo and the hook, added by Semasa")
                      : bad ? bad.warn.join(" ") : t("Slaid {n}: klik untuk baca perkataan pada kad", "Slide {n}: click to read the words on the card", { n: i + 1 })}>
                    <img src={p.url} alt={t("Slaid {n}", "Slide {n}", { n: i + 1 })}
                      className={`h-72 max-w-[80vw] rounded-tile border object-cover sm:h-64 lg:h-36 ${bad ? "border-danger ring-2 ring-danger/40" : "border-line"}`} style={{ aspectRatio: ratio }} />
                    <span className="absolute left-1 top-1 rounded bg-ink/80 px-1 text-[10px] text-bg">{i + 1}</span>
                  </button>
                  {/* Wan, 22 Nov 2026: a slide is deleted straight from the preview */}
                  {onDropSlide && !p.closing && !(p.cover && front) && !sample && !disabled && (
                    <button type="button" onClick={() => onDropSlide(i - (front ? 1 : 0))} data-drop-slide={i}
                      aria-label={t("Padam slaid {n}", "Delete slide {n}", { n: i + 1 })} title={t("Padam slaid ini", "Delete this slide")}
                      className="absolute right-1 top-1 rounded-full bg-ink/80 p-1 text-bg hover:bg-danger"><Trash2 size={12} /></button>
                  )}
                </div>
              );
            })}
          </div>
          {all.error && <p className="mt-1 [overflow-wrap:anywhere] text-[12px] text-danger">{t("Pratonton gagal:", "Preview failed:")} {all.error}</p>}
          {!sample && problems.length > 0 && (
            <p className="mt-1 flex items-start gap-1.5 text-[12px] text-danger"><AlertTriangle size={13} className="mt-0.5 shrink-0" />
              <span>{t("Terlalu penuh untuk reka bentuk ini: slaid {n}. Pendekkan, pecahkan kepada dua slaid, atau pilih reka bentuk lain. Tiada perkataan dipotong.",
                "Too full for this design: slide {n}. Shorten it, split it into two slides, or pick another design. No word is ever cut.",
                { n: problems.map((p) => p.n).join(", ") })}</span>
              {onFix && !disabled && (
                <button type="button" data-fix-full onClick={() => onFix(problems.map((p) => p.n))}
                  className="ml-1 shrink-0 rounded-tile border border-danger px-2 py-0.5 text-[12px] font-medium text-danger hover:bg-danger hover:text-bg">
                  {t("Betulkan: pecahkan slaid", "Fix: split the slide")}</button>
              )}</p>
          )}
        </div>
      )}
      {onThreads && (
        <div className="mt-3" data-threads-preview>
          <p className="text-[12px] text-muted" data-threads-rule>
            {t("Set Threads: {a} hingga {b} halaman, setiap satu teks pendek dengan gambar di bawahnya. Tiada perkataan dilukis di atas gambar dan tiada yang dipotong.",
              "A Threads-style set is {a} to {b} pages, each a short piece of text with a picture under it. No word is drawn over the picture and none is cut.",
              { a: THREADS.minPages, b: THREADS.maxPages })}
            {sample && ` ${t("Contoh sahaja: Semasa menulis halaman sebenar kemudian, dalam reka bentuk ini.", "A sample only: Semasa writes the real pages later, in this design.")}`}
          </p>
          <ThreadsStrip slides={tShown} ratio={tRatio} label={eyebrow} />
          {tProblems.length > 0 && (
            <ul role="alert" className="mt-1 space-y-0.5 text-[12px] text-danger">
              {tProblems.map((p, i) => (
                <li key={i} className="flex items-start gap-1.5"><AlertTriangle size={13} className="mt-0.5 shrink-0" /><span>{t(p.bm, p.en)}</span></li>
              ))}
            </ul>
          )}
        </div>
      )}
      <ImageLightbox {...box.props} />
    </div>
  );
}
