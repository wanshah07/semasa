import { useEffect, useMemo, useRef, useState } from "react";
import { motion } from "framer-motion";
import { AlertTriangle, CheckCircle2, Clock, Download, Droplets, ImagePlus, Loader2, Maximize2, Pencil, Plus, RotateCcw, Save, Search,
  Send, Trash2, Wand2, X } from "lucide-react";
import { fadeUp } from "../design/motion";
import { timeAgo } from "../lib/format";
import { sizeLabel, sizeMeta } from "../lib/sizes";
import { useLang } from "../lib/i18n";
import { refusal, removeReference, uploadReference } from "../lib/storage";
import { TABLES, errText, supabase } from "../lib/SupabaseClient";
import Button from "../components/ui/Button";
import Card from "../components/ui/Card";
import ValorithPosts, { sendToValorith } from "../components/ValorithPosts";
import SizePicker from "../components/SizePicker";
import { BlogsSection } from "@/components/ui/blogs-3";
import { SegmentedProgress, ShimmerProgress } from "@/components/ui/progress-styled";
import { Input, Label, TextArea } from "../components/ui/Field";

/* Wangian (Wan, 26 Sep 2026: "add one more segment for fragrance, design is separate or can try to redesign via canva"
   and "you will run to find new design and will replace the bottle in the design with our by render or via canva").
   The page keeps the list of our perfumes and registers each step; the worker (backend/semasa/fragrance.py) writes three
   concepts, draws the one Wan picks TWO ways (our real bottle cut out and set into a new scene, and an AI edit with the
   bottle as its reference), and keeps the version he saves. Every word on the artwork is typeset, never drawn by the
   AI, and the badges carry only the claims listed on the perfume. Canva is done in a chat session, not here. */

const BLANK = { brand: "Valorith", name: "", concentration: "Extrait de Parfum", size: "", notes: "", mood: "", claims: "",
  footnote: "" };
const LAYOUT = { hero: ["Nama besar", "Big name"], behind: ["Tajuk di belakang botol", "Headline behind the bottle"],
  notes: ["Nota wangian", "Scent notes"] };
const METHOD = { cutout: ["Botol sebenar (dipotong)", "Real bottle (cut out)"], ai_edit: ["Suntingan AI", "AI edit"] };
// how far a design has come, for the step bar on each job (concepts → choose → render → pick → saved)
const STEP_PCT = { concepts: 10, choose: 40, render: 60, pick: 80, save: 90, saved: 100 };

