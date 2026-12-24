import { useEffect, useState } from "react";
import { ImagePlus, X } from "lucide-react";
import { TABLES, errText, supabase } from "../lib/SupabaseClient";
import { CATEGORY_TO_DOMAIN, canFilm } from "../lib/brand";
import { BOTH, ideaRows, streamOptions, streamsOf } from "../lib/ideaPair";
import { useLang } from "../lib/i18n";
import { useSettings, useTable } from "../lib/hooks";
import { pickOptions, withHookStyle } from "../lib/hookStyles";
import { pickOptions as writingOptions, withWritingStyle } from "../lib/writingStyles";
import { LANGUAGES, motionDefaults, motionFromIdea } from "../lib/motion";
import { IMAGE_TYPES, refusal, removeReference, uploadReference } from "../lib/storage";
import { startLook } from "../lib/lookChoice";
import LookPicker from "./LookPicker";
import { useDesigns } from "../lib/designs";
import { ONLY as COMIC_ONLY, comicLibrary } from "../lib/comic";
import Button from "./ui/Button";
import { Input, Label, Modal, Segmented, Select, TextArea } from "./ui/Field";

/* The idea's slides do not exist yet (the bot writes them), so the design is previewed on sample words. */
function sampleSlides(title, stream) {
  const en = stream === "linkedin";
  return [
    { title: (title || (en ? "Your headline here" : "Tajuk anda di sini")).slice(0, 90), points: [en ? "One supporting line under the title." : "Satu baris sokongan di bawah tajuk."] },
    { title: en ? "What the rule says" : "Apa kata peraturan", points: en ? ["One fact per slide.", "Short and cited."] : ["Satu fakta satu slaid.", "Ringkas dan bersumber."] },
    { title: en ? "Remember this" : "Ingat ini", points: [en ? "The takeaway, never a call to action." : "Kesimpulan, bukan seruan tindakan."] },
  ];
}

/* Flow A, step one. From a headline ("Jadikan idea") or by hand. Inserting the row is all the
   page does: the worker reads the source, writes the draft and queues the pictures. */
