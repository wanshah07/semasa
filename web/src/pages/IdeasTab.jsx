import { useCallback, useEffect, useMemo, useState } from "react";
import { motion } from "framer-motion";
import { AlertTriangle, CalendarClock, CheckCircle2, Clapperboard, Clock, ChevronRight, ExternalLink, FileText, Loader2, Pencil, Plus, RotateCcw, Search, Trash2, XCircle } from "lucide-react";
import { fadeUp } from "../design/motion";
import { TABLES, errText, supabase } from "../lib/SupabaseClient";
import { timeAgo } from "../lib/format";
import { useSettings, useTable } from "../lib/hooks";
import { LANGUAGES, defaultLanguage, motionDefaults, motionFromIdea, motionVariantMatches } from "../lib/motion";
import { canFilm } from "../lib/brand";
import { domainName } from "../lib/domainWords";
import { MORE, groupIdeas, nextAfter, whyFailed } from "../lib/ideaList";
import { useIsPhone } from "../lib/viewport";
import { useLang } from "../lib/i18n";
import IdeaComposer from "../components/IdeaComposer";
import Button from "../components/ui/Button";
import Sheet from "../components/ui/Sheet";
import { Input, Select, TextArea } from "../components/ui/Field";

// GitHub starts scheduled runs late or skips them when it is busy; the database dispatch
// (supabase/004 + the Vault token) is what wakes the bot at once. Until then, say so.
const WORKER_URL = "https://github.com/wanshah07/semasa/actions/workflows/media.yml";
const LATE_MIN = 20;

// label is [Malay, English], read through t() at render so it follows the language switch
const STATUS = {
  new: { icon: Clock, label: ["Menunggu Semasa", "Waiting for Semasa"], cls: "text-warn bg-warn/10" },
  working: { icon: Loader2, label: ["Semasa sedang menulis", "Semasa is writing"], cls: "text-accent bg-accent/10", spin: true },
  drafted: { icon: CheckCircle2, label: ["Draf siap", "Draft ready"], cls: "text-ok bg-ok/10" },
  error: { icon: AlertTriangle, label: ["Gagal", "Failed"], cls: "text-danger bg-danger/10" },
  rejected: { icon: XCircle, label: ["Ditolak", "Rejected"], cls: "text-muted bg-surface-2" },
};

function StatusChip({ r }) {
  const { t } = useLang();
  const st = STATUS[r.status] || STATUS.new;
  const Icon = st.icon;
  return (
    <span className={`inline-flex items-center gap-1.5 whitespace-nowrap rounded-pill px-2.5 py-1 text-[11px] font-semibold ${st.cls}`}>
      <Icon size={12} className={st.spin ? "animate-spin" : ""} /> {t(...st.label)}
    </span>
  );
}

/* A failed idea can be given a note before it is tried again. The worker's refusal for news that already has a post
   says "add a note saying what the new post should say, then Cuba lagi", and without this there was nowhere to add
   one, so Cuba lagi met the same refusal every time. */
function NoteRetry({ r, onSave }) {
  const { t } = useLang();
  const [open, setOpen] = useState(false);
  const [note, setNote] = useState(r.note || "");
  const [busy, setBusy] = useState(false);
  if (!open) {
    return <Button size="sm" variant="ghost" onClick={() => { setNote(r.note || ""); setOpen(true); }}>
      {r.note ? t("Ubah nota", "Edit note") : t("Tambah nota", "Add a note")}</Button>;
  }
  return (
    <div className="mt-2 w-full space-y-2">
      <TextArea rows={3} value={note} onChange={(e) => setNote(e.target.value)} maxLength={1500} autoFocus
        placeholder={t("Apa yang post baharu patut katakan (contoh: susulan, apa yang berubah)", "What the new post should say (for example: a follow-up, what changed)")} />
      <div className="flex flex-wrap gap-2">
        <Button size="sm" disabled={busy || !note.trim()} onClick={async () => {
          setBusy(true); await onSave(note.trim()); setBusy(false); setOpen(false);
        }}><RotateCcw size={12} /> {t("Simpan nota & cuba lagi", "Save note & try again")}</Button>
        <Button size="sm" variant="ghost" onClick={() => setOpen(false)}>{t("Batal", "Cancel")}</Button>
      </div>
    </div>
  );
}

/* Studio's idea editor: an idea still waiting (or failed) is changed in place before the bot writes it. The database
   allows the page to edit an idea only while it is new, rejected or failed (005), which is exactly when this shows. */