export default function FragranceTab({ user, gens, onToast }) {
  const { t } = useLang();
  const [list, setList] = useState([]);
  const [error, setError] = useState("");
  const [sel, setSel] = useState("");
  const [editing, setEditing] = useState(null);             // null | "new" | a perfume row
  const [vKey, setVKey] = useState(0);                      // bumped when a design is sent to Valorith: its list looks again

  async function load() {
    const { data, error: e } = await supabase.from(TABLES.fragrances).select("*").order("created_at");
    if (e) setError(/semasa_fragrances/.test(errText(e))
      ? t("Wangian belum disediakan: jalankan supabase/014_fragrance.sql sekali.", "Fragrance is not set up yet: run supabase/014_fragrance.sql once.")
      : errText(e));
    else { setError(""); setList(data || []); }
  }
  useEffect(() => { load(); }, []); // eslint-disable-line react-hooks/exhaustive-deps
  // re-pick whenever the chosen perfume is not in the list (none chosen yet, or the one just deleted): an empty sel
  // alone was not enough, since deleting the first perfume re-picked it from the old list before the reload
  useEffect(() => { if (list.length && !list.some((x) => x.id === sel)) setSel(list[0].id); }, [list, sel]);
  const p = list.find((x) => x.id === sel);
  const jobs = gens.rows.filter((r) => r.mode === "fragrance" && r.meta?.fragrance_id === sel);

  async function removePerfume(row) {
    if (!window.confirm(t("Padam {name} daripada senarai? Reka bentuk yang disimpan kekal.", "Delete {name} from the list? Saved designs stay.", { name: row.name }))) return;
    const { error: e } = await supabase.from(TABLES.fragrances).delete().eq("id", row.id);
    if (e) return onToast(errText(e), "danger");
    await Promise.all([removeReference(row.bottle_path), removeReference(row.logo_path)]).catch(() => {});
    setList((xs) => xs.filter((x) => x.id !== row.id));
    onToast(t("Dipadam.", "Deleted."), "info"); load();
  }

  return (
    <main className="mx-auto max-w-page px-4 pb-20 pt-10 sm:px-6">
      <motion.div variants={fadeUp} initial="hidden" animate="show">
        <p className="text-[13px] font-semibold text-accent">{t("Wangian · reka bentuk iklan", "Fragrance · ad designs")}</p>
        <h1 className="mt-2 text-4xl leading-tight">{t("Reka bentuk baharu, dengan botol kita.", "New designs, with our bottle in them.")}</h1>
        <p className="mt-3 max-w-2xl text-sm text-muted">
          {t("Pilih wangian, cari tiga konsep (dari nota wangian, atau dari iklan rujukan yang anda muat naik), pilih satu. "
            + "Ia dilukis dua cara: botol sebenar dipotong dan diletak dalam babak baharu, dan suntingan AI dengan botol sebagai "
            + "rujukan. Anda simpan yang terbaik. Semua perkataan ditaip, bukan dilukis AI, dan lencana hanya membawa dakwaan yang "
            + "anda senaraikan. Mahu cuba di Canva? Beritahu saya dalam chat.",
          "Choose a perfume, find three concepts (from its notes, or from a reference ad you upload), and pick one. It is drawn "
            + "two ways: the real bottle cut out and set into a new scene, and an AI edit with the bottle as its reference. You "
            + "keep the better one. Every word is typeset, never drawn by the AI, and the badges carry only the claims you list. "
            + "Want to try it in Canva? Tell me in the chat.")}
        </p>
      </motion.div>
      {error && <p className="mt-6 rounded-tile bg-danger/10 p-3 text-sm text-danger">{error}</p>}

      <div className="mt-8 grid items-start gap-5 xl:grid-cols-[300px_1fr]">
        <Card className="min-w-0 p-4">
          <div className="mb-3 flex items-center justify-between gap-2">
            <h2 className="text-lg">{t("Wangian kita", "Our perfumes")}</h2>
            <Button size="sm" variant="soft" onClick={() => setEditing("new")}><Plus size={12} /> {t("Tambah", "Add")}</Button>
          </div>
          {list.length === 0 && !error && <p className="text-sm text-muted">{t("Belum ada. Tambah wangian pertama.", "None yet. Add the first perfume.")}</p>}
          <ul className="space-y-2">
            {list.map((row) => (
              <li key={row.id}>
                <button type="button" onClick={() => setSel(row.id)}
                  className={`flex w-full min-w-0 items-center gap-3 rounded-tile border p-2 text-left transition ${sel === row.id ? "border-accent bg-surface-2" : "border-line hover:bg-surface-2"}`}>
                  {row.bottle_url ? <img src={row.bottle_url} alt="" className="h-12 w-12 shrink-0 rounded object-contain bg-bg" />
                    : <span className="grid h-12 w-12 shrink-0 place-items-center rounded bg-surface-2 text-muted"><Droplets size={18} /></span>}
                  <span className="min-w-0">
                    <b className="block truncate text-sm">{row.brand} {row.name}</b>
                    <span className="block truncate text-[11px] text-muted">{[row.concentration, row.size].filter(Boolean).join(" · ")}</span>
                    {!row.bottle_url && <span className="block text-[11px] text-warn">{t("Tiada gambar botol", "No bottle photo")}</span>}
                  </span>
                </button>
              </li>
            ))}
          </ul>
        </Card>

        <div className="min-w-0 space-y-5">
          {p && (
            <Card className="min-w-0 p-4">
              <div className="flex flex-wrap items-start justify-between gap-2">
                <div className="min-w-0">
                  <h2 className="text-xl [overflow-wrap:anywhere]">{p.brand} {p.name}</h2>
                  <p className="text-[12px] text-muted [overflow-wrap:anywhere]">{p.notes || t("Tiada nota wangian", "No scent notes")}</p>
                  <p className="mt-1 text-[12px] [overflow-wrap:anywhere]"><b>{t("Dakwaan diluluskan", "Approved claims")}:</b> {(p.claims || []).join(" · ") || t("tiada (tiada lencana dakwaan)", "none (no claim badges)")}</p>
                </div>
                {/* photos live in their uploader's own storage folder, which only that person can delete from: anyone
                    else changing or deleting the perfume would leave its files behind for good */}
                {!p.created_by || p.created_by === user?.id ? (
                  <span className="flex gap-1">
                    <Button size="sm" variant="soft" onClick={() => setEditing(p)}><Pencil size={12} /> {t("Ubah", "Edit")}</Button>
                    <Button size="sm" variant="danger" title={t("Padam", "Delete")} onClick={() => removePerfume(p)}><Trash2 size={12} /></Button>
                  </span>
                ) : <span className="text-[11px] text-muted">{t("Ditambah oleh pengguna lain: hanya dia boleh mengubahnya.", "Added by another user: only they can change it.")}</span>}
              </div>
              <FindConcepts p={p} user={user} gens={gens} onToast={onToast} />
            </Card>
          )}
          {p && <Jobs rows={jobs} user={user} gens={gens} onToast={onToast} onSent={() => setVKey((k) => k + 1)} />}
          <ValorithPosts onToast={onToast} refreshKey={vKey} />
        </div>
      </div>

      <Gallery rows={gens.rows} />

      {editing && <PerfumeForm row={editing === "new" ? null : editing} user={user} onToast={onToast}
        onClose={() => setEditing(null)} onSaved={(id) => { setEditing(null); setSel(id); load(); }} />}
    </main>
  );
}

/* Every saved design, of every perfume, newest first: the pasted "blogs-3" card grid (components/ui/blogs-3.tsx). A card
   opens the full-size picture. Portrait and square designs are shown whole (object-contain on a 4:5 frame), never
   cropped. Shown once there is something saved. */
