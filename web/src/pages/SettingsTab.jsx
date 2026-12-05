import { useEffect, useState } from "react";
import { Clapperboard, Eye, FlaskConical, ImagePlus, KeyRound, Lock, Plus, Save, ScrollText, Trash2 } from "lucide-react";
import { dayNames } from "../lib/brand";
import { faqCategories } from "../lib/faqExport";
import { TABLES, errText, supabase } from "../lib/SupabaseClient";
import { BUILT_IN_INDO } from "../lib/compliance";
import { stampMYT } from "../lib/format";
import { useLang } from "../lib/i18n";
import { LEVELS, levelOf, summarise, verdict } from "../lib/antislop";
import { opensAt, publishingOn } from "../lib/publishing";
import { LAST_RUN_MYT, PUBLISH_RUNS_MYT, lateLinkedInSlots } from "../lib/slots";
import Button from "../components/ui/Button";
import Card from "../components/ui/Card";
import TelegramCard from "../components/TelegramCard";
import { Input, Label, Select } from "../components/ui/Field";

const SLOT = /^([01]\d|2[0-3]):[0-5]\d$/;
const parseSlots = (s) => [...new Set(s.split(/[,\s]+/).map((x) => x.trim()).filter(Boolean))].sort();

/* Studio's Settings, the parts Semasa uses now: posting positions and the weekly rota.
   The publishing switch is shown, never editable: the database refuses it from the browser. */