export default function IdeaComposer({ open, onClose, trend, user, brand, onToast, onDone, position = null, defaultStream = "regulab" }) {
  const { t } = useLang();
  const [stream, setStream] = useState("regulab");
  const [media, setMedia] = useState("image");
  const [outputMotion, setOutputMotion] = useState(false);
  const motionOn = outputMotion && stream !== "linkedin";            // LinkedIn gets no film (Wan, 11 Nov 2026)
  const [motionLanguage, setMotionLanguage] = useState("en");
  const { settings: motionSettings } = useSettings(true);
  const [format, setFormat] = useState("carousel");   // carousel | poster | card | comic (backend: ideas.format_of): a carousel unless Wan picks a single card (23 Nov 2026)
  // a comic as the post's picture (17 Nov 2026): the series and the cartoon style, from the comic library (lib/comic.js)
  const comics = comicLibrary(motionSettings?.comic);
  const [comicSeries, setComicSeries] = useState("");
  const [comicStyle, setComicStyle] = useState("");
  // the slide design: what Wan picked, else the DEFAULT of My designs (chosen in the same place as Semasa, Grid, Info ERA and Photo)
  const { designs, defaultId, hiddenLooks } = useDesigns();
  const [lookPick, setLook] = useState(null);
  const look = lookPick ?? startLook({ designs, defaultId, hidden: hiddenLooks, carousel: format === "carousel" });
  const [lookBlocked, setLookBlocked] = useState(null);
  const [domain, setDomain] = useState("");
  const [angle, setAngle] = useState("");
  const [hookStyle, setHookStyle] = useState("");     // "" = follow the default chosen in Tetapan; "builtin" or a style id
  const hookStyles = useTable(TABLES.hookStyles, { enabled: open, order: "created_at", limit: 50, realtime: false, everyMs: 120_000 });
  const [writingStyle, setWritingStyle] = useState("");   // "" = follow the default on Gaya penulisan; "none" or a style id
  const writingStyles = useTable(TABLES.writingStyles, { enabled: open, order: "created_at", limit: 50, realtime: false, everyMs: 120_000 });
  const [note, setNote] = useState("");
  const [title, setTitle] = useState("");
  const [url, setUrl] = useState("");
  const [refs, setRefs] = useState([]);           // [{url, path, name}]
  const [busy, setBusy] = useState(false);
  const [uploading, setUploading] = useState(0);   // a file still uploading would miss the idea, or outlive a Cancel

  useEffect(() => {
    if (!open) return;
    // a regulator's notice or a paper (Regulatory / Latest publication) arrives with its stream, angle and domain
    // chosen, and as a carousel: the flow Wan asked for is notice → idea → slides or a poster → post
    // an empty slot in the Schedule opens this for that slot: its stream, and the rota's first domain that day
    // a new idea starts on the stream of the page it was opened from (the LinkedIn segment opens it on LinkedIn)
    setStream(position?.stream || (trend?.watch ? trend.stream || "regulab" : defaultStream)); setMedia("image");
    setOutputMotion(false); setMotionLanguage(motionDefaults(motionSettings).language);
    setFormat("carousel"); setLook(null);
    setAngle(trend?.watch ? trend.angle || "" : ""); setNote(""); setRefs([]); setHookStyle(""); setWritingStyle("");
    setDomain(trend ? (trend.faq || trend.watch ? trend.domain : CATEGORY_TO_DOMAIN[trend.category]) || ""
      : position?.domain || "");
    setTitle(trend?.title || ""); setUrl(trend?.url || "");
  }, [open, trend, position, defaultStream]);

  async function addFiles(files) {
    for (const f of files) {
      const why = refusal(f);
      if (why) { onToast(why, "warn"); continue; }
      setUploading((n) => n + 1);
      try {
        const up = await uploadReference(user, f);
        setRefs((r) => [...r, { ...up, name: f.name }]);
      } catch (e) { onToast(e.message, "danger"); }
      finally { setUploading((n) => n - 1); }
    }
  }

  async function dropRef(i) {
    const r = refs[i];
    setRefs((all) => all.filter((_, j) => j !== i));
    await removeReference(r.path);
  }

  // closing without sending leaves no orphan files behind
  function cancel() {
    if (uploading) return onToast(t("Tunggu muat naik selesai dahulu.", "Wait for the upload to finish first."), "warn");
    const paths = refs.map((r) => r.path);
    setRefs([]);
    paths.forEach((p) => removeReference(p));
    onClose();
  }

  async function submit(e) {
    e.preventDefault();
    if (uploading) return;
    if (!title.trim() && !(motionOn && url.trim())) return onToast(t("Perlukan tajuk atau isu.", "A title or an issue is needed."), "warn");
    const drawn = !motionOn && (format === "carousel" || format === "poster" || format === "card");     // a comic has no slide design to pick
    if (drawn && lookBlocked === "photo") {
      return onToast(t("Reka bentuk Foto dilukis di atas gambar post: pilih Media Imej, atau reka bentuk lain.",
        "The Photo design is drawn on the post's picture: choose Media Image, or another design."), "warn");
    }
    setBusy(true);
    const common = {
      // an FAQ or a regulator's notice is not a headline: trend_id points at isu_semasa_trends only
      trend_id: trend && !trend.faq && !trend.watch ? trend.id ?? null : null,
      source_title: title.trim(), source_url: url.trim() || null,
      source_name: trend?.source ?? null, source_summary: trend?.summary ?? null,
      make_media: media, note: note.trim(),
      reference_urls: refs.map((r) => r.url), status: "new", created_by: user.id,
    };
    // sent only when asked: the column arrives with supabase/006_slides.sql
    if (motionOn) {
      // one film per stream: LinkedIn's is always English (langOf), ws.regulab's follows the language picked here
      // LinkedIn gets no film (Wan, 11 Nov 2026): a "both" idea makes the ws.regulab film only, a LinkedIn-only one makes nothing here
      const filmStreams = streamsOf(stream).filter(canFilm);
      if (!filmStreams.length) { setBusy(false); return onToast(t("LinkedIn tiada video: hanya karusel atau kad tunggal. Matikan Motion sahaja.", "LinkedIn gets no video: only a carousel or a single card. Turn Motion only off."), "warn"); }
      const motions = filmStreams.map((s) => motionFromIdea({ ...common, stream: s, citations: trend?.citations, brief: { source: trend || {} } },
        user.id, motionDefaults(motionSettings), motionLanguage));
      if (motions.some((m) => !m)) { setBusy(false); return onToast(t("Tambah idea atau URL sumber yang sah.", "Add an idea or valid source URL."), "warn"); }
      const { error } = await supabase.from(TABLES.motions).insert(motions);
      setBusy(false);
      if (error) return onToast(errText(error), "danger");
      onToast(t("Dalam barisan video: pilih gaya di Video → Motion, kemudian tekan Mula. Tiada draf post atau gambar dicipta.", "In the video queue: choose the styles in Video → Motion, then press Start. No post or image draft created."), "ok");
      onDone?.(); onClose(); return;
    }
    if (format === "carousel") common.make_slides = true;
    // the look and a poster ride in the idea's brief until the bot writes the draft (backend: ideas.look_of, format_of)
    const brief = {};
    // said only when Wan picked one ("classic" included: an explicit choice beats the default design). None picked: the worker takes
    // the next Semasa poster look in its turn and never repeats (Wan, 20 Nov 2026; backend rotation.next_look)
    if (drawn && lookPick !== null) brief.look = look;
    if (format === "poster" || format === "card") brief.format = format;     // a single card (Wan, 22 Nov 2026) is a one-picture card
    if (format === "comic") { brief.format = "comic"; brief.comic = { series: comicSeries || comics.defaultSeries, style: comicStyle || comics.defaultStyle }; }
    if (hookStyle) Object.assign(brief, withHookStyle({}, hookStyle));   // the style this idea's hook is built on (backend hook_bank.pick)
    if (writingStyle) Object.assign(brief, withWritingStyle({}, writingStyle));   // how the caption reads (backend writing_styles.pick)
    // the worker keeps this slot while it is still ahead and free (backend ideas.asked_position), else the next free
    // both streams: two ideas in ONE insert, so a refusal leaves neither half behind (src/lib/ideaPair.js)
    const rows = ideaRows(common, { choice: stream, domain, angle, brief, position,
      pairId: both ? (globalThis.crypto?.randomUUID?.() || `p${Date.now()}`) : "" });
    const { error } = await supabase.from(TABLES.ideas).insert(rows);
    setBusy(false);
    if (error) {
      return onToast(/make_slides/.test(errText(error))
        ? t("Slaid belum disediakan dalam pangkalan data: jalankan supabase/006_slides.sql sekali, kemudian cuba lagi.",
          "Slides are not set up in the database yet: run supabase/006_slides.sql once, then try again.")
        : errText(error), "danger");
    }
    if (both) {
      onToast(t("Dua idea dihantar: satu untuk ws.regulab (BM), satu untuk LinkedIn (English). Setiap satu ditulis, dilukis dan dijadualkan di aliran sendiri; anda lulus setiap satu.",
        "Two ideas sent: one for ws.regulab (BM), one for LinkedIn (English). Each is written, drawn and scheduled on its own stream; you approve each."), "ok");
      onDone?.(); onClose(); return;
    }
    onToast(format === "carousel"
      ? t("Idea dihantar. Semasa akan tulis draf dan slaid, jana gambar, kemudian lukis slaid.",
        "Idea sent. Semasa will write the draft and slides, generate a picture, then draw the slides.")
      : format === "poster"
        ? t("Idea dihantar. Semasa akan tulis draf dan kata-kata poster, jana gambar, kemudian lukis poster 4:5.",
          "Idea sent. Semasa will write the draft and the poster's words, generate a picture, then draw a 4:5 poster.")
        : format === "comic"
          ? t("Idea dihantar. Semasa akan tulis draf, tulis skrip komik daripada draf itu, kemudian lukis komik sebagai gambar post.",
            "Idea sent. Semasa will write the draft, write the comic's script from it, then draw the comic as the post's picture.")
        : t("Idea dihantar. Semasa akan baca sumber, tulis draf dan jana gambar.",
        "Idea sent. Semasa will read the source, write the draft and generate a picture."), "ok");
    onDone?.();
    onClose();
  }

  const domains = Object.entries(brand.regulab.domains || {});
  const angles = Object.entries(brand.linkedin.angles || {});
  const both = stream === BOTH;
  const previewStream = both ? "regulab" : stream;       // the design preview is drawn once; each stream's own idea is drawn at its own size
  const posterSample = sampleSlides(title, previewStream).slice(0, 1);
  return (
    <Modal open={open} onClose={cancel} title={trend?.faq ? t("Jadikan post daripada FAQ", "Make a post from an FAQ")
      : trend ? t("Jadikan idea", "Make an idea") : t("Idea baharu", "New idea")}>
      <form onSubmit={submit} className="space-y-3">
        {position && <p className="rounded-tile bg-accent/10 p-2 text-[12px]">{stream === position.stream
          ? t("Untuk slot {d} {s} MYT.", "For the {d} {s} MYT slot.", { d: position.date, s: position.slot })
          : t("Aliran lain dipilih: Semasa memilih slot kosong seterusnya.", "Another stream chosen: Semasa picks the next free slot.")}</p>}
        {trend ? (
          <p className="rounded-tile bg-surface-2 p-3 text-sm [overflow-wrap:anywhere]">{trend.title}<span className="block text-[11px] text-muted">{trend.source}</span>
            {trend.faq && <span className="mt-1 block text-[11px] text-muted">{t("Semasa tulis post daripada jawapan FAQ ini.", "Semasa writes the post from this FAQ answer.")}</span>}
            {trend.watch && <span className="mt-1 block text-[11px] text-muted">{trend.section === "publication"
              ? t("Semasa baca kertas ini dan memetik pengarang, jurnal, tahun dan DOI.", "Semasa reads this paper and cites its authors, journal, year and DOI.")
              : t("Semasa baca notis ini dan memetik pengawal selia serta rujukannya.", "Semasa reads this notice and cites the regulator and its reference.")}</span>}</p>
        ) : (
          <>
            <label className="block"><Label>{t("Isu / tajuk", "Issue / title")}</Label><Input value={title} onChange={(e) => setTitle(e.target.value)} required={!motionOn} /></label>
            <label className="block"><Label hint={t("pilihan", "optional")}>{t("Pautan sumber", "Source link")}</Label><Input type="url" value={url} onChange={(e) => setUrl(e.target.value)} placeholder="https://…" /></label>
          </>
        )}
        <div><Label>{t("Untuk", "For")}</Label><Segmented value={stream} onChange={setStream} options={streamOptions(t("Kedua-duanya", "Both"))} />
          {both && <span className="mt-1 block text-[11px] text-muted" data-both-note>
            {t("Dua idea, bukan satu post dihantar dua kali: ws.regulab ditulis dalam BM, LinkedIn dalam bahasa Inggeris suara Wan, masing-masing dengan media dan saiz platformnya sendiri, dan masuk slot aliran masing-masing. Setiap satu masih perlu anda lulus.",
              "Two ideas, not one post sent twice: ws.regulab is written in BM, LinkedIn in Wan's English voice, each with its own media at its own platform size, queued on its own stream's slots. Each still needs your Approve.")}</span>}</div>
        {(stream === "regulab" || both)
          && <label className="block"><Label hint={t("kosong = Semasa pilih", "empty = Semasa chooses")}>Domain</Label>
              <Select value={domain} onChange={setDomain} options={[["", t("Semasa pilih", "Semasa chooses")], ...domains]} className="w-full" /></label>}
        {(stream === "linkedin" || both)
          && <label className="block"><Label hint={t("kosong = Semasa pilih", "empty = Semasa chooses")}>{t("Sudut", "Angle")}</Label>
              <Select value={angle} onChange={setAngle} options={[["", t("Semasa pilih", "Semasa chooses")], ...angles.map(([k, v]) => [k, `${k} · ${v}`])]} className="w-full" /></label>}
        <label className="block" data-hook-pick><Label hint={t("setiap post bermula dengan salah satu bentuknya", "every post opens on one of its shapes")}>{t("Gaya hook", "Hook style")}</Label>
          <Select value={hookStyle} onChange={setHookStyle} options={pickOptions(hookStyles.rows || [], t, motionSettings?.hook_style)} className="w-full" /></label>
        {!writingStyles.error && (
          <label className="block" data-writing-pick><Label hint={t("bagaimana kapsyen dibaca; peraturan tetap mengatasinya", "how the caption reads; the rules still outrank it")}>{t("Gaya penulisan", "Writing style")}</Label>
            <Select value={writingStyle} onChange={setWritingStyle} options={writingOptions(writingStyles.rows || [], t, motionSettings?.writing_style)} className="w-full" /></label>
        )}
        <label className="flex items-center gap-2"><input type="checkbox" checked={motionOn} disabled={stream === "linkedin"} onChange={e => setOutputMotion(e.target.checked)} />{t("Motion sahaja · tiada draf post/gambar", "Motion only · no post/image draft")}</label>
        {motionOn && <Select value={motionLanguage} onChange={setMotionLanguage} options={LANGUAGES} />}
        <div><Label>Media</Label><Segmented value={media} onChange={setMedia} options={[["image", t("Imej", "Image")], ["video", "Video"], ["none", t("Tiada", "None")]]} /></div>
        <div>
          <Label>{t("Jadikan", "Make it")}</Label>
          <Segmented value={format} onChange={setFormat}
            options={[["poster", "Poster"], ["card", t("Kad tunggal", "Single card")], ["carousel", t("Carousel (slaid/PPT)", "Carousel (slides/PPT)")], ["comic", t("Komik", "Comic")]]} />
          <span className="mt-1 block text-[11px] text-muted">
            {format === "carousel"
              ? look === "threads"
                ? t("Semasa tulis 2 hingga 5 halaman, kemudian lukis teks + gambar sendiri ({size}, tanpa AI, percuma).",
                  "Semasa writes 2 to 5 pages, then draws the text + picture set itself ({size}, no AI, free).",
                  { size: stream === "linkedin" ? "1080×1350" : "1080×1080" })
                : t("Semasa tulis slaid sebanyak yang cerita perlukan, kemudian lukis sendiri ({size}, tanpa AI, percuma).",
                  "Semasa writes as many slides as the story needs, then draws them itself ({size}, no AI, free).",
                  { size: stream === "linkedin" ? "1080×1350" : "1080×1080" })
              : format === "poster"
                ? t("Semasa tulis satu poster (tajuk dan hingga lima poin, sumber di kaki), kemudian lukis 1080×1350.",
                  "Semasa writes one poster (a headline and up to five points, the source at the foot), then draws it at 1080×1350.")
                : format === "card"
                  ? t("Semasa tulis satu kad (tajuk dan dua hingga tiga poin penting sahaja, sumber di kaki), kemudian lukis sendiri.",
                    "Semasa writes one card (a headline and only two or three key points, the source at the foot), then draws it itself.")
                : format === "comic"
                  ? t("Kapsyen dan satu komik empat panel sebagai gambar post (1080×1350). Skrip ditulis daripada draf, dan perkataan dalam gelembung disemak dengan skrip. Tiada gambar lain dibuat.",
                    "A caption and one four-panel comic as the post's picture (1080×1350). The script is written from the draft, and the words in the bubbles are checked against it. No other picture is made.")
                  : t("Kapsyen dan satu gambar.", "A caption and one picture.")}
            {(format === "carousel" || format === "poster" || format === "card") && media === "image" ? t(" Gambar post jadi latar.", " The post picture becomes the background.") : ""}
          </span>
        </div>
        {!motionOn && !COMIC_ONLY && format === "comic" && (
          <div className="grid gap-2 rounded-tile bg-surface-2/40 p-2.5 sm:grid-cols-2" data-idea-comic>
            <label className="block"><Label>{t("Siri komik", "Comic series")}</Label>
              <Select value={comicSeries || comics.defaultSeries} onChange={setComicSeries} className="w-full" options={comics.series.map((x) => [x.id, x.name])} /></label>
            <label className="block"><Label>{t("Gaya kartun", "Cartoon style")}</Label>
              <Select value={comicStyle || comics.defaultStyle} onChange={setComicStyle} className="w-full" options={comics.styles.map((x) => [x.id, t(x.name.bm, x.name.en)])} /></label>
          </div>
        )}
        {!motionOn && (format === "carousel" || format === "poster" || format === "card") && (
          <div className="rounded-tile bg-surface-2/40 p-2.5">
            <LookPicker value={look} onChange={setLook} sample stream={previewStream}
              slides={format === "poster" || format === "card" ? posterSample : sampleSlides(title, previewStream)}
              size={format === "poster" ? [1080, 1350] : null}
              eyebrow={previewStream === "regulab" ? (brand.regulab.domains || {})[domain] || "" : (brand.linkedin.angles || {})[angle] || ""}
              bgChosen={media === "image"} threads={format === "carousel"} onBlocked={setLookBlocked} />
            {lookPick === null && (
              <p className="mt-1.5 text-xs text-muted" data-look-turn>{previewStream === "linkedin"
                ? t("Belum pilih: LinkedIn guna slaid Image yang bersih di atas kertas krim, tanpa gambar latar. Pilih satu untuk menukarnya.",
                  "Nothing picked: LinkedIn uses the clean Image slide on plain cream paper, with no photo behind it. Pick one to change it.")
                : t("Belum pilih: Semasa guna reka bentuk poster seterusnya dalam giliran dan tidak mengulang. Pilih satu untuk menetapkannya.",
                  "Nothing picked: Semasa uses the next poster look in its turn and never repeats one. Pick one to fix it.")}</p>
            )}
          </div>
        )}
        <label className="block"><Label hint={t("pilihan", "optional")}>{t("Apa yang anda mahu daripada isu ini", "What you want from this issue")}</Label>
          <TextArea rows={3} value={note} onChange={(e) => setNote(e.target.value)} maxLength={1500}
            placeholder={t("Cth: fokus pada kesan kepada pengeluar kosmetik PKS; sebut Garis Panduan NPRA",
              "E.g. focus on the impact on SME cosmetic manufacturers; mention the NPRA Guidelines")} /></label>
        <div>
          <Label hint={t("pilihan · gambar anda sendiri; Semasa baca dan cipta semula", "optional · your own pictures; Semasa reads and recreates them")}>
            {t("Rujukan", "References")}
          </Label>
          <div className="flex flex-wrap gap-2">
            {refs.map((r, i) => (
              <span key={r.path} className="relative">
                <img src={r.url} alt={r.name} className="h-16 w-16 rounded-tile object-cover" />
                <button type="button" onClick={() => dropRef(i)} aria-label={t("Buang", "Remove")} className="absolute -right-1 -top-1 rounded-full bg-ink p-0.5 text-bg"><X size={11} /></button>
              </span>
            ))}
            <label className="flex h-16 w-16 cursor-pointer items-center justify-center rounded-tile border-2 border-dashed border-line text-muted hover:border-accent">
              <ImagePlus size={18} />
              <input type="file" accept={IMAGE_TYPES.join(",")} multiple className="hidden" onChange={(e) => { addFiles([...(e.target.files || [])]); e.target.value = ""; }} />
            </label>
          </div>
          {!refs.length && media !== "none" && (
            <p className="mt-1 text-[11px] text-muted">
              {t("Tanpa rujukan: Semasa baca gambar pada halaman berita dan lukis gambar baharu (tidak disalin), atau lukis daripada draf.",
                "No reference: Semasa reads the picture on the news page and draws a new one (not copied), or draws from the draft.")}
            </p>
          )}
        </div>
        <div className="flex justify-end gap-2 pt-1">
          <Button type="button" variant="ghost" onClick={cancel} disabled={uploading > 0}>{t("Batal", "Cancel")}</Button>
          <Button type="submit" disabled={busy || uploading > 0}>{uploading ? t("Memuat naik…", "Uploading…") : busy ? t("Menghantar…", "Sending…") : t("Hantar untuk ditulis", "Send to be written")}</Button>
        </div>
      </form>
    </Modal>
  );
}