function Gallery({ rows }) {
  const { t, lang } = useLang();
  const L = (pair) => pair[lang === "en" ? 1 : 0];
  const items = rows
    .filter((r) => r.mode === "fragrance" && r.meta?.step === "saved" && r.meta?.renders?.[0]?.url)
    .map((r) => {
      const m = r.meta, keep = m.renders[0], p = m.product || {}, c = m.rendered || {};
      const at = m.saved_at || r.updated_at || r.created_at;
      return {
        title: [p.name, c.title].filter(Boolean).join(" · ") || t("Reka bentuk", "Design"),
        description: [c.headline, c.tagline].filter(Boolean).join(". ") || c.why || p.notes || "",
        author: p.brand || "Valorith",
        createdAt: at ? new Intl.DateTimeFormat(lang === "en" ? "en-GB" : "ms-MY", { timeZone: "Asia/Kuala_Lumpur",
          day: "numeric", month: "short", year: "numeric" }).format(new Date(at)) : "",
        readTime: [L(METHOD[keep.method] || [keep.method, keep.method]), m.size?.length === 2 ? `${m.size[0]}×${m.size[1]}` : ""].filter(Boolean).join(" · "),
        image: keep.url,
        href: keep.url,
        at,
      };
    })
    .sort((a, b) => String(b.at).localeCompare(String(a.at)));
  if (!items.length) return null;
  return (
    <section className="mt-10" aria-label={t("Galeri reka bentuk tersimpan", "Gallery of saved designs")} data-gallery>
      <BlogsSection blogs={items} ratio={4 / 5} imageClassName="object-contain bg-secondary" target="_blank"
        by={t("oleh", "by")} className="max-w-none"
        title={t("Galeri reka bentuk tersimpan", "Gallery of saved designs")}
        description={t("Setiap reka bentuk yang anda simpan, untuk semua wangian. Klik untuk buka saiz penuh.",
          "Every design you saved, for every perfume. Click one to open it at full size.")} />
    </section>
  );
}