export default function SettingsTab({ settings, brand, save, onToast }) {
  const { t } = useLang();
  const days = dayNames();
  const [regSlots, setRegSlots] = useState("");
  const [liSlots, setLiSlots] = useState("");
  const [liDays, setLiDays] = useState([]);
  const [rota, setRota] = useState({});
  const [busy, setBusy] = useState(false);

  useEffect(() => {
    setRegSlots((brand.regulab.slots || []).join(", "));
    setLiSlots((brand.linkedin.slots || []).join(", "));
    setLiDays(brand.linkedin.days || []);
    setRota(Object.fromEntries([0, 1, 2, 3, 4, 5, 6].map((d) => [d, [...((brand.regulab.schedule || {})[d] || [])]])));
  }, [JSON.stringify(brand)]); // eslint-disable-line react-hooks/exhaustive-deps -- only when the slots and rota themselves change

  const domains = Object.entries(brand.regulab.domains || {});
  const publishing = settings.publishing || {};
  const live = publishingOn(publishing);
  const opens = opensAt(publishing);

  function toggle(day, dom) {
    setRota((r) => ({ ...r, [day]: r[day].includes(dom) ? r[day].filter((x) => x !== dom) : [...r[day], dom] }));
  }

  async function submit() {
    const rs = parseSlots(regSlots), ls = parseSlots(liSlots);
    const bad = [...rs, ...ls].filter((x) => !SLOT.test(x));
    if (bad.length) return onToast(t("Masa tidak sah: {bad} (guna HH:MM)", "Invalid time: {bad} (use HH:MM)", { bad: bad.join(", ") }), "warn");
    if (!rs.length || !ls.length) return onToast(t("Setiap aliran perlukan sekurang-kurangnya satu slot.", "Each stream needs at least one slot."), "warn");
    const current = settings.brand || {};
    const next = {
      ...current,
      regulab: { ...(current.regulab || {}), slots: rs,
        schedule: Object.fromEntries(Object.entries(rota).map(([d, list]) => [String(d), list])) },
      linkedin: { ...(current.linkedin || {}), slots: ls, days: [...liDays].sort() },
    };
    setBusy(true);
    try { await save("brand", next); onToast(t("Tetapan disimpan.", "Settings saved."), "ok"); } catch (e) { onToast(e.message, "danger"); }
    setBusy(false);
  }

  return (
    <main className="mx-auto max-w-page space-y-5 px-4 pb-20 pt-10 sm:px-6">
      <div>
        <p className="text-[13px] font-semibold text-accent">{t("Tetapan", "Settings")}</p>
        <h1 className="mt-2 text-3xl leading-tight sm:text-4xl">{t("Slot dan giliran mingguan.", "Slots and the weekly rota.")}</h1>
      </div>

      <Card className="flex items-start gap-3 p-5">
        <Lock size={18} className={live ? "text-ok" : "text-warn"} />
        <div>
          <h3 className="text-lg">{t("Penerbitan", "Publishing")}: {live ? t("HIDUP", "ON") : t("MATI", "OFF")}</h3>
          {!live && opens && !publishing.paused && (
            <p className="mt-1 text-sm text-ink">{t("Dibuka sendiri pada ", "Opens by itself on ")}
              {new Date(opens).toLocaleString("en-GB", { timeZone: "Asia/Kuala_Lumpur", dateStyle: "medium", timeStyle: "short" })} MYT</p>
          )}
          <p className="mt-1 text-sm text-muted">{publishing.why || ""}</p>
          <p className="mt-1 text-[12px] text-muted">{t("Suis ini tidak boleh diubah dari laman ini. Ia diubah di Supabase SQL editor sahaja.", "This switch cannot be changed from this page. It is changed in the Supabase SQL editor only.")}</p>
        </div>
      </Card>


      <Card className="grid gap-4 p-5 sm:grid-cols-2">
        <label className="block"><Label hint={t("HH:MM, dipisah koma", "HH:MM, comma-separated")}>{t("Slot ws.regulab (MYT)", "ws.regulab slots (MYT)")}</Label>
          <Input value={regSlots} onChange={(e) => setRegSlots(e.target.value)} /></label>
        <label className="block"><Label hint={t("HH:MM, dipisah koma", "HH:MM, comma-separated")}>{t("Slot LinkedIn (MYT)", "LinkedIn slots (MYT)")}</Label>
          <Input value={liSlots} onChange={(e) => setLiSlots(e.target.value)} />
          {/* LinkedIn has no queue: the publisher posts at its first run at or after the slot (publisher.py li_send_day) */}
          {lateLinkedInSlots(parseSlots(liSlots).filter((x) => SLOT.test(x))).length > 0 && (
            <span className="mt-1 block text-[12px] text-warn">{t(
              "{s}: selepas larian terakhir penerbit hari itu ({last} MYT), jadi ia dihantar pada larian pertama esoknya ({first}). Penerbit berjalan pada {runs}.",
              "{s}: after the publisher's last run of the day ({last} MYT), so it goes out at the first run of the next day ({first}). The publisher runs at {runs}.",
              { s: lateLinkedInSlots(parseSlots(liSlots).filter((x) => SLOT.test(x))).join(", "), last: LAST_RUN_MYT, first: PUBLISH_RUNS_MYT[0],
                runs: PUBLISH_RUNS_MYT.join(" · ") })}</span>
          )}</label>
        <div className="sm:col-span-2">
          <Label>{t("Hari LinkedIn", "LinkedIn days")}</Label>
          <div className="flex flex-wrap gap-3 text-sm">
            {days.map((n, d) => (
              <label key={d} className="flex items-center gap-1.5">
                <input type="checkbox" checked={liDays.includes(d)}
                  onChange={() => setLiDays((x) => (x.includes(d) ? x.filter((y) => y !== d) : [...x, d]))} /> {n}
              </label>
            ))}
          </div>
        </div>
      </Card>

      <Card className="relative p-5">
        <Label hint={t("hari tanpa domain = tiada post ws.regulab", "a day with no domain = no ws.regulab post")}>{t("Giliran ws.regulab", "ws.regulab rota")}</Label>
        <p className="mt-1 text-[11px] text-muted sm:hidden">{t("Leret ke kanan untuk semua domain →", "Swipe right for every domain →")}</p>
        <div className="relative mt-2">
          <div className="overflow-x-auto" data-rota-scroll>
            <table className="w-full min-w-[640px] text-left text-xs">
              <thead>
                {/* the domain's name on screen, its key as the tooltip (a key such as halal_my read as a code, not a column) */}
                <tr><th className="sticky left-0 z-[1] bg-surface py-1 pr-2 align-bottom font-medium text-muted">{t("Hari", "Day")}</th>
                  {domains.map(([k, l]) => <th key={k} className="max-w-[7.5rem] px-1 py-1 align-bottom font-medium leading-tight text-muted" title={k}>{l || k}</th>)}</tr>
              </thead>
              <tbody>
                {[1, 2, 3, 4, 5, 6, 0].map((d) => (
                  <tr key={d} className="border-t border-line/70">
                    <td className="sticky left-0 z-[1] bg-surface py-1.5 pr-2">{days[d]}</td>
                    {domains.map(([k, l]) => (
                      <td key={k} className="px-1 py-1.5">
                        <input type="checkbox" aria-label={`${days[d]} ${l || k}`} title={k} checked={(rota[d] || []).includes(k)} onChange={() => toggle(d, k)} />
                      </td>
                    ))}
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
          {/* the right edge fades on a phone, so a cut-off column reads as "more this way" */}
          <span aria-hidden="true" className="pointer-events-none absolute inset-y-0 right-0 w-8 bg-gradient-to-l from-surface to-transparent sm:hidden" />
        </div>
      </Card>

      <Button onClick={submit} disabled={busy}><Save size={14} /> {t("Simpan tetapan", "Save settings")}</Button>

      <Card className="p-5 text-sm" data-moved-hooks>
        <p className="text-muted">{t("Dipindahkan ke halaman masing-masing: gaya hook dan pembelajaran hook ke Kandungan → ", "Moved to their own pages: hook styles and hook learning to Content → ")}
          <a href="#hooks" className="font-medium text-accent underline">{t("Bank hook", "Hooks bank")}</a>
          {t("; gaya rumah (suara, larangan, hashtag) dan gaya penulisan ke Kandungan → ", "; the house style (voice, never-list, hashtags) and writing styles to Content → ")}
          <a href="#gaya" className="font-medium text-accent underline">{t("Gaya penulisan", "Writing styles")}</a>
          {t("; tetapan AI dan percubaan Mireld ke Teknologi → ", "; AI settings and the Mireld trial to Technology → ")}
          <a href="#api" className="font-medium text-accent underline">API</a>.</p>
      </Card>

      <TelegramCard onToast={onToast} />

      <AutofillSettings settings={settings} save={save} onToast={onToast} />

      <IndoTabung settings={settings} save={save} onToast={onToast} />

      <FaqCategories settings={settings} save={save} onToast={onToast} />
      <HalalExecutiveFaq settings={settings} save={save} onToast={onToast} />
      <AntislopLevels settings={settings} save={save} onToast={onToast} />
    </main>
  );
}

const lines = (v) => (Array.isArray(v) ? v : []).join("\n");
const listOf = (s) => [...new Set(String(s || "").split("\n").map((x) => x.trim()).filter(Boolean))];
const tagsOf = (s) => [...new Set(String(s || "").split(/[\s,]+/).map((x) => x.trim()).filter(Boolean)
  .map((x) => (x.startsWith("#") ? x : `#${x}`)))];

/* Studio's writer settings (supabase/021 seeded them from Studio itself): the voice each stream writes in, what it must
   never write, its hashtags and the fatwa gazette line. Every writer in the worker reads them (ideas.writer_block);
   they add to the rules and can never lift one, so nothing typed here can switch a check off. */
export function WriterSettings({ settings, save, onToast }) {
  const { t } = useLang();
  const [f, setF] = useState(null);
  const [busy, setBusy] = useState(false);
  const w = settings.writer;
  useEffect(() => {
    const r = w?.regulab || {}, l = w?.linkedin || {};
    setF({ rVoice: r.voice || "", rNever: lines(r.never), rCore: (r.hashtags_core || []).join(" "), rRot: (r.hashtags_rotate || []).join(" "),
      rFatwa: r.fatwa_warning || "", lVoice: l.voice || "", lNever: lines(l.never), lTags: (l.hashtags || []).join(" ") });
  }, [JSON.stringify(w)]); // eslint-disable-line react-hooks/exhaustive-deps -- a change elsewhere must not wipe an edit here
  if (!f) return null;
  const set = (k) => (e) => setF((x) => ({ ...x, [k]: e.target.value }));

  async function submit() {
    const next = {
      ...(w || {}),
      regulab: { ...((w || {}).regulab || {}), voice: f.rVoice.trim(), never: listOf(f.rNever), hashtags_core: tagsOf(f.rCore),
        hashtags_rotate: tagsOf(f.rRot), fatwa_warning: f.rFatwa.trim() },
      linkedin: { ...((w || {}).linkedin || {}), voice: f.lVoice.trim(), never: listOf(f.lNever), hashtags: tagsOf(f.lTags) },
    };
    setBusy(true);
    try { await save("writer", next); onToast(t("Gaya rumah disimpan. Draf seterusnya ikut ini.", "House style saved. The next drafts follow it."), "ok"); } catch (e) {
      onToast(/0 rows/.test(e.message) ? t("Jalankan supabase/021_studio_workflow.sql dahulu.", "Run supabase/021_studio_workflow.sql first.") : e.message, "danger");
    }
    setBusy(false);
  }

  const area = (k, rows = 3, ph = "") => <textarea value={f[k]} onChange={set(k)} rows={rows} placeholder={ph}
    className="w-full resize-y rounded-tile border border-line bg-bg p-2 text-[13px] outline-none focus:border-accent" />;
  const pillars = Object.entries(w?.regulab?.pillars || {});
  return (
    <Card className="p-5">
      <h2 className="flex items-center gap-2 text-lg"><ScrollText size={16} /> {t("Gaya rumah (setiap penulis)", "House style (every writer)")}</h2>
      <p className="mt-1 text-[12px] text-muted">{t("Dibaca oleh setiap penulis Semasa. Ia menambah pada peraturan, tidak pernah menarik balik mana-mana semakan.",
        "Read by every writer in Semasa. It adds to the rules and never switches a check off.")}</p>
      <div className="mt-4 grid gap-4 lg:grid-cols-2">
        <div className="space-y-2">
          <p className="text-sm font-medium">ws.regulab</p>
          <label className="block"><Label>{t("Suara", "Voice")}</Label>{area("rVoice", 4)}</label>
          <label className="block"><Label hint={t("satu baris satu", "one per line")}>{t("Jangan sekali-kali", "Never")}</Label>{area("rNever", 6)}</label>
          <label className="block"><Label hint={t("sentiasa", "always")}>{t("Hashtag teras", "Core hashtags")}</Label><Input value={f.rCore} onChange={set("rCore")} /></label>
          <label className="block"><Label hint={t("satu atau dua ikut cerita", "one or two as the story fits")}>{t("Hashtag bergilir", "Rotating hashtags")}</Label><Input value={f.rRot} onChange={set("rRot")} /></label>
          <label className="block"><Label hint={t("ayat tepat dalam setiap post fatwa", "the exact line in every fatwa post")}>{t("Amaran fatwa", "Fatwa line")}</Label>{area("rFatwa", 2)}</label>
          {pillars.length > 0 && <p className="text-[11.5px] text-muted">{t("Tiang (dari Studio): ", "Pillars (from Studio): ")}
            {pillars.map(([d, ps]) => `${d}: ${(ps || []).join(", ")}`).join(" · ")}</p>}
        </div>
        <div className="space-y-2">
          <p className="text-sm font-medium">LinkedIn</p>
          <label className="block"><Label>{t("Suara", "Voice")}</Label>{area("lVoice", 4)}</label>
          <label className="block"><Label hint={t("satu baris satu", "one per line")}>{t("Jangan sekali-kali", "Never")}</Label>{area("lNever", 6)}</label>
          <label className="block"><Label hint={t("pilihan", "optional")}>Hashtag</Label><Input value={f.lTags} onChange={set("lTags")} /></label>
        </div>
      </div>
      <Button className="mt-4" onClick={submit} disabled={busy}><Save size={14} /> {t("Simpan gaya rumah", "Save house style")}</Button>
    </Card>
  );
}

/* Studio's nightly drafter as a switch (supabase/022, backend/semasa/autofill.py). Off, nothing is written without
   Wan's click, as before; on, each worker run writes ideas for the empty slots of the next few days from the Regulatory
   and Latest publication feed, rota-true. They become drafts that still wait for his approval. Facts first (22 Nov 2026): a
   regulator's or the government's announcement leads, then official publications; the newspaper headlines (isu semasa) are
   OFF unless the `news` box is ticked, and then they come after every official item. */
function AutofillSettings({ settings, save, onToast }) {
  const { t } = useLang();
  const a = settings.autofill;
  const [f, setF] = useState(null);
  const [busy, setBusy] = useState(false);
  useEffect(() => {
    setF({ enabled: a?.enabled === true, days: String(a?.days_ahead || 3), per: String(a?.per_run || 2),
      floor: String(a?.min_drafts ?? 2), reach: a?.floor_days,
      focus: Array.isArray(a?.focus) ? a.focus : ["drgd", "fsqd", "faq"], every: String(a?.focus_every || 3), unofficial: a?.unofficial !== false,
      streams: Array.isArray(a?.streams) ? a.streams : ["regulab", "linkedin"], news: a?.news === true,
      regulabOnly: Array.isArray(a?.regulab_only) ? a.regulab_only : [], papers: String(a?.linkedin_papers_per_week ?? 1),
      history: a?.history !== false, evergreen: a?.evergreen !== false, blocked: (Array.isArray(a?.blocked_topics) ? a.blocked_topics : ["minyak masak", "cooking oil", "ecoss"]).join(", ") });
  }, [JSON.stringify(a)]); // eslint-disable-line react-hooks/exhaustive-deps -- a change elsewhere must not wipe an edit here
  if (!f) return null;
  const toggleFocus = (k) => setF((x) => ({ ...x, focus: x.focus.includes(k) ? x.focus.filter((y) => y !== k) : [...x.focus, k] }));
  const toggleStream = (k) => setF((x) => ({ ...x, streams: x.streams.includes(k) ? x.streams.filter((y) => y !== k) : [...x.streams, k] }));

  async function submit() {
    setBusy(true);
    try {
      await save("autofill", { enabled: f.enabled, days_ahead: Number(f.days), per_run: Number(f.per), min_drafts: Number(f.floor), focus: f.focus, focus_every: Number(f.every), unofficial: f.unofficial,
        ...(f.reach ? { floor_days: Number(f.reach) } : {}), streams: f.streams, news: f.news, regulab_only: f.regulabOnly, linkedin_papers_per_week: Number(f.papers),
        ...(a?.fill_until ? { fill_until: a.fill_until } : {}),      // set outside this form ("fill until 1 Jan"): a save here keeps it
        history: f.history, evergreen: f.evergreen, blocked_topics: f.blocked.split(",").map((x) => x.trim().toLowerCase()).filter(Boolean) });
      onToast(f.enabled ? t("Auto-isi dihidupkan. Larian Semasa seterusnya menulis idea untuk slot kosong; semuanya draf.",
        "Autofill is on. The next Semasa run writes ideas for empty slots; all of them stay drafts.")
        : t("Auto-isi dimatikan.", "Autofill is off."), "ok");
    } catch (e) {
      onToast(/0 rows/.test(e.message) ? t("Jalankan supabase/022_studio_extras.sql dahulu.", "Run supabase/022_studio_extras.sql first.") : e.message, "danger");
    }
    setBusy(false);
  }
  const days = [1, 2, 3, 4, 5, 6, 7].map((n) => [String(n), t("{n} hari", ["{n} day", "{n} days"], { n })]);
  const per = [1, 2, 3, 4, 5].map((n) => [String(n), String(n)]);
  const floor = [0, 1, 2, 3, 4, 5, 6, 8, 10].map((n) => [String(n), n === 0 ? t("Mati", "Off") : String(n)]);
  return (
    <Card className="p-5">
      <h2 className="flex items-center gap-2 text-lg"><FlaskConical size={16} /> {t("Auto-isi slot kosong", "Fill empty slots")}</h2>
      <p className="mt-1 text-[12px] text-muted">{t("Seperti penulis malam Studio. Mati: tiada idea ditulis tanpa klik anda. Hidup: setiap larian Semasa menulis idea untuk slot kosong beberapa hari ke depan, ikut rota, dengan FAKTA DAHULU: pengumuman pengawal selia atau kerajaan (penarikan balik, larangan, amaran, pekeliling) di tempat pertama, kemudian penerbitan rasmi dan laman web rasmi. Berita akhbar (isu semasa) dimatikan kecuali anda hidupkannya di bawah. Setiap larian juga memastikan sekurang-kurangnya beberapa draf (lalai 2) sentiasa menunggu kelulusan anda, sehingga 14 hari ke depan, dengan garis panduan atau pekeliling baharu dahulu. Semuanya kekal draf sehingga anda luluskan.",
        "Like Studio's nightly drafter. Off: no idea is written without your click. On: each Semasa run writes ideas for the empty slots of the next few days, following the rota, FACTS FIRST: an announcement by a regulator or the government (a recall, a ban, a warning, a circular) comes first, then official publications and official websites. Newspaper headlines (isu semasa) stay off unless you switch them on below. Each run also keeps at least a few drafts (default 2) waiting for your approval, looking up to 14 days ahead and drawing a new guideline or circular first. Every one stays a draft until you approve it.")}</p>
      <label className="mt-3 flex items-center gap-2 text-sm">
        <input type="checkbox" checked={f.enabled} onChange={(e) => setF((x) => ({ ...x, enabled: e.target.checked }))} />
        {t("Hidupkan auto-isi", "Switch autofill on")}</label>
      <label className="mt-2 flex items-center gap-2 text-sm">
        <input type="checkbox" checked={f.news} onChange={(e) => setF((x) => ({ ...x, news: e.target.checked }))} />
        {t("Benarkan berita akhbar (isu semasa) mengisi slot, selepas sumber rasmi", "Let newspaper headlines (isu semasa) fill slots, after the official sources")}</label>
      <p className="mt-1 text-[12px] text-muted">{t("Dimatikan secara lalai: isu semasa datang daripada Hermes (Nous) melalui import. Anda masih boleh Jadikan idea daripada mana-mana berita dengan tangan.",
        "Off by default and best left off (Wan, 1 Dec 2026: \"buang isu semasa\"): isu semasa comes from Hermes (Nous) through the import route. You can still make an idea of any news item by hand.")}</p>
      <div className="mt-3 flex flex-wrap items-end gap-3">
        <label><Label>{t("Berapa hari ke depan", "How many days ahead")}</Label><Select value={f.days} onChange={(v) => setF((x) => ({ ...x, days: v }))} options={days} /></label>
        <label><Label>{t("Idea paling banyak setiap larian", "Most ideas per run")}</Label><Select value={f.per} onChange={(v) => setF((x) => ({ ...x, per: v }))} options={per} /></label>
        <label><Label>{t("Draf sentiasa menunggu (sekurang-kurangnya)", "Drafts always waiting (at least)")}</Label><Select value={f.floor} onChange={(v) => setF((x) => ({ ...x, floor: v }))} options={floor} /></label>
        <span className="flex gap-3 text-sm">
          {[["regulab", "ws.regulab"], ["linkedin", "LinkedIn"]].map(([k, l]) => (
            <label key={k} className="flex items-center gap-1.5"><input type="checkbox" checked={f.streams.includes(k)} onChange={() => toggleStream(k)} />{l}</label>
          ))}
        </span>
      </div>
      <label className="mt-3 flex items-center gap-2 text-sm">{t("LinkedIn: paling banyak kertas kajian baharu seminggu", "LinkedIn: at most new research papers a week")}
        <Select value={f.papers} onChange={(v) => setF((x) => ({ ...x, papers: v }))} options={[0, 1, 2, 3].map((n) => [String(n), n === 0 ? t("Tiada", "None") : String(n)])} /></label>
      <p className="mt-1 text-[12px] text-muted">{t("Selebihnya minggu itu ditulis daripada garis panduan, pekeliling dan laman rasmi. Idea yang anda tulis sendiri tidak dihadkan.", "The rest of the week is written from guidelines, circulars and official pages. Ideas you write yourself are never limited.")}</p>
      <fieldset className="mt-3 text-sm">
        <legend>{t("ws.regulab: tulis idea hanya untuk domain ini (tiada yang ditanda = semua domain mengikut rota)", "ws.regulab: write ideas only for these domains (none ticked = every domain the rota gives)")}</legend>
        <div className="mt-1 flex flex-wrap gap-x-4 gap-y-1">
          {[["fatwa", "Fatwa"], ["halal_my", "Halal"], ["makanan", "Makanan"], ["kosmetik", "Kosmetik"], ["farmaseutikal", "Farmaseutikal"],
            ["sains_kosmetik", "Sains kosmetik"], ["kajian_kes", "Kajian kes"]].map(([id, label]) => (
            <label key={id} className="flex items-center gap-1.5">
              <input type="checkbox" checked={f.regulabOnly.includes(id)}
                onChange={(e) => setF((x) => ({ ...x, regulabOnly: e.target.checked ? [...x.regulabOnly, id] : x.regulabOnly.filter((d) => d !== id) }))} />
              {label}</label>
          ))}
        </div>
      </fieldset>
      <label className="mt-3 flex items-center gap-2 text-sm">
        <input type="checkbox" checked={f.unofficial} onChange={(e) => setF((x) => ({ ...x, unofficial: e.target.checked }))} />
        {t("Benarkan sumber tidak rasmi (pakar halal dan sains kosmetik, Threads, Facebook, Instagram, YouTube, Reddit) mengisi slot selepas semua sumber rasmi", "Let unofficial sources (the halal and cosmetic-science experts, Threads, Facebook, Instagram, YouTube, Reddit) fill slots after every official one")}</label>
      <p className="mt-1 text-[12px] text-muted">{t("Anda menyemak setiap draf sebelum meluluskannya; draf daripada sumber tidak rasmi ditulis daripada soalan di sebaliknya dan dijawab dengan instrumen yang boleh dinamakan. LinkedIn kekal rasmi sahaja.",
        "You review every draft before approving it; a draft from an unofficial source is written from the question behind it and answered from an instrument that can be named. LinkedIn stays official only.")}</p>
      <label className="mt-3 flex items-center gap-2 text-sm">
        <input type="checkbox" checked={f.history} onChange={(e) => setF((x) => ({ ...x, history: e.target.checked }))} />
        {t("Hari ini dalam sejarah: satu fakta sejarah untuk setiap tarikh (ws.regulab sahaja)", "On this day in history: one history fact for every date (ws.regulab only)")}</label>
      <label className="mt-3 flex items-center gap-2 text-sm">
        <input type="checkbox" checked={f.evergreen} onChange={(e) => setF((x) => ({ ...x, evergreen: e.target.checked }))} />
        {t("Campuran seimbang 3:3 (ws.regulab sahaja): teras (regulator, FAQ cara mohon, dokumen) dan lain-lain (sejarah, trivia, nasihat Islamik, sirah)", "Balanced 3:3 mix (ws.regulab only): the core (regulator, FAQ how to apply, documents) and the others (history, trivia, Islamic reminder, sirah)")}</label>
      <p className="mt-1 text-[12px] text-muted">{t("Setiap dua hari: tiga slot teras dan tiga slot lain. Sejarah setiap tarikh; hari ganjil menambah satu daripada trivia, nasihat (satu ayat yang diambil daripada sumber yang diterbitkan dan anda tanda sebagai disemak, atau satu hadis yang dijelaskan dalam siri Irsyad al-Hadith Pejabat Mufti Wilayah) atau sirah (daripada siri yang sama atau suapan fatwa). Tiada ayat atau hadis ditaip daripada ingatan. Jawapan FAQ tanpa instrumen ditandakan [SAHKAN].",
        "Over every two days: three core slots and three others. History every date; odd dates add one of trivia, a nasihat (one ayat fetched from the published source and ticked as checked by you, or one hadith explained in the Federal Territories Mufti's Irsyad al-Hadith series) or a sirah post (from the same series or a fatwa-feed row). No ayat or hadith is typed from memory. A FAQ answer with no instrument carries [SAHKAN].")}</p>
      <label className="mt-3 block text-sm"><Label>{t("Topik yang tidak ditulis (asingkan dengan koma)", "Topics never written (comma separated)")}</Label>
        <input className="mt-1 w-full rounded-card border border-line bg-surface px-2 py-1.5 text-sm" value={f.blocked}
          onChange={(e) => setF((x) => ({ ...x, blocked: e.target.value }))} placeholder="minyak masak, cooking oil, ecoss" /></label>
      <p className="mt-1 text-[12px] text-muted">{t("Berita, notis atau post yang tajuk atau ringkasannya menyebut salah satu perkataan ini tidak ditulis. Cerita di sebalik post yang anda tolak juga tidak ditulis semula. Berita ekonomi, bencana alam dan sukan dibenarkan.",
        "A headline, notice or post whose title or summary names one of these words is not written. The story behind a post you rejected is never written again either. Economy, natural-disaster and sport news are allowed.")}</p>
      <div className="mt-3 flex flex-wrap items-end gap-3">
        <span className="flex gap-3 text-sm">
          {[["drgd", "DRGD"], ["fsqd", "FSQD"], ["faq", "FAQ"]].map(([k, l]) => (
            <label key={k} className="flex items-center gap-1.5"><input type="checkbox" checked={f.focus.includes(k)} onChange={() => toggleFocus(k)} />{l}</label>
          ))}
        </span>
        <label><Label>{t("Satu draf dalam setiap", "One draft in every")}</Label><Select value={f.every} onChange={(v) => setF((x) => ({ ...x, every: v }))} options={[2, 3, 4, 5, 6].map((n) => [String(n), String(n)])} /></label>
      </div>
      <p className="mt-1 text-[12px] text-muted">{t("Topik tumpuan: satu draf dalam setiap beberapa diambil daripada DRGD (pendaftaran ubat NPRA), FSQD (keselamatan dan kualiti makanan) atau bank FAQ anda, bila ada yang sesuai dengan rota. Kosongkan semua untuk mematikannya.",
        "Focus topics: one draft in every few is drawn from DRGD (NPRA drug registration), FSQD (food safety and quality) or your FAQ bank when one fits the rota. Untick all to switch it off.")}</p>
      <Button className="mt-4" onClick={submit} disabled={busy}><Save size={14} /> {t("Simpan auto-isi", "Save autofill")}</Button>
    </Card>
  );
}

const keyOf = (s) => String(s || "").toLowerCase().normalize("NFKD").replace(/[^a-z0-9]+/g, "_").replace(/^_|_$/g, "").slice(0, 30);

/* The Halal Executive FAQ feed (Wan, 23 Oct 2026: "pull the FAQ from halal executive repo, and if that faq in the repo
   update, so semasa also will update"). Its exec URL is a deploy secret of that project, not in its repository, so Wan
   pastes it here once; every scrape then mirrors the published rows (backend/semasa/faq_he.py). */
function HalalExecutiveFaq({ settings, save, onToast }) {
  const { t } = useLang();
  const [url, setUrl] = useState(settings.faq?.he_api_url || "");
  const [busy, setBusy] = useState(false);
  useEffect(() => { setUrl(settings.faq?.he_api_url || ""); }, [settings.faq?.he_api_url]);
  const ok = !url.trim() || /^https:\/\/script\.google(?:usercontent)?\.com\/.+\/exec/.test(url.trim());
  const submit = async () => {
    setBusy(true);
    try {
      const { data: live } = await supabase.from(TABLES.settings).select("value").eq("key", "faq").maybeSingle();
      const liveValue = live?.value && typeof live.value === "object" ? live.value : (settings.faq || {});
      await save("faq", { ...liveValue, he_api_url: url.trim() });
      onToast(url.trim() ? t("Disimpan: scrape seterusnya menyalin FAQ Halal Executive.", "Saved: the next scrape mirrors the Halal Executive FAQ.")
        : t("Dikosongkan: FAQ Halal Executive tidak disalin lagi.", "Cleared: the Halal Executive FAQ is no longer mirrored."), "ok");
    } catch (e) { onToast(/0 rows|faq/i.test(e.message) ? t("Jalankan supabase/007_faq.sql dahulu.", "Run supabase/007_faq.sql first.") : e.message, "danger"); }
    setBusy(false);
  };
  return (
    <Card className="space-y-3 p-5" data-he-faq>
      <div>
        <h3 className="text-lg">{t("FAQ Halal Executive", "Halal Executive FAQ")}</h3>
        <p className="mt-1 text-[12px] text-muted">{t("Tampal alamat Apps Script Halal Executive (…/exec). Setiap scrape menyalin FAQ yang diterbitkan di sana sebagai entri sedia di sini, mengemas kini yang berubah, dan menandakan yang ditarik balik sebagai dibuang. Kategori yang anda letak sendiri tidak dialih.",
          "Paste the Halal Executive Apps Script address (…/exec). Every scrape mirrors the FAQ published there as ready entries here, updates what changed, and marks what was unpublished as dismissed. A category you set yourself is never moved.")}</p>
      </div>
      <label className="block"><Label hint={ok ? "" : t("alamat …/exec dijangka", "an …/exec address is expected")}>{t("Alamat Apps Script", "Apps Script address")}</Label>
        <Input value={url} onChange={(e) => setUrl(e.target.value)} placeholder="https://script.google.com/macros/s/…/exec" /></label>
      <Button size="sm" onClick={submit} disabled={busy || !ok}><Save size={12} /> {t("Simpan", "Save")}</Button>
    </Card>
  );
}

/* Anti slop in levels (supabase/052, backend/semasa/antislop.py). The worker reads the level before every post and film it writes and
   keeps the slop it found, before and after its own edits. Run each level for a while, then read the table: the level with the least
   slop left per 1,000 characters, once it has enough outputs, is the better one. */
function AntislopLevels({ settings, save, onToast }) {
  const { t } = useLang();
  const live = levelOf(settings.antislop);
  const [level, setLevel] = useState(live);
  const [rows, setRows] = useState([]);
  const [busy, setBusy] = useState(false);
  useEffect(() => { setLevel(live); }, [live]);
  useEffect(() => {
    let on = true;
    supabase.from(TABLES.antislopLog).select("level,chars,raw_hits,final_hits").order("at", { ascending: false }).limit(1000)
      .then(({ data }) => { if (on) setRows(data || []); });
    return () => { on = false; };
  }, []);
  const submit = async () => {
    setBusy(true);
    try {
      await save("antislop", { level });
      onToast(t("Disimpan: post dan filem seterusnya ditulis pada aras ini.", "Saved: the next posts and films are written at this level."), "ok");
    } catch (e) { onToast(/0 rows/i.test(e.message) ? t("Jalankan supabase/052_antislop_levels.sql dahulu.", "Run supabase/052_antislop_levels.sql first.") : e.message, "danger"); }
    setBusy(false);
  };
  const names = {
    off: t("Mati: tiada peraturan, tiada suntingan (kawalan)", "Off: no rules, no edits (the control)"),
    clean: t("Bersih: suntingan mesin sahaja", "Clean: the machine edits only"),
    full: t("Penuh: peraturan kepada penulis + suntingan mesin", "Full: the rules to the writers + the machine edits"),
  };
  const summary = summarise(rows), v = verdict(summary);
  const num = (x) => (x === null ? "-" : x.toFixed(2));
  return (
    <Card className="space-y-3 p-5" data-antislop-levels>
      <div>
        <h3 className="text-lg">{t("Anti slop berperingkat", "Anti slop in levels")}</h3>
        <p className="mt-1 text-[12px] text-muted">{t("Pilih satu aras dan biarkan ia menulis beberapa post dan filem. Pekerja menyimpan berapa banyak slop yang ditemuinya sebelum dan selepas suntingannya, jadi jadual di bawah menunjukkan aras mana yang lebih baik.",
          "Pick a level and let it write some posts and films. The worker keeps how much slop it found before and after its own edits, so the table below shows which level is better.")}</p>
      </div>
      <div className="flex flex-wrap items-end gap-3">
        <label className="block"><Label>{t("Aras sekarang", "Level now")}</Label>
          <Select value={level} onChange={setLevel} options={LEVELS.map((l) => [l, names[l]])} /></label>
        <Button size="sm" onClick={submit} disabled={busy || level === live}><Save size={12} /> {t("Simpan", "Save")}</Button>
      </div>
      <div className="overflow-x-auto">
        <table className="w-full text-left text-[12.5px]">
          <thead className="text-muted"><tr>
            <th className="py-1 pr-3 font-medium">{t("Aras", "Level")}</th>
            <th className="py-1 pr-3 font-medium">{t("Hasil", "Outputs")}</th>
            <th className="py-1 pr-3 font-medium">{t("Slop ditulis / 1,000 aksara", "Slop written / 1,000 chars")}</th>
            <th className="py-1 font-medium">{t("Slop tinggal / 1,000 aksara", "Slop left / 1,000 chars")}</th>
          </tr></thead>
          <tbody>
            {summary.map((s) => (
              <tr key={s.level} className={`border-t border-line ${v.best === s.level ? "font-medium text-accent" : ""}`}>
                <td className="py-1.5 pr-3">{s.level}{s.level === live ? ` · ${t("sekarang", "now")}` : ""}</td>
                <td className="py-1.5 pr-3">{s.outputs}{!s.enough && s.outputs > 0 ? ` · ${t("belum cukup", "too few yet")}` : ""}</td>
                <td className="py-1.5 pr-3">{num(s.rawPer1k)}</td>
                <td className="py-1.5">{num(s.finalPer1k)}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      <p className="text-[11.5px] text-muted">{v.ready
        ? t(`Setakat ini aras "${v.best}" meninggalkan slop paling sedikit.`, `So far the "${v.best}" level leaves the least slop.`)
        : t("Belum cukup untuk dibandingkan: perlukan sekurang-kurangnya 10 hasil pada dua aras.", "Not enough to compare yet: it needs at least 10 outputs on two levels.")}
        {" "}{t("Slop ditulis = apa yang penulis hasilkan; slop tinggal = selepas suntingan mesin (hanya yang perlu mata manusia).",
          "Slop written = what the writer produced; slop left = after the machine edits (only what needs a person's eye).")}</p>
    </Card>
  );
}

/* The FAQ categories the AI chooses from, and the chips in the FAQ tab. "lain" (Other) always stays:
   it is where anything that fits nowhere else goes. */
function FaqCategories({ settings, save, onToast }) {
  const { t, lang } = useLang();
  const [rows, setRows] = useState([]);
  const [busy, setBusy] = useState(false);
  useEffect(() => {
    setRows(faqCategories(settings).map((c) => ({ ...c, subs: c.subs.join(", "), fresh: false })));
  }, [JSON.stringify(settings.faq?.categories)]); // eslint-disable-line react-hooks/exhaustive-deps -- a change elsewhere must not wipe an edit here
  const set = (i, k, v) => setRows((r) => r.map((x, j) => (j === i ? { ...x, [k]: v } : x)));

  async function submit() {
    const cats = rows.map((r) => {
      const subs = [...new Set(r.subs.split(",").map((x) => x.trim()).filter(Boolean))];
      const c = { key: r.fresh ? keyOf(r.key || r.bm) : r.key, bm: r.bm.trim(), en: (r.en || r.bm).trim(), subs };
      if (r.auto) Object.assign(c, { auto: true, auto_at: r.auto_at || null });
      const autoSubs = (r.auto_subs || []).filter((x) => subs.includes(x));
      if (autoSubs.length) c.auto_subs = autoSubs;
      return c;
    });
    if (cats.some((c) => !c.key || !c.bm)) return onToast(t("Setiap kategori perlukan nama BM.", "Each category needs a BM name."), "warn");
    const keys = cats.map((c) => c.key);
    if (new Set(keys).size !== keys.length) return onToast(t("Dua kategori mempunyai kunci yang sama.", "Two categories have the same key."), "warn");
    setBusy(true);
    try {
      // what Wan removed from the bot's own additions, the bot never adds again (semasa/faq_sort.py)
      const before = faqCategories(settings);
      const kept = new Set(cats.map((c) => c.key));
      const declined = new Set((settings.faq?.declined || []).map(String));
      for (const c of before) {
        if (c.auto && !kept.has(c.key)) declined.add(c.bm);
        const now = cats.find((x) => x.key === c.key);
        for (const sub of c.auto_subs || []) if (!now || !now.subs.includes(sub)) declined.add(sub);
      }
      // the bot may have added to the list since this page loaded it: keep those additions, don't erase them unseen
      const { data: live } = await supabase.from(TABLES.settings).select("value").eq("key", "faq").maybeSingle();
      const liveValue = live?.value && typeof live.value === "object" ? live.value : (settings.faq || {});
      const known = new Set(before.map((c) => c.key));
      const knownSubs = Object.fromEntries(before.map((c) => [c.key, new Set(c.subs)]));
      const merged = [...cats];
      for (const c of faqCategories({ faq: liveValue })) {
        if (c.auto && !known.has(c.key) && !merged.some((x) => x.key === c.key)) {
          merged.splice(Math.max(0, merged.findIndex((x) => x.key === "lain")), 0, c);
        }
        const mine = merged.find((x) => x.key === c.key);
        for (const sub of c.auto_subs || []) {
          if (mine && known.has(c.key) && !knownSubs[c.key].has(sub) && !mine.subs.includes(sub)) {
            mine.subs = [...mine.subs, sub]; mine.auto_subs = [...(mine.auto_subs || []), sub];
          }
        }
      }
      for (const d of liveValue.declined || []) declined.add(String(d));
      await save("faq", { ...liveValue, categories: merged, declined: [...declined], changed_at: new Date().toISOString() });
      onToast(t("Kategori FAQ disimpan.", "FAQ categories saved."), "ok");
    } catch (e) {
      onToast(/0 rows|faq/i.test(e.message) ? t("Jalankan supabase/007_faq.sql dahulu.", "Run supabase/007_faq.sql first.") : e.message, "danger");
    }
    setBusy(false);
  }

  return (
    <Card className="space-y-3 p-5">
      <div>
        <h3 className="text-lg">{t("Kategori FAQ", "FAQ categories")}</h3>
        <p className="mt-1 text-[12px] text-muted">{lang === "en" ? (<>The AI picks one category and one subcategory from this list. Subcategories are separated by commas.
          Semasa can also add categories (when at least 2 questions fit one) and subcategories of its own, marked
          <b> ✦ made by Semasa</b>, and re-sorts the questions in Other whenever this list changes. A Semasa category or
          subcategory you remove is never made again. Questions you placed yourself are never moved.</>) : (<>AI memilih satu kategori dan satu subkategori daripada senarai ini. Subkategori dipisah dengan koma.
          Semasa juga boleh menambah kategori (bila sekurang-kurangnya 2 soalan sesuai dengannya) dan subkategori sendiri, ditanda
          <b> ✦ dicipta Semasa</b>, dan menyusun semula soalan dalam Lain-lain setiap kali senarai ini berubah. Kategori atau
          subkategori Semasa yang anda buang tidak akan dicipta semula. Soalan yang anda letak sendiri tidak akan dialih.</>)}</p>
      </div>
      {rows.map((r, i) => (
        <div key={i} className="grid gap-2 rounded-tile bg-surface-2/60 p-2.5 sm:grid-cols-[1fr_1fr_2fr_auto]">
          {(r.auto || (r.auto_subs || []).length > 0) && (
            <p className="text-[10px] text-accent sm:col-span-4">✦ {r.auto ? t("Kategori dicipta Semasa", "Category made by Semasa") : t("Subkategori dicipta Semasa", "Subcategory made by Semasa")}
              {(r.auto_subs || []).length > 0 && `: ${r.auto_subs.join(", ")}`}</p>
          )}
          <Input value={r.bm} onChange={(e) => set(i, "bm", e.target.value)} placeholder={t("Nama (BM)", "Name (BM)")} aria-label={t("Nama kategori BM", "Category name (BM)")} />
          <Input value={r.en} onChange={(e) => set(i, "en", e.target.value)} placeholder="Name (EN)" aria-label={t("Nama kategori EN", "Category name (EN)")} />
          <Input value={r.subs} onChange={(e) => set(i, "subs", e.target.value)} placeholder={t("Subkategori, dipisah koma", "Subcategories, comma-separated")} aria-label={t("Subkategori", "Subcategories")} />
          {r.key === "lain" ? <span className="self-center px-2 text-[11px] text-muted">{t("tetap", "fixed")}</span> : (
            <button type="button" aria-label={t("Buang kategori", "Remove category")} onClick={() => setRows((x) => x.filter((_, j) => j !== i))}
              className="self-center rounded p-1 text-muted hover:text-danger"><Trash2 size={14} /></button>
          )}
        </div>
      ))}
      <div className="flex flex-wrap gap-2">
        <Button variant="ghost" size="sm" onClick={() => setRows((x) => [...x.filter((c) => c.key !== "lain"),
          { key: "", bm: "", en: "", subs: "", fresh: true }, ...x.filter((c) => c.key === "lain")])}><Plus size={12} /> {t("Tambah kategori", "Add category")}</Button>
        <Button size="sm" onClick={submit} disabled={busy}><Save size={12} /> {t("Simpan kategori FAQ", "Save FAQ categories")}</Button>
      </div>
    </Card>
  );
}

/* Wan's tabung: Indonesian words the writers still slip in. Every writer is told to avoid them, and the
   compliance check blocks them in captions and slides, exactly like the built-in list. */
function IndoTabung({ settings, save, onToast }) {
  const { t } = useLang();
  const [rows, setRows] = useState([]);
  const [indo, setIndo] = useState("");
  const [bm, setBm] = useState("");
  const [busy, setBusy] = useState(false);
  useEffect(() => {
    const list = settings.bahasa?.indo;
    setRows(Array.isArray(list) ? list.map((e) => (typeof e === "string" ? { indo: e, bm: "" } : { indo: e.indo || "", bm: e.bm || "" })) : []);
  }, [JSON.stringify(settings.bahasa?.indo)]); // eslint-disable-line react-hooks/exhaustive-deps

  async function persist(next, msg) {
    setBusy(true);
    let ok = false;
    try { await save("bahasa", { ...(settings.bahasa || {}), indo: next }); setRows(next); onToast(msg, "ok"); ok = true; } catch (e) {
      onToast(/0 rows/.test(e.message) ? t("Jalankan supabase/007_faq.sql dahulu (ia menyediakan tabung ini).", "Run supabase/007_faq.sql first (it sets up this list).") : e.message, "danger");
    }
    setBusy(false);
    return ok;
  }
  async function add(e) {
    e.preventDefault();
    const w = indo.replace(/\s+/g, " ").trim().toLowerCase();
    if (!w) return;
    if (BUILT_IN_INDO.includes(w)) return onToast(t('"{w}" sudah dalam senarai terbina.', '"{w}" is already in the built-in list.', { w }), "info");
    if (rows.some((r) => r.indo.toLowerCase() === w)) return onToast(t('"{w}" sudah ada dalam tabung.', '"{w}" is already in the list.', { w }), "info");
    // the words stay in the boxes when the save fails, so nothing typed is lost
    if (await persist([...rows, { indo: w, bm: bm.trim() }], t('"{w}" ditambah. Semua penulis AI akan mengelaknya.', '"{w}" added. Every AI writer will avoid it.', { w }))) {
      setIndo(""); setBm("");
    }
  }

  return (
    <Card className="space-y-3 p-5">
      <div>
        <h3 className="text-lg">{t("Tabung perkataan Indonesia", "Indonesian word list")}</h3>
        <p className="mt-1 text-[12px] text-muted">{t("Perkataan atau frasa Indonesia yang masih terlepas. Setiap penulis AI (draf, slaid, FAQ) diberitahu untuk mengelaknya, dan semakan menyekat kelulusan jika ia muncul dalam kapsyen atau slaid. FAQ yang mengandunginya ditanda perlu semakan.",
          "Indonesian words or phrases that still slip through. Every AI writer (drafts, slides, FAQ) is told to avoid them, and the check blocks approval if one appears in a caption or slide. An FAQ that contains one is marked needs check.")}</p>
      </div>
      <form onSubmit={add} className="grid gap-2 sm:grid-cols-[1fr_1fr_auto]">
        <Input value={indo} onChange={(e) => setIndo(e.target.value)} placeholder={t("Perkataan Indonesia (cth: memakai)", "Indonesian word (e.g. memakai)")} aria-label={t("Perkataan Indonesia", "Indonesian word")} />
        <Input value={bm} onChange={(e) => setBm(e.target.value)} placeholder={t("Guna ini (cth: menggunakan), pilihan", "Use this instead (e.g. menggunakan), optional")} aria-label={t("Perkataan Malaysia", "Malaysian word")} />
        <Button type="submit" size="sm" disabled={busy || !indo.trim()}><Plus size={12} /> {t("Tambah", "Add")}</Button>
      </form>
      {rows.length > 0 ? (
        <ul className="flex flex-wrap gap-2">
          {rows.map((r, i) => (
            <li key={r.indo} className="inline-flex items-center gap-1.5 rounded-pill border border-line bg-surface-2/60 px-3 py-1 text-xs">
              <s className="text-danger">{r.indo}</s>{r.bm && <span>→ <b>{r.bm}</b></span>}
              <button type="button" aria-label={t("Buang {w}", "Remove {w}", { w: r.indo })} disabled={busy} className="text-muted hover:text-danger"
                onClick={() => persist(rows.filter((_, j) => j !== i), t('"{w}" dibuang daripada tabung.', '"{w}" removed from the list.', { w: r.indo }))}><Trash2 size={11} /></button>
            </li>
          ))}
        </ul>
      ) : <p className="text-[12px] text-muted">{t("Tabung masih kosong.", "The list is still empty.")}</p>}
      <p className="text-[11px] text-muted">{t("Sudah disekat tanpa perlu ditambah: {list}.", "Already blocked without being added: {list}.", { list: BUILT_IN_INDO.join(", ") })}</p>
    </Card>
  );
}

/* One run of Mireld (Wan, 26 Sep 2026: "can we try mireld for 1 run to scan and do the image"). The next scrape and the
   next worker run that has something to ask each ask Mireld FIRST: summaries, drafts, and the read of a picture.
   rootsys answers whatever Mireld cannot, so nothing is lost. Each part then reports here and switches itself off
   (backend/semasa/trial.py). The row is made by the worker, which the browser cannot do. */
export function MireldTrial({ settings, save, onToast }) {
  const { t } = useLang();
  const [busy, setBusy] = useState(false);
  const row = settings.llm_trial;
  const v = row || {};
  const waiting = v.scrape === true || v.media === true;

  async function start() {
    setBusy(true);
    try {
      await save("llm_trial", { ...v, scrape: true, media: true, requested_at: new Date().toISOString() });
      onToast(t("Percubaan dimulakan: scrape seterusnya dan kerja Semasa seterusnya akan tanya Mireld dahulu.",
        "Trial set: the next scrape and Semasa's next job will ask Mireld first."), "ok");
    } catch (e) {
      onToast(/not found/.test(e.message)
        ? t("Suis ini dibuat oleh Semasa pada larian pertamanya selepas kemas kini ini (dalam 15 minit). Cuba lagi selepas itu.",
          "Semasa makes this switch on its first run after this update (within 15 minutes). Try again after that.")
        : e.message, "danger");
    }
    setBusy(false);
  }

  const Result = ({ label, r }) => (!r ? null : (
    <div className="min-w-0 rounded-tile bg-surface-2/60 p-3 text-[12px]">
      <p className="font-semibold">{label} · <span className={r.ok ? "text-ok" : "text-danger"}>{r.ok ? t("Mireld menjawab", "Mireld answered") : t("Mireld tidak menjawab", "Mireld did not answer")}</span>
        <span className="font-normal text-muted"> · {stampMYT(r.at)}</span></p>
      {r.why ? <p className="mt-1 [overflow-wrap:anywhere] text-muted">{r.why}</p> : (
        <ul className="mt-1 space-y-0.5 text-muted">
          <li>{t("Model", "Model")}: <b className="text-ink">{r.model}</b></li>
          <li>{t("Jawapan Mireld {a}, gagal {m} · rootsys menjawab {r}", "Mireld answered {a}, missed {m} · rootsys answered {r}",
            { a: r.mireld_answers, m: r.mireld_misses, r: r.rootsys_answers })}</li>
          <li>{t("Gambar dibaca oleh Mireld {a}, tidak dapat dibaca {b} · oleh rootsys {c}", "Pictures read by Mireld {a}, not read {b} · by rootsys {c}",
            { a: r.picture_read_by_mireld, b: r.picture_not_read_by_mireld, c: r.picture_read_by_rootsys })}</li>
          <li className="[overflow-wrap:anywhere]">{t("Model dalam senarai Mireld", "Models Mireld lists")}: {r.models?.length || 0}
            {r.image_models?.length ? ` · ${t("nampak seperti model gambar", "look like image models")}: ${r.image_models.join(", ")}` : ""}</li>
          {r.stopped && <li className="text-warn">{r.stopped}</li>}
          {r.run && <li><a className="text-accent underline" href={r.run} target="_blank" rel="noopener noreferrer">{t("Buka larian", "Open the run")}</a></li>}
        </ul>
      )}
    </div>
  ));

  return (
    <Card className="space-y-3 p-5">
      <div className="flex flex-wrap items-start justify-between gap-3">
        <div className="min-w-0">
          <h3 className="flex items-center gap-2 text-lg"><FlaskConical size={17} /> {t("Cuba Mireld untuk satu larian", "Try Mireld for one run")}</h3>
          <p className="mt-1 max-w-2xl text-sm text-muted">
            {t("Scrape seterusnya dan kerja Semasa seterusnya bertanya Mireld dahulu: ringkasan berita, draf, dan bacaan gambar. rootsys menjawab apa yang Mireld tidak dapat, jadi tiada kerja hilang. Keputusan muncul di sini dan percubaan berhenti sendiri.",
              "The next scrape and Semasa's next job ask Mireld first: the news summaries, the drafts, and the read of a picture. rootsys answers what Mireld cannot, so no work is lost. The result appears here and the trial switches itself off.")}</p>
        </div>
        <Button onClick={start} disabled={busy || waiting || !row}>{waiting ? t("Menunggu larian…", "Waiting for a run…") : t("Cuba sekali", "Try once")}</Button>
      </div>
      {!row && <p className="text-[12px] text-muted">{t("Suis ini muncul selepas Semasa berjalan sekali dengan kemas kini ini.", "This switch appears after Semasa has run once with this update.")}</p>}
      {waiting && <p className="text-[12px] text-muted">{t("Menunggu: {p}. Scrape berjalan tiga kali sehari (untuk cepat: GitHub → Actions → Scrape isu semasa → Run workflow); bahagian Semasa berjalan pada kerja seterusnya yang bertanya penulis.",
        "Waiting for: {p}. A scrape runs three times a day (to hurry it: GitHub → Actions → Scrape isu semasa → Run workflow); Semasa's part runs on its next job that asks the writer.",
        { p: [v.scrape === true && "scrape", v.media === true && t("kerja Semasa", "Semasa job")].filter(Boolean).join(", ") })}</p>}
      <div className="grid gap-3 md:grid-cols-2">
        <Result label="Scrape" r={v.scrape_result} />
        <Result label={t("Kerja Semasa", "Semasa job")} r={v.media_result} />
      </div>
    </Card>
  );
}

/* The three AI slots, set here instead of only in GitHub (Wan, 27 Sep 2026: "can add in setting reader, image
   generation, image reader key and endpoint"). supabase/016_ai_settings.sql keeps each key where the page can never
   read it back, and bound to the endpoint it was typed with; the worker lays these over the GitHub secrets
   (backend/semasa/ai_config.py). An empty field keeps what GitHub says. */
const AI_SLOTS = [
  { slot: "reader", icon: ScrollText, providers: ["openai", "anthropic"],
    bm: "Pembaca & penulis teks", en: "Text reader & writer",
    whatBm: "membaca berita, menulis idea, draf, FAQ", whatEn: "reads the news, writes ideas, drafts, FAQ" },
  { slot: "motion", icon: Clapperboard, providers: ["openai", "anthropic"],
    bm: "Penulis video motion", en: "Motion video writer",
    whatBm: "menulis komposisi video motion (Video → Motion); kosong = pasukan AI pilih", whatEn: "writes the motion-video composition (Video → Motion); empty = the AI team picks" },
  { slot: "image_gen", icon: ImagePlus, providers: ["cloudflare", "openai", "replicate"],
    bm: "Penjana gambar", en: "Image generation",
    whatBm: "melukis latar, suntingan AI botol", whatEn: "draws backgrounds and the AI bottle edit" },
  { slot: "image_reader", icon: Eye, providers: ["openai", "anthropic"],
    bm: "Pembaca gambar", en: "Image reader",
    whatBm: "membaca rujukan, menyemak label botol", whatEn: "reads references, checks the bottle label" },
];
const PROVIDER_LABEL = { openai: "OpenAI-compatible", anthropic: "Anthropic", cloudflare: "Cloudflare Workers AI", replicate: "Replicate" };
const ENDPOINT_HINT = {
  openai: "https://…/v1", anthropic: "https://api.anthropic.com", cloudflare: "Account ID (32)", replicate: "",
};
/* What GitHub's secrets and variables say, as the worker last loaded them (backend/semasa/ai_config.py record_github).
   A GitHub secret can never be read back, so a key shows only as set, with its last 4 characters, like the page's own. */
const hostPath = (u) => (u || "").replace(/^https:\/\//, "");
function githubOf(github, slot) {
  const runs = [github?.media, github?.scrape].filter((x) => x && typeof x === "object" && x[slot]);
  if (slot !== "image_gen") runs.sort((a, b) => String(b.at || "").localeCompare(String(a.at || "")));
  const run = runs[0];
  return run ? { ...run[slot], at: run.at, from: run === github?.media ? "media" : "scrape" } : null;
}
function githubFacts(slot, g, t) {
  const key = (k) => (k ? `${t("kunci", "key")} ${k}` : t("tiada kunci", "no key"));
  if (slot === "image_gen") {
    const p = g.provider, c = g[p] || {};
    if (p === "cloudflare") return [PROVIDER_LABEL[p], `${t("akaun", "account")} ${c.account || t("tiada", "none")}`, c.model, `${t("suntingan", "edit")} ${c.edit_model}`, `token ${c.key || t("tiada", "none")}`];
    if (p === "openai") return [PROVIDER_LABEL[p], hostPath(c.base_url), c.model, key(c.key)];
    return [PROVIDER_LABEL[p] || p, c.model, `${t("suntingan", "edit")} ${c.edit_model}`, `token ${c.key || t("tiada", "none")}`];
  }
  const facts = [PROVIDER_LABEL[g.provider] || g.provider, hostPath(g.base_url), g.model, key(g.key)];
  return slot === "image_reader" ? [t("alamat penulis", "the writer's endpoint"), ...facts.slice(1)] : facts;
}
function GithubNow({ slot, github, overridden }) {
  const { t } = useLang();
  const g = githubOf(github, slot);
  if (!g) {
    return <p className="text-[11px] text-muted" data-github-now="none">{t(
      "GitHub: belum dilaporkan. Dipaparkan selepas larian seterusnya (media setiap 15 minit, scrape tiga kali sehari).",
      "GitHub: not reported yet. Shown after the next run (media every 15 minutes, scrape three times a day).")}</p>;
  }
  const fb = slot === "reader" && g.fallback?.base_url ? g.fallback : null;
  return (
    <div className="rounded-tile border border-line bg-surface px-2.5 py-1.5 text-[11px] text-muted" data-github-now={slot}>
      <p className="break-words"><span className="font-medium text-ink">{t("Dalam GitHub", "In GitHub")}:</span>{" "}
        {githubFacts(slot, g, t).filter(Boolean).join(" · ")}</p>
      {fb && <p className="break-words">{t("Sandaran", "Backup")}: {hostPath(fb.base_url)} · {fb.model || t("Tiada", "None")} · {fb.key ? `${t("kunci", "key")} ${fb.key}` : t("tiada kunci", "no key")}</p>}
      {g.blocked && <p className="text-danger">{g.blocked}</p>}
      {fb?.blocked && <p className="text-danger">{fb.blocked}</p>}
      <p>{t("Dibaca oleh larian {w}, {at}.", "Read by the {w} run, {at}.", { w: g.from, at: stampMYT(g.at) })}{" "}
        {overridden ? t("Medan yang anda isi di bawah mengatasi ini; medan kosong masih guna GitHub.", "The fields you filled below win over this; empty fields still use GitHub.")
                    : t("Inilah yang digunakan sekarang.", "This is what is in use now.")}</p>
    </div>
  );
}

const blankAi = (slot) => ({ provider: slot === "image_gen" ? "cloudflare" : "openai", base_url: "", model: "", edit_model: "", key: "" });

export function AiSettings({ onToast, github }) {
  const { t } = useLang();
  const [rows, setRows] = useState({});
  const [forms, setForms] = useState({});
  const [busy, setBusy] = useState("");
  const [missing, setMissing] = useState(false);

  // `only`: after saving one slot, refresh that slot's form alone, so what is typed in the others (a key included)
  // is not wiped by the reload
  async function load(only) {
    const { data, error } = await supabase.from(TABLES.aiConfig).select("*");
    if (error) { setMissing(true); return; }
    setMissing(false);
    const by = Object.fromEntries((data || []).map((r) => [r.slot, r]));
    setRows(by);
    const formOf = (slot) => {
      const r = by[slot];
      return r ? { provider: r.provider, base_url: r.base_url || "", model: r.model || "", edit_model: r.edit_model || "", key: "" } : blankAi(slot);
    };
    setForms((f) => Object.fromEntries(AI_SLOTS.map(({ slot }) => [slot, !only || only === slot || !f[slot] ? formOf(slot) : f[slot]])));
  }
  useEffect(() => { load(); }, []);

  const set = (slot, k, v) => setForms((f) => ({ ...f, [slot]: { ...f[slot], [k]: v } }));

  async function saveSlot(slot, clearKey = false) {
    const f = forms[slot];
    setBusy(slot);
    const { data, error } = await supabase.rpc("semasa_save_ai_slot", {
      p_slot: slot, p_provider: f.provider, p_base_url: f.base_url, p_model: f.model, p_edit_model: f.edit_model,
      p_key: clearKey ? null : (f.key || null), p_clear_key: clearKey,
    });
    setBusy("");
    if (error) return onToast(errText(error), "danger");
    onToast(data?.key_dropped
      ? t("Disimpan. Kunci lama dibuang kerana alamat berubah: masukkan kunci untuk alamat baharu.", "Saved. The old key was dropped because the endpoint changed: enter the key for the new endpoint.")
      : t("Tetapan AI disimpan. Larian seterusnya menggunakannya.", "AI settings saved. The next run uses them."), data?.key_dropped ? "warn" : "ok");
    load(slot);
  }

  async function reset(slot) {
    setBusy(slot);
    const { error } = await supabase.rpc("semasa_clear_ai_slot", { p_slot: slot });
    setBusy("");
    if (error) return onToast(errText(error), "danger");
    onToast(t("Kembali kepada tetapan GitHub.", "Back to the GitHub settings."), "ok");
    load(slot);
  }

  if (missing) {
    return (
      <Card className="p-5 text-sm text-muted">
        <h3 className="flex items-center gap-2 text-lg text-ink"><KeyRound size={16} /> {t("Tetapan AI", "AI settings")}</h3>
        <p className="mt-1">{t("Jalankan supabase/016_ai_settings.sql dahulu.", "Run supabase/016_ai_settings.sql first.")}</p>
      </Card>
    );
  }

  return (
    <Card className="space-y-4 p-5">
      <div>
        <h3 className="flex items-center gap-2 text-lg"><KeyRound size={16} /> {t("Tetapan AI: kunci dan alamat", "AI settings: keys and endpoints")}</h3>
        <p className="mt-1 text-[12px] text-muted">{t(
          "Kosong = guna rahsia GitHub seperti sekarang. Kunci yang disimpan tidak akan dipaparkan semula (hanya 4 aksara terakhir), dan hanya dihantar ke alamat yang ditaip bersamanya. Tukar alamat tanpa kunci baharu, kunci lama dibuang.",
          "Empty = use the GitHub secrets as now. A saved key is never shown again (only its last 4 characters), and is only sent to the endpoint it was typed with. Change the endpoint without a new key and the old key is dropped.")}</p>
      </div>
      {AI_SLOTS.map(({ slot, icon: Icon, providers, bm, en, whatBm, whatEn }) => {
        const f = forms[slot] || blankAi(slot);
        const r = rows[slot];
        const cf = f.provider === "cloudflare", rep = f.provider === "replicate";
        return (
          <div key={slot} className="space-y-2 rounded-tile bg-surface-2/60 p-3" data-ai-slot={slot}>
            <div className="flex flex-wrap items-center justify-between gap-2">
              <p className="flex items-center gap-2 text-sm font-medium"><Icon size={14} className="text-accent" /> {t(bm, en)}
                <span className="font-normal text-muted">· {t(whatBm, whatEn)}</span></p>
              <span className={`rounded-pill px-2 py-0.5 text-[11px] ${r ? "bg-accent/15 text-accent" : "bg-surface text-muted"}`}>
                {r ? t("dari laman ini", "from this page") : "GitHub"}{r?.key_hint ? ` · ${t("kunci", "key")} ${r.key_hint}` : ""}
              </span>
            </div>
            <GithubNow slot={slot} github={github} overridden={!!r} />
            <div className="grid gap-2 sm:grid-cols-2">
              <label className="block"><Label>{t("Penyedia", "Provider")}</Label>
                <Select className="w-full" value={f.provider} onChange={(v) => set(slot, "provider", v)}
                  options={providers.map((p) => [p, PROVIDER_LABEL[p]])} aria-label={t("Penyedia", "Provider")} /></label>
              {!rep && (
                <label className="block"><Label hint={ENDPOINT_HINT[f.provider]}>{cf ? "Cloudflare Account ID" : t("Alamat (endpoint)", "Endpoint")}</Label>
                  <Input value={f.base_url} onChange={(e) => set(slot, "base_url", e.target.value)} placeholder={ENDPOINT_HINT[f.provider]}
                    autoComplete="off" spellCheck={false} /></label>
              )}
              <label className="block"><Label hint={slot === "image_gen" ? t("gambar dari kata-kata", "picture from words") : ""}>{t("Model", "Model")}</Label>
                <Input value={f.model} onChange={(e) => set(slot, "model", e.target.value)} autoComplete="off" spellCheck={false}
                  placeholder={cf ? "@cf/black-forest-labs/flux-1-schnell" : rep ? "black-forest-labs/flux-1.1-pro" : f.provider === "anthropic" ? "claude-haiku-4-5-20251001" : "gpt-4o-mini"} /></label>
              {slot === "image_gen" && f.provider !== "openai" && (
                <label className="block"><Label hint={t("lukis semula DENGAN gambar botol", "redraws WITH the bottle photo")}>{t("Model suntingan", "Edit model")}</Label>
                  <Input value={f.edit_model} onChange={(e) => set(slot, "edit_model", e.target.value)} autoComplete="off" spellCheck={false}
                    placeholder={cf ? "@cf/black-forest-labs/flux-2-klein-4b" : "black-forest-labs/flux-kontext-pro"} /></label>
              )}
              <label className="block sm:col-span-2"><Label hint={r?.key_hint ? t("kosongkan untuk kekalkan {h}", "leave empty to keep {h}", { h: r.key_hint }) : t("disimpan tersembunyi", "stored hidden")}>{cf ? "API token" : t("Kunci API", "API key")}</Label>
                <Input type="password" value={f.key} onChange={(e) => set(slot, "key", e.target.value)} autoComplete="new-password" spellCheck={false} /></label>
            </div>
            <div className="flex flex-wrap gap-2">
              <Button size="sm" onClick={() => saveSlot(slot)} disabled={busy === slot}><Save size={12} /> {t("Simpan", "Save")}</Button>
              {r?.key_hint && <Button size="sm" variant="soft" onClick={() => saveSlot(slot, true)} disabled={busy === slot}>{t("Buang kunci", "Remove key")}</Button>}
              {r && <Button size="sm" variant="ghost" onClick={() => reset(slot)} disabled={busy === slot}><Trash2 size={12} /> {t("Guna GitHub semula", "Use GitHub again")}</Button>}
            </div>
          </div>
        );
      })}
    </Card>
  );
}