function IdeaEdit({ r, brand, onSave, onCancel }) {
  const { t } = useLang();
  const [f, setF] = useState({ source_title: r.source_title || "", note: r.note || "", domain: r.domain || "", angle: r.angle || "",
    make_media: r.make_media || "image" });
  const [busy, setBusy] = useState(false);
  const set = (k) => (v) => setF((x) => ({ ...x, [k]: v?.target ? v.target.value : v }));
  const domains = Object.entries(brand?.regulab?.domains || {});
  const angles = Object.entries(brand?.linkedin?.angles || {});
  return (
    <div className="mt-2 w-full space-y-2 rounded-tile border border-line p-2">
      <Input value={f.source_title} onChange={set("source_title")} maxLength={500} aria-label={t("Isu / tajuk", "Issue / title")} />
      <TextArea rows={2} value={f.note} onChange={set("note")} maxLength={1500}
        placeholder={t("Nota untuk Semasa (pilihan)", "A note for Semasa (optional)")} />
      <div className="flex flex-wrap gap-2">
        {r.stream === "linkedin"
          ? <Select value={f.angle} onChange={set("angle")} aria-label={t("Sudut", "Angle")}
              options={[["", t("Semasa pilih", "Semasa chooses")], ...angles.map(([k, v]) => [k, `${k} · ${v}`])]} />
          : <Select value={f.domain} onChange={set("domain")} aria-label="Domain"
              options={[["", t("Semasa pilih", "Semasa chooses")], ...domains]} />}
        <Select value={f.make_media} onChange={set("make_media")} aria-label="Media"
          options={[["image", t("Imej", "Image")], ["video", "Video"], ["none", t("Tiada media", "No media")]]} />
      </div>
      <div className="flex flex-wrap gap-2">
        <Button size="sm" disabled={busy || !f.source_title.trim()} onClick={async () => {
          setBusy(true);
          await onSave({ source_title: f.source_title.trim(), note: f.note.trim(), make_media: f.make_media,
            ...(r.stream === "linkedin" ? { angle: f.angle || null } : { domain: f.domain || null }) });
          setBusy(false);
        }}>{t("Simpan", "Save")}</Button>
        <Button size="sm" variant="ghost" onClick={onCancel}>{t("Batal", "Cancel")}</Button>
      </div>
    </div>
  );
}

const hostOf = (u) => { try { return new URL(u).hostname.replace(/^www\./, ""); } catch { return ""; } };

/* What the subject IS (Wan, 10 Nov 2026: "semua flow ada definition"): the terms the writer defined for this idea, one line each. */
function IdeaTerms({ r }) {
  const { t } = useLang();
  const terms = Array.isArray(r.brief?.terms) ? r.brief.terms.filter((x) => x && x.term && x.meaning) : [];
  if (!terms.length) return null;
  return (
    <div className="mt-2 rounded-tile bg-surface-2 p-2 text-[12px] [overflow-wrap:anywhere]" data-idea-terms>
      <p className="text-[10px] uppercase tracking-wide text-muted">{t("Apa itu", "What it is")}</p>
      {terms.slice(0, 3).map((x) => <p key={x.term}><b>{x.term}</b>: {x.meaning}</p>)}
    </div>
  );
}

/* Where an idea came from and what it is for, as pills: the source's own site (a link back, never into a post), the
   issuer when it is a regulator or journal, a replacement for a rejected draft, and the slot it was made for. */
/* the mode a post was written in (Wan, 10 Nov 2026), chosen from its content and rotated: backend/semasa/modes.py */
const MODE_NAMES = { explainer: ["Penerang", "Explainer"], news: ["Berita semasa", "Current news"], myth: ["Mitos vs fakta", "Myth vs fact"],
  howto: ["Cara buat", "How-to"], case: ["Kajian kes", "Case study"], compare: ["Banding", "Compare"], change: ["Apa berubah", "What changed"],
  define: ["Maksud istilah", "Term explained"], decide: ["Boleh ke tak?", "Can I or can't I"], mistake: ["Kesilapan biasa", "Common mistake"],
  checklist: ["Senarai semak", "Checklist"], number: ["Satu nombor", "One number"], qna: ["Soal jawab", "Q&A"] };