function PerfumeForm({ row, user, onToast, onClose, onSaved }) {
  const { t } = useLang();
  const [f, setF] = useState(() => (row ? { ...BLANK, ...row, claims: (row.claims || []).join("\n") } : { ...BLANK }));
  const [bottle, setBottle] = useState(null);
  const [logo, setLogo] = useState(null);
  const [busy, setBusy] = useState(false);
  const set = (k) => (e) => setF({ ...f, [k]: e.target.value });
  const downOnBackdrop = useRef(false);

  function pick(setter, pngOnly) {
    return (e) => {
      const file = e.target.files?.[0];
      e.target.value = "";
      if (!file) return;
      const why = refusal(file) || (pngOnly && file.type !== "image/png" ? t("Logo mesti PNG lutsinar.", "The logo must be a transparent PNG.") : "");
      if (why) return onToast(why, "warn");
      setter(file);
    };
  }

  async function save(e) {
    e.preventDefault();
    if (!f.name.trim()) return onToast(t("Nama wangian diperlukan.", "The perfume needs a name."), "warn");
    setBusy(true);
    const made = [];
    try {
      const out = {
        brand: f.brand.trim() || "Valorith", name: f.name.trim(), concentration: f.concentration.trim(), size: f.size.trim(),
        notes: f.notes.trim(), mood: f.mood.trim(), footnote: f.footnote.trim(),
        claims: f.claims.split("\n").map((x) => x.trim()).filter(Boolean).slice(0, 8),
      };
      if (bottle) { const up = await uploadReference(user, bottle); made.push(up.path); out.bottle_url = up.url; out.bottle_path = up.path; }
      if (logo) { const up = await uploadReference(user, logo); made.push(up.path); out.logo_url = up.url; out.logo_path = up.path; }
      const q = row ? supabase.from(TABLES.fragrances).update(out).eq("id", row.id)
        : supabase.from(TABLES.fragrances).insert({ ...out, created_by: user.id });
      const { data, error } = await q.select("id").single();
      if (error) throw new Error(errText(error));
      // a replaced photo: the old file goes once the new one is saved
      if (row && bottle && row.bottle_path) await removeReference(row.bottle_path).catch(() => {});
      if (row && logo && row.logo_path) await removeReference(row.logo_path).catch(() => {});
      onToast(t("Disimpan.", "Saved."), "ok");
      onSaved(data.id);
    } catch (err) {
      await Promise.all(made.map((x) => removeReference(x))).catch(() => {});
      onToast(err.message || String(err), "danger");
    } finally { setBusy(false); }
  }

  return (
    // closes only when the press STARTS on the backdrop: a text selection dragged out of the form and released there
    // used to close it and lose everything typed
    <div className="fixed inset-0 z-50 flex items-start justify-center overflow-y-auto bg-ink/40 p-4 pt-10"
      onMouseDown={(e) => { downOnBackdrop.current = e.target === e.currentTarget; }}
      onClick={(e) => { if (downOnBackdrop.current && e.target === e.currentTarget) onClose(); downOnBackdrop.current = false; }}>
      <form onSubmit={save} role="dialog" aria-modal="true"
        className="w-full max-w-xl space-y-3 rounded-card border border-line bg-surface p-5 shadow-lift">
        <div className="flex items-center justify-between gap-3">
          <h3 className="text-lg">{row ? t("Ubah wangian", "Edit perfume") : t("Tambah wangian", "Add a perfume")}</h3>
          <button type="button" onClick={onClose} className="text-muted hover:text-ink" aria-label={t("Tutup", "Close")}><X size={16} /></button>
        </div>
        <div className="grid gap-3 sm:grid-cols-2">
          <label className="block"><Label>{t("Jenama", "Brand")}</Label><Input value={f.brand} onChange={set("brand")} maxLength={40} /></label>
          <label className="block"><Label>{t("Nama", "Name")}</Label><Input value={f.name} onChange={set("name")} maxLength={40} placeholder="Noir Rush" required /></label>
          <label className="block"><Label>{t("Kepekatan", "Concentration")}</Label><Input value={f.concentration} onChange={set("concentration")} maxLength={40} /></label>
          <label className="block"><Label>{t("Saiz", "Size")}</Label><Input value={f.size} onChange={set("size")} maxLength={20} placeholder="30ml" /></label>
        </div>
        <label className="block"><Label hint={t("konsep dilukis dari sini", "the concepts are drawn from these")}>{t("Nota wangian", "Scent notes")}</Label>
          <TextArea rows={3} value={f.notes} onChange={set("notes")} maxLength={600}
            placeholder={t("Atas: bergamot, lada merah jambu. Tengah: mawar, oud. Dasar: ambar, vanila, musk.", "Top: bergamot, pink pepper. Heart: rose, oud. Base: amber, vanilla, musk.")} /></label>
        <label className="block"><Label>{t("Suasana", "Mood")}</Label>
          <Input value={f.mood} onChange={set("mood")} maxLength={160} placeholder={t("gelap, hangat, mewah", "dark, warm, luxurious")} /></label>
        <label className="block"><Label hint={t("satu sebaris; hanya yang ada bukti dalam PIF", "one a line; only those with evidence in the PIF")}>{t("Dakwaan diluluskan (lencana)", "Approved claims (badges)")}</Label>
          <TextArea rows={3} value={f.claims} onChange={set("claims")} maxLength={400} placeholder={t("Tahan lebih 8 jam*", "More than 8 hours lasting*")} /></label>
        <label className="block"><Label hint={t("untuk dakwaan bertanda *", "for a claim marked *")}>{t("Nota kaki", "Footnote")}</Label>
          <Input value={f.footnote} onChange={set("footnote")} maxLength={120} placeholder={t("*Berdasarkan kepekatan minyak 25%", "*Based on 25% oil concentration")} /></label>
        <div className="grid gap-3 sm:grid-cols-2">
          <label className="block cursor-pointer rounded-tile border border-dashed border-line p-3 text-[12px] hover:bg-surface-2">
            <span className="flex items-center gap-2 font-semibold"><ImagePlus size={14} /> {t("Gambar botol", "Bottle photo")}</span>
            <span className="mt-1 block text-muted">{bottle ? bottle.name : row?.bottle_url ? t("Ada. Pilih untuk tukar.", "Set. Choose to replace.") : t("PNG lutsinar, atau latar putih kosong", "A transparent PNG, or on a plain white background")}</span>
            <input type="file" accept="image/png,image/jpeg,image/webp" className="sr-only" onChange={pick(setBottle, false)} />
          </label>
          <label className="block cursor-pointer rounded-tile border border-dashed border-line p-3 text-[12px] hover:bg-surface-2">
            <span className="flex items-center gap-2 font-semibold"><ImagePlus size={14} /> {t("Logo (pilihan)", "Logo (optional)")}</span>
            <span className="mt-1 block text-muted">{logo ? logo.name : row?.logo_url ? t("Ada. Pilih untuk tukar.", "Set. Choose to replace.") : t("PNG lutsinar; tanpa logo, nama jenama ditaip", "A transparent PNG; without one the brand name is typeset")}</span>
            <input type="file" accept="image/png" className="sr-only" onChange={pick(setLogo, true)} />
          </label>
        </div>
        <div className="flex justify-end gap-2 pt-1">
          <Button type="button" variant="ghost" onClick={onClose}>{t("Batal", "Cancel")}</Button>
          <Button type="submit" disabled={busy}>{busy ? <Loader2 size={14} className="animate-spin" /> : <Save size={14} />} {t("Simpan", "Save")}</Button>
        </div>
      </form>
    </div>
  );
}

function FindConcepts({ p, user, gens, onToast }) {
  const { t } = useLang();
  const [ref, setRef] = useState(null);
  const [format, setFormat] = useState("square");
  const [busy, setBusy] = useState(false);
  const preview = useMemo(() => (ref ? URL.createObjectURL(ref) : ""), [ref]);
  useEffect(() => () => { if (preview) URL.revokeObjectURL(preview); }, [preview]);

  async function go() {
    setBusy(true);
    let up = null;
    try {
      if (ref) up = await uploadReference(user, ref);
      const { error } = await supabase.from(TABLES.media).insert({
        mode: "fragrance", type: "image", status: "pending", created_by: user.id, provider: null,
        meta: { step: "concepts", fragrance_id: p.id, ...sizeMeta(format), ...(up ? { style_ref: { url: up.url, path: up.path, name: ref.name } } : {}) },
      });
      if (error) throw new Error(/mode_check/.test(errText(error))
        ? t("Jalankan supabase/014_fragrance.sql sekali dahulu.", "Run supabase/014_fragrance.sql once first.") : errText(error));
      setRef(null);
      onToast(t("Dihantar. Tiga konsep dalam beberapa minit.", "Sent. Three concepts within a few minutes."), "ok");
      gens.reload();
    } catch (err) {
      if (up) await removeReference(up.path).catch(() => {});
      onToast(err.message || String(err), "danger");
    } finally { setBusy(false); }
  }

  return (
    <div className="mt-4 flex flex-wrap items-end gap-3 border-t border-line pt-4">
      <label className="flex min-w-0 cursor-pointer items-center gap-2 rounded-tile border border-dashed border-line p-2 text-[12px] hover:bg-surface-2">
        {preview ? <img src={preview} alt="" className="h-10 w-10 shrink-0 rounded object-cover" /> : <ImagePlus size={16} className="shrink-0" />}
        <span className="min-w-0">
          <b className="block">{t("Iklan rujukan (pilihan)", "Reference ad (optional)")}</b>
          <span className="block truncate text-muted">{ref ? ref.name : t("Susun atur dan suasana diambil; karya dan jenamanya tidak", "Its layout and mood are taken; never its artwork or brand")}</span>
        </span>
        <input type="file" accept="image/png,image/jpeg,image/webp" className="sr-only"
          onChange={(e) => { const file = e.target.files?.[0]; e.target.value = ""; if (!file) return; const why = refusal(file); if (why) onToast(why, "warn"); else setRef(file); }} />
      </label>
      {ref && <button type="button" onClick={() => setRef(null)} className="text-[11px] text-muted hover:text-ink">{t("Buang rujukan", "Remove reference")}</button>}
      <div className="w-full"><Label hint={sizeLabel(format)}>{t("Saiz", "Size")}</Label><SizePicker value={format} onChange={setFormat} /></div>
      <Button onClick={go} disabled={busy || !p.bottle_url} title={p.bottle_url ? "" : t("Tambah gambar botol dahulu", "Add a bottle photo first")}>
        {busy ? <Loader2 size={14} className="animate-spin" /> : <Search size={14} />} {t("Cari reka bentuk", "Find designs")}</Button>
      {!p.bottle_url && <p className="w-full text-[11px] text-warn">{t("Tambah gambar botol (Ubah) sebelum mencari reka bentuk.", "Add a bottle photo (Edit) before finding designs.")}</p>}
    </div>
  );
}

function Jobs({ rows, user, gens, onToast, onSent }) {
  const { t } = useLang();
  if (!rows.length) {
    return <p className="rounded-card border border-dashed border-line p-10 text-center text-sm text-muted">
      {t("Belum ada reka bentuk untuk wangian ini.", "No designs for this perfume yet.")}</p>;
  }
  return <div className="space-y-4">{rows.map((r) => <Job key={r.id} r={r} mine={user && r.created_by === user.id} user={user} gens={gens} onToast={onToast} onSent={onSent} />)}</div>;
}