function SourcePills({ r }) {
  const { t } = useLang();
  const host = hostOf(r.source_url);
  const pos = r.brief?.position;
  const pill = "inline-flex max-w-full items-center gap-1 truncate rounded-pill bg-surface-2 px-2 py-0.5 text-[11px] text-muted";
  const pair = r.brief?.pair ? r.brief.pair_stream : "";    // made together with the other stream's idea (IdeaComposer "Both")
  if (!host && !r.source_name && !r.brief?.replaces && !pos && !r.brief?.auto && !pair) return null;
  return (
    <div className="mt-2 flex flex-wrap gap-1.5">
      {host && <a href={r.source_url} target="_blank" rel="noopener noreferrer" className={`${pill} hover:text-ink`} title={r.source_url}>
        <ExternalLink size={10} className="shrink-0" /> {host}</a>}
      {r.source_name && hostOf(`https://${r.source_name}`) !== host && <span className={pill}>{r.source_name}</span>}
      {pair && <span className={`${pill} text-accent`} data-idea-pair={pair}>
        {t("Berpasangan dengan idea {s}", "Paired with the {s} idea", { s: pair === "linkedin" ? "LinkedIn" : "ws.regulab" })}</span>}
      {r.brief?.auto && <span className={`${pill} text-accent`}>{t("Auto-isi slot kosong", "Auto-filled empty slot")}</span>}
      {MODE_NAMES[r.brief?.mode] && <span className={pill} title={t("Mod yang dipilih untuk kandungan ini", "The mode chosen for this content")}>{t(MODE_NAMES[r.brief.mode][0], MODE_NAMES[r.brief.mode][1])}</span>}
      {r.brief?.replaces && <span className={`${pill} text-warn`}>{t("Pengganti draf ditolak", "Replaces a rejected draft")}</span>}
      {pos?.date && <span className={pill}><CalendarClock size={10} className="shrink-0" /> {t("Untuk {d} {s}", "For {d} {s}", { d: pos.date, s: pos.slot })}</span>}
    </div>
  );
}

const isLate = (r) => r.status === "new" && Date.now() - new Date(r.updated_at || r.created_at).getTime() > LATE_MIN * 60_000;

/* Auto-fill waits while the queue is full (Wan, 9 Nov 2026) and starts again by itself when a post goes out. The worker writes
   settings.buffer_queue, or settings.zernio_queue while Zernio carries ws.regulab and Buffer is the idle backup (Wan, 10 Nov 2026:
   "this one apply for zernio too"); this only says so, so an empty Ideas list is never a mystery. */
/* the queue that is holding auto-fill back: Zernio's when it is full, else Buffer's (a stale Buffer pause is cleared by the worker) */
export const queuePause = (s) => (s?.zernio_queue?.paused ? { ...s.zernio_queue, name: "Zernio" }
  : s?.buffer_queue?.paused ? { ...s.buffer_queue, name: "Buffer" } : null);
function QueuePause({ q }) {
  const { t } = useLang();
  if (!q?.paused) return null;
  const name = q.name || "Buffer";
  const full = (q.full || []).map((p) => `${p} ${q.counts?.[p] ?? "?"}/${q.limit ?? "?"}`).join(", ");
  return (
    <p className="mt-4 flex items-start gap-2 rounded-tile border border-warn/40 bg-warn/10 p-3 text-[12px] text-ink" data-queue-pause>
      <Clock size={14} className="mt-0.5 shrink-0 text-warn" />
      <span><b>{t(`Auto-isi dijeda: queue ${name} penuh`, `Auto-fill paused: the ${name} queue is full`)}</b> ({full}).{" "}
        {t("Idea baharu tidak ditulis sendiri sehingga ada post keluar dari queue; ia bersambung secara automatik. Idea yang anda tulis sendiri tidak terjejas.",
          "No new idea is written on its own until a post leaves the queue; it resumes by itself. Ideas you write yourself are not affected.")}</span>
    </p>
  );
}

/* One banner above the list when any shown idea has waited too long (it used to repeat inside every late card). */
function LateNote({ n }) {
  const { t } = useLang();
  if (!n) return null;
  return (
    <p className="mt-4 flex items-start gap-2 rounded-tile border border-warn/40 bg-warn/10 p-3 text-[12px] text-ink" data-ideas-late={n}>
      <Clock size={14} className="mt-0.5 shrink-0 text-warn" />
      <span>
        <b>{t("{n} idea menunggu lebih {m} minit.", ["{n} idea waiting over {m} minutes.", "{n} ideas waiting over {m} minutes."], { n, m: LATE_MIN })}</b>{" "}
        {t("Semasa sepatutnya sudah mula menulis. Biasanya ia bersambung sendiri; kalau tidak,",
          "Semasa should have started writing by now. It usually picks up by itself; if it does not,")}{" "}
        <a href={WORKER_URL} target="_blank" rel="noopener noreferrer" className="font-medium text-accent underline">
          {t("mulakan di GitHub (Run workflow)", "start it on GitHub (Run workflow)")}</a>.
      </span>
    </p>
  );
}