function Job({ r, mine, user, gens, onToast, onSent }) {
  const { t, lang } = useLang();
  const L = (pair) => (lang === "en" ? pair[1] : pair[0]);
  const m = r.meta || {};
  const step = m.step || "concepts";
  const [busy, setBusy] = useState(false);
  const [again, setAgain] = useState(false);
  // ticks are kept per picture FILE, not per method: a redraw is a new file, so a tick given to the last picture can
  // never unlock Keep on a new one whose label may be wrong too
  const [checked, setChecked] = useState({});
  const [resize, setResize] = useState(false);
  const [newSize, setNewSize] = useState("ig_story");

  // Canva's "resize": the same concept and words drawn again at another size, as a job of its own, so the version
  // already kept (or waiting to be picked) is never touched
  async function otherSize() {
    const keep = ["fragrance_id", "product", "concepts", "review", "style_ref"];
    const base = Object.fromEntries(keep.filter((k) => m[k] !== undefined).map((k) => [k, m[k]]));
    const pick = m.rendered_pick ?? m.pick ?? 0;
    const edits = { headline: m.rendered?.headline || m.concepts?.[pick]?.headline || "", tagline: m.rendered?.tagline || "" };
    setBusy(true);
    const { error } = await supabase.from(TABLES.media).insert({
      mode: "fragrance", type: "image", status: "pending", created_by: r.created_by, provider: null,
      meta: { ...base, style_ref: undefined, step: "render", pick, edits, methods: ["cutout", "ai_edit"], ...sizeMeta(newSize) },
    });
    setBusy(false);
    if (error) return onToast(errText(error), "danger");
    setResize(false);
    onToast(t("Dihantar. Saiz baharu dilukis sebagai reka bentuk berasingan.", "Sent. The new size is drawn as a separate design."), "ok");
    gens.reload();
  }
  const working = r.status === "pending" || r.status === "processing";

  async function send(patch, msg) {
    setBusy(true);
    const { data, error } = await supabase.from(TABLES.media)
      .update({ status: "pending", attempts: 0, error: null, meta: { ...m, ...patch } }).eq("id", r.id).select("id");
    setBusy(false);
    if (error) return onToast(errText(error), "danger");
    if (!data?.length) return onToast(t("Tidak disimpan: hanya orang yang membuatnya boleh mengubahnya.", "Not saved: only the person who made it can change it."), "warn");
    onToast(msg, "ok"); setAgain(false); gens.reload();
  }
  async function discard() {
    if (!window.confirm(t("Buang reka bentuk ini dan failnya?", "Discard this design and its files?"))) return;
    if (!(m.renders || []).length) {           // nothing drawn yet: the row goes now, and the reference with it
      try { await gens.remove(r); await removeReference(m.style_ref?.path).catch(() => {}); onToast(t("Dibuang.", "Discarded."), "info"); }
      catch (e) { onToast(e.message || String(e), "danger"); }
      return;
    }
    send({ step: "discard" }, t("Dibuang dalam beberapa minit.", "Discarded within a few minutes."));
  }

  const Icon = r.status === "error" ? AlertTriangle : working ? (r.status === "processing" ? Loader2 : Clock) : CheckCircle2;
  const label = r.status === "error" ? t("Gagal", "Failed")
    : working ? ({ concepts: t("Mencari konsep", "Finding concepts"), render: t("Melukis 2 versi", "Drawing 2 versions"),
      save: t("Menyimpan", "Saving"), discard: t("Membuang", "Discarding") }[step] || t("Menunggu", "Waiting"))
    : ({ choose: t("Pilih konsep", "Pick a concept"), pick: t("Pilih versi untuk disimpan", "Pick the version to keep"),
      saved: t("Disimpan", "Saved") }[step] || t("Siap", "Done"));
  const tone = r.status === "error" ? "bg-danger/10 text-danger" : step === "saved" && !working ? "bg-ok/10 text-ok" : "bg-warn/10 text-warn";

  return (
    <Card className="min-w-0 p-4">
      <div className="flex flex-wrap items-center justify-between gap-2 text-[11px]">
        <span className={`inline-flex items-center gap-1.5 rounded-pill px-2.5 py-1 font-semibold ${tone}`}>
          <Icon size={12} className={r.status === "processing" ? "animate-spin" : ""} /> {label}</span>
        <span className="text-muted">{m.size_name ? `${m.size_name} · ${m.size?.[0]}×${m.size?.[1]}` : sizeLabel(m.format || "square", m.size)} · {timeAgo(r.created_at)}</span>
      </div>
      {r.status !== "error" && (
        <div className="mt-3 space-y-1.5" data-progress>
          <SegmentedProgress size="sm" className="w-full" value={STEP_PCT[step] ?? 0} label={t("Kemajuan reka bentuk", "Design progress")} />
          {working && <ShimmerProgress size="sm" className="w-full" label={label} />}
        </div>
      )}
      {m.style_ref?.url && (
        <div className="mt-3 flex min-w-0 gap-2 rounded-tile bg-surface-2/70 p-2 text-[12px]">
          <img src={m.style_ref.url} alt="" className="h-12 w-12 shrink-0 rounded object-cover" />
          <div className="min-w-0">
            <b>{t("Iklan rujukan", "Reference ad")}</b>
            {m.review?.unread ? <p className="text-warn [overflow-wrap:anywhere]">{t("Tidak dibaca", "Not read")}: {m.review.unread}</p>
              : m.review ? <p className="[overflow-wrap:anywhere]">{(m.review.keep || []).join(" · ") || m.review.mood}</p> : null}
          </div>
        </div>
      )}
      {r.error && <p className="mt-3 rounded-tile bg-danger/5 p-2 text-[12px] text-danger [overflow-wrap:anywhere]">{r.error}</p>}

      {(m.renders || []).length > 0 && (
        <div className={`mt-3 grid gap-3 ${m.renders.length > 1 ? "sm:grid-cols-2" : ""}`}>
          {m.renders.map((x) => (
            <figure key={x.path || x.url} className="min-w-0">
              <a href={x.url} target="_blank" rel="noopener noreferrer"><img src={x.url} alt="" loading="lazy" className="w-full rounded-tile bg-surface-2 object-contain" /></a>
              <figcaption className="mt-1.5 space-y-1 text-[12px]">
                <b className="block">{L(METHOD[x.method] || [x.method, x.method])}</b>
                {x.method === "cutout" && <p className="text-ok">{t("Botol dan label ialah gambar sebenar anda: tepat.", "The bottle and label are your real photo: exact.")}</p>}
                {x.method === "ai_edit" && (x.label ? (x.label.ok
                  ? <p className="text-ok">{t("Label dibaca: {reads}", "Label reads: {reads}", { reads: x.label.reads })}</p>
                  : <p className="text-danger [overflow-wrap:anywhere]">{t("Label SALAH: AI menulis \"{reads}\". Tiada: {missing}.", "Label WRONG: the AI wrote \"{reads}\". Missing: {missing}.", { reads: x.label.reads || t("Tiada", "None"), missing: (x.label.missing || []).join(", ") || t("Tiada", "None") })}
                    {x.label.attempts > 1 ? ` ${t("(dilukis 2 kali)", "(drawn twice)")}` : ""}</p>)
                  : <p className="text-warn">{t("Label belum disemak oleh AI: semak sendiri.", "The label was not checked: check it yourself.")}</p>)}
                {mine && step === "pick" && !working && (() => {
                  // an AI redraw whose label was not read back correctly is not kept without Wan's own check
                  const guarded = x.method === "ai_edit" && !x.label?.ok;
                  return (
                    <>
                      {guarded && (
                        <label className="flex items-start gap-1.5 text-[11px]">
                          <input type="checkbox" className="mt-0.5" checked={!!checked[x.path || x.url]} onChange={(e) => setChecked({ ...checked, [x.path || x.url]: e.target.checked })} />
                          <span>{t("Saya sudah semak: nama, kepekatan dan saiz pada botol tepat.", "I have checked it: the name, concentration and size on the bottle are right.")}</span>
                        </label>
                      )}
                      <Button size="sm" disabled={busy || (guarded && !checked[x.path || x.url])} onClick={() => send({ step: "save", chosen: x.method }, t("Disimpan; yang satu lagi dibuang.", "Saved; the other one is discarded."))}>
                        <Save size={12} /> {t("Simpan yang ini", "Keep this one")}</Button>
                    </>
                  );
                })()}
                {step === "saved" && <a href={x.url} target="_blank" rel="noopener noreferrer" download className="inline-flex items-center gap-1 text-accent hover:underline"><Download size={12} /> {t("Muat turun", "Download")}</a>}
              </figcaption>
            </figure>
          ))}
        </div>
      )}
      {Object.entries(m.render_errors || {}).map(([k, v]) => (
        <div key={k} className="mt-2 flex flex-wrap items-center gap-2 text-[11px] text-warn">
          <p className="min-w-0 [overflow-wrap:anywhere]">{L(METHOD[k] || [k, k])} {t("tidak dapat dilukis", "could not be drawn")}: {v}</p>
          {mine && step === "pick" && !working && (
            // redraw this version alone: the version already drawn stays
            <Button size="sm" variant="soft" disabled={busy}
              onClick={() => send({ step: "render", pick: m.rendered_pick ?? m.pick ?? 0, methods: [k],
                edits: { headline: m.rendered?.headline || "", tagline: m.rendered?.tagline || "" } },
              t("Dihantar. Versi ini dilukis semula; versi yang sudah ada kekal.", "Sent. This version is redrawn; the one already made stays."))}>
              <RotateCcw size={12} /> {t("Cuba lagi", "Try again")}</Button>
          )}
        </div>
      ))}
      {step === "saved" && (
        <div className="mt-2 flex flex-wrap items-center gap-2 text-[11px] text-muted">
          <Button size="sm" variant="soft" disabled={busy || !user || !(m.renders || [])[0]?.url} onClick={async () => {
            const x = (m.renders || [])[0];
            setBusy(true);
            const res = await sendToValorith({ user, fragranceId: m.fragrance_id, jobId: r.id, url: x.url,
              alt: [m.product?.brand, m.product?.name].filter(Boolean).join(" ") });
            setBusy(false);
            if (res.error) return onToast(res.error, "danger");
            if (res.exists) return onToast(t("Reka bentuk ini sudah ada dalam senarai post Valorith.", "This design is already in the Valorith posts."), "info");
            onSent?.();
            onToast(t("Dihantar. Kapsyen ditulis dalam beberapa minit; semak dan luluskan di bawah.", "Sent. The caption is written within a few minutes; read it and approve it below."), "ok");
          }}><Send size={12} /> {t("Hantar ke Valorith (Instagram)", "Send to Valorith (Instagram)")}</Button>
          <span>{t("Anda semak kapsyen, pilih masa dan luluskan; tiada apa dihantar tanpa Approve anda.", "You read the caption, choose the time and approve; nothing is sent without your Approve.")}</span>
        </div>
      )}

      {(m.concepts || []).length > 0 && (step === "choose" || (step === "pick" && again) || (r.status === "error" && step === "render")) && (
        <Concepts m={m} mine={mine} busy={busy || working} onRender={(patch) => send({ step: "render", ...patch }, t("Dihantar. Dua versi dalam beberapa minit.", "Sent. Two versions within a few minutes."))} />
      )}

      {resize && (
        <div className="mt-3 space-y-2">
          <SizePicker value={newSize} onChange={setNewSize} />
          <Button size="sm" disabled={busy} onClick={otherSize}><Wand2 size={12} /> {t("Lukis dalam {size}", "Draw it as {size}", { size: sizeLabel(newSize) })}</Button>
        </div>
      )}
      <div className="mt-3 flex flex-wrap items-center gap-2">
        {mine && ["pick", "saved"].includes(step) && !working && (m.concepts || []).length > 0 && (
          <Button size="sm" variant="soft" onClick={() => setResize(!resize)}><Maximize2 size={12} /> {t("Buat saiz lain", "Make another size")}</Button>
        )}
        {mine && step === "pick" && !working && (m.concepts || []).length > 0 && (
          <Button size="sm" variant="soft" onClick={() => setAgain(!again)}><Wand2 size={12} /> {again ? t("Tutup konsep", "Hide concepts") : t("Cuba konsep lain", "Try another concept")}</Button>
        )}
        {mine && (
          <span className="ml-auto flex gap-1">
            {r.status === "error" && <Button size="sm" variant="soft" title={t("Cuba lagi", "Try again")}
              onClick={async () => { try { await gens.requeue(r.id); onToast(t("Dimasukkan semula ke giliran.", "Put back in the queue."), "ok"); } catch (e) { onToast(e.message, "danger"); } }}><RotateCcw size={12} /></Button>}
            {r.status !== "processing" && step !== "discard" && <Button size="sm" variant="danger" title={t("Buang", "Discard")} disabled={busy} onClick={discard}><Trash2 size={12} /></Button>}
          </span>
        )}
      </div>
    </Card>
  );
}

function Concepts({ m, mine, busy, onRender }) {
  const { t, lang } = useLang();
  const L = (pair) => (lang === "en" ? pair[1] : pair[0]);
  const [pick, setPick] = useState(m.pick ?? 0);
  const [head, setHead] = useState({});
  const [methods, setMethods] = useState({ cutout: true, ai_edit: true });
  const chosen = m.concepts[pick] || m.concepts[0];
  const words = head[pick] || { headline: chosen.headline, tagline: chosen.tagline };
  const setWords = (k) => (e) => setHead({ ...head, [pick]: { ...words, [k]: e.target.value } });
  const useMethods = Object.keys(methods).filter((k) => methods[k]);

  return (
    <div className="mt-3 space-y-3">
      <div className="grid gap-3 md:grid-cols-3">
        {m.concepts.map((c, i) => (
          <button type="button" key={i} onClick={() => setPick(i)} disabled={!mine}
            className={`min-w-0 rounded-tile border p-3 text-left text-[12px] transition ${pick === i ? "border-accent bg-surface-2" : "border-line hover:bg-surface-2"}`}>
            <span className="flex items-center gap-1.5">
              <span className="h-3 w-3 shrink-0 rounded-full border border-line" style={{ background: c.ink }} />
              <span className="h-3 w-3 shrink-0 rounded-full border border-line" style={{ background: c.accent }} />
              <b className="truncate">{c.title}</b>
            </span>
            <span className="mt-1 block text-muted">{L(LAYOUT[c.layout] || [c.layout, c.layout])}</span>
            <span className="mt-1.5 block font-semibold [overflow-wrap:anywhere]">{c.headline}{c.tagline ? ` · ${c.tagline}` : ""}</span>
            {c.why && <span className="mt-1 block [overflow-wrap:anywhere]">{c.why}</span>}
            <span className="mt-1 block text-muted [overflow-wrap:anywhere]">{c.scene}</span>
            {c.badges?.length > 0 && <span className="mt-1 block [overflow-wrap:anywhere]">{t("Lencana", "Badges")}: {c.badges.join(" · ")}</span>}
            {c.callouts?.length > 0 && <span className="mt-1 block [overflow-wrap:anywhere]">{c.callouts.map((k) => k.title).join(" · ")}</span>}
          </button>
        ))}
      </div>
      {mine && (
        <div className="flex flex-wrap items-end gap-3 rounded-tile bg-surface-2/70 p-3">
          <label className="block w-full min-w-0 sm:w-auto sm:flex-1"><Label>{t("Tajuk", "Headline")}</Label>
            <Input value={words.headline} onChange={setWords("headline")} maxLength={40} /></label>
          {chosen.layout === "hero" && <label className="block w-full min-w-0 sm:w-auto sm:flex-1"><Label>{t("Slogan", "Tagline")}</Label>
            <Input value={words.tagline} onChange={setWords("tagline")} maxLength={40} /></label>}
          <span className="flex flex-wrap gap-3 text-[12px]">
            {Object.keys(METHOD).map((k) => (
              <label key={k} className="inline-flex items-center gap-1.5">
                <input type="checkbox" checked={methods[k]} onChange={(e) => setMethods({ ...methods, [k]: e.target.checked })} /> {L(METHOD[k])}
              </label>
            ))}
          </span>
          <Button size="sm" disabled={busy || !useMethods.length || !words.headline.trim()}
            onClick={() => onRender({ pick, methods: useMethods, edits: { headline: words.headline.trim().toUpperCase(), tagline: (words.tagline || "").trim().toUpperCase() } })}>
            <Wand2 size={12} /> {t("Lukis", "Draw")}</Button>
        </div>
      )}
    </div>
  );
}