/* `stream`: the page is for one stream (Wan, 16 Nov 2026: LinkedIn has its own segment, and Bank idea shows ws.regulab only).
   The list, the counts and the search then read that stream's ideas only, a new idea starts on it, and there is no stream to
   choose. Without it the page shows both, as before. */
export default function IdeasTab({ ideas, posts, user, brand, onToast, openPost, stream = "", at = null, onArrived }) {
  const { t, lang } = useLang();
  const [composer, setComposer] = useState(false);
  const [filter, setFilter] = useState("open");
  const [pickedStream, setStreamF] = useState("all");
  const streamF = stream || pickedStream;
  const li = stream === "linkedin";
  const rows = useMemo(() => (stream ? ideas.rows.filter((r) => (r.stream || "regulab") === stream) : ideas.rows), [ideas.rows, stream]);
  const [q, setQ] = useState("");
  const [editing, setEditing] = useState(null);
  const [picked, setPicked] = useState(null);
  const [limits, setLimits] = useState({});            // how many rows of each group are shown
  const narrow = useIsPhone("(max-width: 1023.98px)"); // below lg the idea opens over the list instead of beside it
  // opened from the search box on one idea: show the list it is in, with that idea open
  const arrived = at && rows.find((r) => r.id === at.id);
  useEffect(() => {
    if (!at || !arrived) return;
    setQ(""); setFilter(arrived.status === "rejected" ? "rejected" : "open"); setPicked(at.id);
    onArrived?.();
  }, [at, arrived]); // eslint-disable-line react-hooks/exhaustive-deps

  // a motion video made from an idea (Wan, 23 Oct 2026: "make the idea as short motion video"): the Video tab's Motion section
  // plays it; the idea only needs to know one was asked for
  // only the columns that say whether an idea already has its film: a film row also carries its whole page, script and
  // storyboard (about 40 KB each), and this page read 300 of them in full every two minutes. Read as a delta as well
  const motionsT = useTable(TABLES.motions, { enabled: true, order: "created_at", limit: 300, realtime: false, everyMs: 120_000, delta: true,
    select: "id,status,idea_id,language,voice,seconds,options,created_at,updated_at" });
  const motionOf = (id) => {
    const idea = ideas.rows.find(r => r.id === id);
    const wanted = idea && motionFromIdea(idea, user?.id || null, mDefaults, langFor(idea));
    return motionsT.rows.find(m => motionVariantMatches(m, wanted));
  };
  const [motionBusy, setMotionBusy] = useState("");
  const { settings: motionSettings } = useSettings(true);
  const mDefaults = motionDefaults(motionSettings);
  // the direction of each idea's film (Wan, 24 Oct 2026: "I can select for which direction for idea/draft"): the saved
  // default, else the stream's own (LinkedIn English, ws.regulab BM + English), changeable per idea before the click
  const [motionLang, setMotionLang] = useState({});
  const langFor = (r) => motionLang[r.id] || mDefaults.language || defaultLanguage(r.stream === "linkedin" ? "linkedin" : "regulab");
  async function makeMotion(r) {
    if (!canFilm(r.stream)) return onToast(t("LinkedIn tiada video: hanya karusel atau kad tunggal.", "LinkedIn gets no video: only a carousel or a single card."), "warn");
    const row = motionFromIdea(r, user?.id || null, mDefaults, langFor(r));
    if (!row) return onToast(t("Idea ini tiada apa untuk dijadikan video.", "This idea has nothing to make a video from."), "warn");
    setMotionBusy(r.id);
    const { error } = await supabase.from(TABLES.motions).insert(row);
    setMotionBusy("");
    if (error) return onToast(errText(error), "danger");
    onToast(t("Masuk giliran video: pilih gaya di Video → Motion, kemudian tekan Mula.", "In the video queue: choose the styles in Video → Motion, then press Start."), "ok");
    motionsT.reload();
  }
  // every shown idea at once, with the saved way (Wan, 24 Oct 2026: "apply to all idea if I need")
  const motionable = () => listed.filter((r) => canFilm(r.stream) && r.status !== "rejected" && r.status !== "working" && !motionOf(r.id)
    && motionFromIdea(r, user?.id || null, mDefaults, langFor(r)));
  async function makeMotionAll() {
    const rows = motionable().map((r) => motionFromIdea(r, user?.id || null, mDefaults, langFor(r)));
    if (!rows.length) return onToast(t("Tiada idea yang belum ada video motion dalam senarai ini.", "No shown idea is without a motion video."), "warn");
    if (!window.confirm(t("Masukkan {n} idea ke giliran video (hanya idea yang tersenarai di skrin)? Anda pilih gaya dahulu.", "Put {n} ideas in the video queue (only the ideas listed on the screen)? You choose the styles first.", { n: rows.length }))) return;
    setMotionBusy("all");
    const { error } = await supabase.from(TABLES.motions).insert(rows);
    setMotionBusy("");
    if (error) return onToast(errText(error), "danger");
    onToast(t("{n} idea masuk giliran video: pilih gaya di Video → Motion.", "{n} ideas in the video queue: choose the styles in Video → Motion.", { n: rows.length }), "ok");
    motionsT.reload();
  }
  async function update(id, patch, msg) {
    const { error } = await supabase.from(TABLES.ideas).update(patch).eq("id", id);
    if (error) onToast(errText(error), "danger"); else { onToast(msg, "ok"); ideas.reload(); }
    return !error;
  }
  // an idea whose post is approved or out is how the bot knows that news was already written (supabase/019 keeps it)
  const published = new Set((posts?.rows || []).filter((p) => ["approved", "scheduled", "posted"].includes(p.status) && p.idea_id).map((p) => p.idea_id));
  async function remove(id) {
    if (!window.confirm(t("Padam idea ini?", "Delete this idea?"))) return;
    const next = nextAfter(listed, id);
    const { error } = await supabase.from(TABLES.ideas).delete().eq("id", id);
    if (error) return onToast(errText(error), "danger");
    setPicked(narrow ? null : next); onToast(t("Idea dipadam.", "Idea deleted."), "info"); ideas.reload();
  }

  const inFilter = (r) => ({ open: r.status !== "rejected", waiting: r.status === "new" || r.status === "working",
    error: r.status === "error", drafted: r.status === "drafted", rejected: r.status === "rejected" })[filter];
  const needle = q.trim().toLowerCase();
  const shown = rows.filter((r) => inFilter(r) && (streamF === "all" || (r.stream || "regulab") === streamF)
    && (!needle || [r.source_title, r.note, r.source_name, r.source_url, r.domain, r.angle].some((x) => String(x || "").toLowerCase().includes(needle))));
  const groups = groupIdeas(shown, limits);
  const listed = groups.flatMap((g) => g.rows);
  // the idea that is open: the one picked, else (beside the list) the first one. One that leaves the list closes
  const sel = shown.find((r) => r.id === picked) || (narrow ? null : listed[0] || null);
  const count = (k) => rows.filter((r) => ({ open: r.status !== "rejected", waiting: r.status === "new" || r.status === "working",
    error: r.status === "error", drafted: r.status === "drafted", rejected: r.status === "rejected" })[k]).length;
  // an idea with no make_media used to print "· undefined": every part is dropped when it is empty
  const forText = (r) => [r.stream === "linkedin" ? "LinkedIn" : domainName(r.domain, lang) || "ws.regulab", r.angle,
    { image: t("imej", "image"), video: "video", none: t("tiada media", "no media") }[r.make_media] || r.make_media,
    r.brief?.format === "poster" ? "poster" : r.brief?.format === "comic" ? t("komik", "comic") : r.make_slides || r.brief?.format === "carousel" ? "carousel" : ""].filter(Boolean).join(" · ");
  async function reject(r) {
    const next = nextAfter(listed, r.id);
    if (await update(r.id, { status: "rejected" }, t("Ditolak.", "Rejected.")) && filter !== "rejected") setPicked(narrow ? null : next);
  }
  /* One idea, whole, with everything that can be done to it (Wan, 24 Dec 2026: "shorten Bank idea"). The list shows only what tells one
     idea from another; the buttons that used to repeat on every card are here once. */
  const detail = (r) => {
    const src = r.brief?.source;
    return (
      <div key={r.id} data-idea-open={r.id}>
        <div className="flex flex-wrap items-center justify-between gap-2">
          <StatusChip r={r} />
          <span className="text-xs text-muted">{forText(r)} · {timeAgo(r.created_at)}</span>
        </div>
        <h2 className="mt-3 font-sans text-lg font-semibold leading-snug [overflow-wrap:anywhere]">{r.source_title}</h2>
        {r.error && <p className="mt-3 rounded-tile bg-danger/5 p-3 text-[13px] text-danger [overflow-wrap:anywhere]">{whyFailed(r.error, t)}</p>}
        {r.note && <p className="mt-3 whitespace-pre-line text-sm text-ink [overflow-wrap:anywhere]">{r.note}</p>}
        <IdeaTerms r={r} />
        {src && (
          <p className="mt-3 text-xs text-muted [overflow-wrap:anywhere]">
            {src.ok && src.what === "abstract" ? t("Semasa membaca abstrak kertas ini di PubMed, bukan kertas penuh.", "Semasa read this paper's abstract on PubMed, not the full paper.")
              : src.ok ? t("Semasa membaca sumber penuh.", "Semasa read the full source.")
              : t("Ditulis daripada tajuk sahaja: {why}.", "Written from the headline only: {why}.",
                { why: src.why || t("artikel tidak dapat dibaca", "the article could not be read") })}
          </p>
        )}
        <SourcePills r={r} />
        <div className="mt-4 flex flex-wrap gap-2">
          {r.status === "drafted" && r.brief?.post_id && (
            <Button size="sm" variant="primary" onClick={() => openPost(r.brief.post_id)}><FileText size={12} /> {t("Buka draf", "Open draft")}</Button>
          )}
          {(r.status === "error" || r.status === "rejected") && (
            <Button size="sm" variant="primary" onClick={() => update(r.id, { status: "new", error: null }, t("Dihantar semula untuk ditulis.", "Sent back to be written."))}>
              <RotateCcw size={12} /> {t("Cuba lagi", "Try again")}</Button>
          )}
          {r.status === "error" && (
            <NoteRetry r={r} onSave={(note) => update(r.id, { note, status: "new", error: null }, t("Nota disimpan, dihantar semula untuk ditulis.", "Note saved, sent back to be written."))} />
          )}
          {(r.status === "new" || r.status === "error") && editing !== r.id && (
            <Button size="sm" variant="ghost" onClick={() => setEditing(r.id)}><Pencil size={12} /> {t("Ubah", "Edit")}</Button>
          )}
          {editing === r.id && (
            <IdeaEdit r={r} brand={brand} onCancel={() => setEditing(null)}
              onSave={async (patch) => { await update(r.id, patch, t("Idea dikemas kini.", "Idea updated.")); setEditing(null); }} />
          )}
          {(r.status === "new" || r.status === "error") && (
            <Button size="sm" variant="ghost" onClick={() => reject(r)}>{t("Tolak", "Reject")}</Button>
          )}
        </div>
        {canFilm(r.stream) && r.status !== "rejected" && r.status !== "working" && (
          <div className="mt-4 flex flex-wrap items-center gap-2 border-t border-line pt-4">
          {motionOf(r.id)
            ? <span className="inline-flex items-center gap-1 rounded-pill bg-surface-2 px-3 py-1.5 text-xs text-muted" data-idea-motion={motionOf(r.id).status}><Clapperboard size={12} /> {t("Motion", "Motion")}: {({ pending: t("menunggu", "waiting"), working: t("dibuat", "being made"), done: t("siap", "done"), error: t("ralat", "error") })[motionOf(r.id).status] || motionOf(r.id).status}</span>
            : <span className="inline-flex items-center gap-1" data-idea-motion-make>
                <Button size="sm" variant="ghost" disabled={motionBusy === r.id} onClick={() => makeMotion(r)} title={t("Jadikan video motion pendek", "Make a short motion video")}><Clapperboard size={12} /> {t("Video motion", "Motion video")}</Button>
              </span>}
            <select value={langFor(r)} onChange={(e) => setMotionLang((m) => ({ ...m, [r.id]: e.target.value }))} aria-label={t("Bahasa video", "Video language")}
              className="min-h-[44px] rounded-pill border border-line bg-surface px-3 py-1.5 text-xs text-ink lg:min-h-0">{LANGUAGES.map(([k, l]) => <option key={k} value={k}>{l}</option>)}</select>
          </div>
        )}
        <div className="mt-4 border-t border-line pt-4">
          {/* always shown and named (Wan, 26 Oct 2026: "for idea and post, add button delete in table or in card"); it was an icon that
              disappeared for an idea being written or one whose post is approved or out, which the database keeps (supabase/019) */}
          <Button size="sm" variant="danger" disabled={r.status === "working" || published.has(r.id)} data-idea-delete onClick={() => remove(r.id)}
            title={r.status === "working" ? t("Sedang ditulis: tunggu hingga siap", "Being written: wait until it is done")
              : published.has(r.id) ? t("Post daripada idea ini sudah diluluskan atau disiarkan, jadi idea dikekalkan", "A post from this idea is approved or sent, so the idea is kept")
              : t("Padam idea ini", "Delete this idea")}>
            <Trash2 size={12} /> {t("Padam", "Delete")}
          </Button>
          {published.has(r.id) && <p className="mt-2 text-xs text-muted">{t("Idea ini dikekalkan kerana postnya sudah diluluskan atau disiarkan.", "This idea is kept because its post is approved or sent.")}</p>}
        </div>
      </div>
    );
  };
  const closeSheet = useCallback(() => setPicked(null), []);
  const GROUP = { error: t("Gagal ditulis", "Could not be written"), waiting: t("Menunggu Semasa", "Waiting for Semasa"), drafted: t("Sudah ditulis", "Already written"), rejected: t("Ditolak", "Rejected") };
  return (
    <main className="mx-auto max-w-page px-4 pb-20 pt-6 sm:px-6">
      <motion.div variants={fadeUp} initial="hidden" animate="show" className="flex flex-wrap items-end justify-between gap-x-4 gap-y-3">
        <div className="min-w-0">
          <h1 className="text-2xl leading-tight sm:text-3xl" data-idea-stream={stream || "all"}>{li ? t("Idea LinkedIn", "LinkedIn ideas") : t("Bank idea", "Ideas bank")}</h1>
          <p className="mt-1 max-w-2xl text-sm text-muted">
            {li ? t("Semasa menulis setiap idea menjadi draf English atas nama anda. Draf menunggu kelulusan anda di Post LinkedIn.", "Semasa writes each idea into an English draft in your own name. The draft waits for your approval in LinkedIn posts.")
              : t("Semasa menulis setiap idea menjadi draf. Draf menunggu kelulusan anda di Bank post.", "Semasa writes each idea into a draft. The draft waits for your approval in the Post bank.")}</p>
        </div>
        <Button onClick={() => setComposer(true)} className="min-h-[44px] lg:min-h-0"><Plus size={14} /> {t("Idea baharu", "New idea")}</Button>
      </motion.div>
      <div className="mt-5 flex flex-wrap items-center justify-between gap-2">
        {/* one row that scrolls sideways on a phone, as in Post */}
        <div className="-mx-4 flex w-[calc(100%+2rem)] gap-2 overflow-x-auto px-4 text-xs [scrollbar-width:none] sm:mx-0 sm:w-auto sm:flex-wrap sm:overflow-visible sm:px-0 [&::-webkit-scrollbar]:hidden">
          {[["open", t("Aktif", "Active")], ["waiting", t("Menunggu", "Waiting")], ["error", t("Gagal", "Failed")],
            ["drafted", t("Draf siap", "Drafted")], ["rejected", t("Ditolak", "Rejected")]].map(([v, l]) => (
            <button type="button" key={v} onClick={() => { setFilter(v); setPicked(null); setLimits({}); }} aria-pressed={filter === v}
              className={`min-h-[44px] shrink-0 whitespace-nowrap rounded-pill px-3 py-1.5 lg:min-h-0 ${filter === v ? "bg-ink text-bg" : "bg-surface-2 text-muted"}`}>{l}{count(v) ? ` · ${count(v)}` : ""}</button>
          ))}
        </div>
        <div className="flex w-full items-center gap-2 sm:w-auto">
          <label className="relative min-w-0 flex-1">
            <Search size={14} aria-hidden="true" className="pointer-events-none absolute left-3 top-1/2 -translate-y-1/2 text-muted" />
            <input value={q} onChange={(e) => { setQ(e.target.value); setLimits({}); }} placeholder={t("Cari idea", "Search ideas")} aria-label={t("Cari idea", "Search ideas")}
              className="min-h-[44px] w-full rounded-pill border border-line bg-surface py-1.5 pl-9 pr-3 text-base outline-none focus:border-accent sm:w-56 sm:text-sm lg:min-h-0" />
          </label>
          {!stream && (
            <select value={streamF} onChange={(e) => setStreamF(e.target.value)} aria-label={t("Aliran", "Stream")}
              className="min-h-[44px] rounded-pill border border-line bg-surface px-3 py-1.5 text-xs lg:min-h-0">
              <option value="all">{t("Semua", "All")}</option><option value="regulab">ws.regulab</option><option value="linkedin">LinkedIn</option>
            </select>
          )}
        </div>
      </div>
      {ideas.error && <p className="mt-4 rounded-tile bg-danger/10 p-3 text-sm text-danger">{ideas.error}</p>}
      <QueuePause q={queuePause(motionSettings)} />
      <LateNote n={shown.filter(isLate).length} />
      {ideas.loading && !rows.length && <div className="mt-4 h-64 animate-pulse rounded-card bg-surface-2" role="status" aria-label={t("Memuatkan", "Loading")} />}
      {!shown.length && !ideas.loading && (
        <p className="mt-4 rounded-card border border-dashed border-line p-10 text-center text-sm text-muted">{needle ? t("Tiada idea sepadan dengan “{q}”.", "No idea matches “{q}”.", { q: q.trim() }) : t("Tiada idea di sini.", "No ideas here.")}</p>
      )}
      {shown.length > 0 && (
        <div className="mt-4 grid grid-cols-[minmax(0,1fr)] items-start gap-4 lg:grid-cols-[minmax(0,1fr)_minmax(340px,440px)]" data-idea-list>
          <div className="min-w-0 space-y-4">
            {groups.map((g) => (
              <section key={g.key} aria-label={GROUP[g.key]} className="overflow-hidden rounded-card border border-line bg-surface shadow-card" data-idea-group={g.key}>
                <h2 className="flex items-baseline justify-between gap-3 px-4 pb-2 pt-3 font-sans text-[13px] font-semibold">{GROUP[g.key]}
                  <span className="font-normal tabular-nums text-muted">{g.total}</span></h2>
                <ul className="divide-y divide-line/60 border-t border-line/60">
                  {g.rows.map((r) => {
                    const on = sel?.id === r.id;
                    return (
                      <li key={r.id}>
                        <button type="button" onClick={() => setPicked(r.id)} aria-current={on ? "true" : undefined} data-idea-row={r.id}
                          className={`flex min-h-[56px] w-full items-center gap-3 px-4 py-2 text-left transition ${on ? "bg-accent/10" : "hover:bg-surface-2/60"}`}>
                          <span className="min-w-0 flex-1">
                            <span className={`line-clamp-2 text-sm leading-snug text-ink [overflow-wrap:anywhere] sm:line-clamp-1 ${on ? "font-semibold" : "font-medium"}`}>{r.source_title}</span>
                            <span className="mt-0.5 block truncate text-xs text-muted">{r.status === "working" ? `${t("sedang ditulis", "being written")} · ` : ""}{forText(r)} · {timeAgo(r.created_at)}</span>
                            {r.error && <span className="mt-0.5 block truncate text-xs text-danger">{whyFailed(r.error, t)}</span>}
                          </span>
                          <ChevronRight size={16} aria-hidden="true" className="shrink-0 text-muted" />
                        </button>
                      </li>
                    );
                  })}
                </ul>
                {g.total > g.rows.length && (
                  <button type="button" onClick={() => setLimits((l) => ({ ...l, [g.key]: g.rows.length + MORE }))} data-idea-more={g.key}
                    className="min-h-[44px] w-full border-t border-line/60 px-4 text-[13px] font-medium text-accent hover:bg-surface-2/60">
                    {t("Tunjuk {a} lagi daripada {b}", "Show {a} more of {b}", { a: Math.min(MORE, g.total - g.rows.length), b: g.total - g.rows.length })}</button>
                )}
              </section>
            ))}
            {/* LinkedIn gets no film, only a carousel or a single card, so its page has no film button */}
            {!li && (
              <Button variant="ghost" size="sm" onClick={makeMotionAll} disabled={motionBusy === "all"} data-ideas-motion-all
                title={t("Video motion untuk setiap idea yang dipapar dan belum ada video, ikut cara lalai yang disimpan di Video → Motion", "A motion video for every shown idea without one, the default way saved in Video → Motion")}>
                {motionBusy === "all" ? <Loader2 size={12} className="animate-spin" /> : <Clapperboard size={12} />} {t("Video motion untuk idea yang dipapar", "Motion video for the ideas shown")}</Button>
            )}
          </div>
          {!narrow && sel && (
            <aside aria-label={t("Idea yang dibuka", "The open idea")} className="sticky top-24 max-h-[calc(100dvh-7rem)] overflow-y-auto rounded-card border border-line bg-surface p-5 shadow-card">{detail(sel)}</aside>
          )}
        </div>
      )}
      {narrow && <Sheet open={Boolean(sel)} onClose={closeSheet} title="Idea">{sel && detail(sel)}</Sheet>}
      <IdeaComposer open={composer} onClose={() => setComposer(false)} trend={null} user={user} brand={brand} defaultStream={stream || "regulab"}
        onToast={onToast} onDone={ideas.reload} />
    </main>
  );
}
