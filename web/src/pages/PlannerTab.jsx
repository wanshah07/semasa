import { useCallback, useEffect, useMemo, useState } from "react";
import { motion } from "framer-motion";
import { CloudUpload, Plus, Smartphone } from "lucide-react";
import { fadeUp } from "../design/motion";
import { TABLES, errText, supabase } from "../lib/SupabaseClient";
import { useLang } from "../lib/i18n";
import { useTable } from "../lib/hooks";
import { dayNames } from "../lib/brand";
import { fmtDate } from "../lib/billing";
import { PERSONAL, businessList } from "../lib/businesses";
import { KINDS, addDays, blankPlan, collect, monthOf, movedPlan, planRow, ticked, validatePlan } from "../lib/planner";
import Button from "../components/ui/Button";
import PlanForm from "../components/planner/PlanForm";
import PhoneCalendar from "../components/planner/PhoneCalendar";
import PlannerToday from "../components/planner/PlannerToday";
import PlannerMonth from "../components/planner/PlannerMonth";
import PlannerYear from "../components/planner/PlannerYear";
import PlannerGoals from "../components/planner/PlannerGoals";
import PlannerRenewals from "../components/planner/PlannerRenewals";
import PlannerCash from "../components/planner/PlannerCash";
import { PlannerBudget, PlannerRelief, PlannerReports } from "../components/planner/PlannerMoneyViews";

/* Perancang (Wan, 26 Dec 2026: "Build stages 1 and 2", after a planner he saw on Threads). It fills itself: posts, bills, invoices,
   projects, CRM follow-ups and LHDN's dates are read from their own pages (lib/planner.js collect) and never copied, so paying a bill
   there clears it here. Only Wan's own plans, tasks, goals and budgets are written (supabase/114_planner.sql). */

const today = () => new Date(Date.now() + 8 * 3600_000).toISOString().slice(0, 10);
const VIEWS = ["today", "month", "year", "renewals", "cash", "goals", "budget", "relief", "reports"];
const KEEP = "semasa.planner.kinds";
const keptKinds = () => { try { const v = JSON.parse(localStorage.getItem(KEEP)); if (Array.isArray(v)) return v.filter((k) => k in KINDS); } catch { /* the default */ } return Object.keys(KINDS); };

export default function PlannerTab({ user, posts, settings, onToast, go, openPost }) {
  const { t } = useLang();
  const day = today();
  const [view, setView] = useState("today");
  const [month, setMonth] = useState(monthOf(day)), [year, setYear] = useState(Number(day.slice(0, 4)));
  const [form, setForm] = useState(null), [busy, setBusy] = useState(false), [phone, setPhone] = useState(false), [book, setBook] = useState(PERSONAL);
  const [kinds, setKindsState] = useState(keptKinds);
  const setKinds = (v) => { setKindsState(v); try { localStorage.setItem(KEEP, JSON.stringify(v)); } catch { /* private window */ } };

  const plansT = useTable(TABLES.plans, { enabled: true, order: "start_date", ascending: true, limit: 2000 });
  const keptT = useTable(TABLES.planner, { enabled: true, order: "key", ascending: true, limit: 10, realtime: false });
  const subsT = useTable(TABLES.subscriptions, { enabled: true, order: "next_payment", ascending: true, limit: 500, realtime: false });
  const docsT = useTable(TABLES.billingDocs, { enabled: true, limit: 2000, realtime: false });
  const projT = useTable(TABLES.projects, { enabled: true, limit: 500, realtime: false });
  const renewT = useTable(TABLES.renewals, { enabled: true, order: "expires_on", ascending: true, limit: 1000 });
  const clientsT = useTable(TABLES.clients, { enabled: view === "renewals" || view === "cash", order: "company", ascending: true, limit: 500, realtime: false });
  const crmT = useTable(TABLES.crmContacts, { enabled: true, limit: 1000, realtime: false });
  const yearsT = useTable(TABLES.taxYears, { enabled: true, order: "year", limit: 20, realtime: false });
  const bizT = useTable(TABLES.businesses, { enabled: true, order: "sort", ascending: true, limit: 50, realtime: false });
  const kept = useMemo(() => Object.fromEntries(keptT.rows.map((r) => [r.key, r.value])), [keptT.rows]);
  const goals = useMemo(() => kept.goals?.list || [], [kept]);
  // the transactions are the long read: only for the money views, or a goal that adds them up
  const needMoney = ["cash", "budget", "relief", "reports"].includes(view) || goals.some((g) => g.source !== "manual");
  const txT = useTable(TABLES.transactions, { enabled: needMoney, order: "tx_date", limit: 5000, realtime: false });
  const rcptT = useTable(TABLES.receipts, { enabled: needMoney, order: "doc_date", limit: 3000, realtime: false });
  const reading = txT.loading || rcptT.loading;
  const missing = /semasa_plan/.test(`${plansT.error || ""}${keptT.error || ""}`);
  // a list that could not be read must never look like a day with nothing on it
  const broken = [plansT, keptT, renewT, subsT, docsT, projT, crmT, yearsT, ...(needMoney ? [txT, rcptT] : [])].map((x) => x.error).find((e) => e && !/semasa_plan|semasa_renewals/.test(e));

  const businesses = useMemo(() => businessList(bizT.rows), [bizT.rows]);
  const books = useMemo(() => [[PERSONAL, t("Peribadi", "Personal")], ...businesses.map((b) => [b.id, b.name]), ["all", t("Semua akaun", "All books")]], [businesses, t]);
  const stored = useMemo(() => Object.fromEntries(yearsT.rows.map((r) => [Number(r.year), r.data || {}])), [yearsT.rows]);
  const sources = useMemo(() => ({ today: day, plans: plansT.rows, posts: posts.rows, subs: subsT.rows, docs: docsT.rows, projects: projT.rows, contacts: crmT.rows, taxYears: yearsT.rows, renewals: renewT.rows.map((r) => (r.client_id ? { ...r, client: clientsT.rows.find((c) => c.id === r.client_id)?.company || "" } : r)) }), [renewT.rows, clientsT.rows, day, plansT.rows, posts.rows, subsT.rows, docsT.rows, projT.rows, crmT.rows, yearsT.rows]);
  const data = useMemo(() => ({ ...sources, txs: txT.rows, receipts: rcptT.rows, businesses, budget: kept.budget || {} }), [sources, txT.rows, rcptT.rows, businesses, kept]);
  const events = useMemo(() => {
    if (view === "month") return collect({ ...sources, from: addDays(`${month}-01`, -7), to: addDays(`${month}-28`, 14) });
    if (view === "year") return collect({ ...sources, posts: [], from: `${year}-01-01`, to: `${year}-12-31` });
    return view === "today" ? collect({ ...sources, from: addDays(day, -90), to: addDays(day, 7) }) : [];
  }, [view, sources, month, year, day]);

  const run = useCallback(async (work, said) => {
    setBusy(true);
    try { const { error } = await work(); if (error) throw new Error(errText(error)); if (said) onToast(said, "ok"); return true; }
    catch (e) { onToast(e.message, "danger"); return false; } finally { setBusy(false); }
  }, [onToast]);
  const keep = async (key, value) => { const ok = await run(() => supabase.from(TABLES.planner).upsert({ key, value })); if (ok) await keptT.reload(); return ok; };
  async function savePlan(f) {
    const bad = validatePlan(f, t);
    if (bad.length) return onToast(t("Lengkapkan: {f}", "Fill in: {f}", { f: bad.join(", ") }), "danger");
    const row = planRow(f);
    if (await run(() => (f.id ? supabase.from(TABLES.plans).update(row).eq("id", f.id) : supabase.from(TABLES.plans).insert({ ...row, created_by: user?.id || null })), t("Disimpan.", "Saved."))) { setForm(null); plansT.reload(); }
  }
  async function removePlan(f) {
    if (!window.confirm(t("Padam “{n}”?", "Delete “{n}”?", { n: f.title }))) return;
    if (await run(() => supabase.from(TABLES.plans).delete().eq("id", f.id), t("Dipadam.", "Deleted."))) { setForm(null); plansT.reload(); }
  }
  async function patchPlan(id, patch) { if (await run(() => supabase.from(TABLES.plans).update(patch).eq("id", id))) plansT.reload(); }
  const saveRenewal = async (id, row, said) => { const ok = await run(() => (id ? supabase.from(TABLES.renewals).update(row).eq("id", id) : supabase.from(TABLES.renewals).insert({ ...row, created_by: user?.id || null })), said); if (ok) renewT.reload(); return ok; };
  async function removeRenewal(r) {
    if (!window.confirm(t("Padam “{n}”?", "Delete “{n}”?", { n: r.title }))) return false;
    const ok = await run(() => supabase.from(TABLES.renewals).delete().eq("id", r.id), t("Dipadam.", "Deleted.")); if (ok) renewT.reload(); return ok;
  }
  const planOf = (id) => plansT.rows.find((p) => p.id === id);
  const tick = (e) => { const p = planOf(e.ref); if (p) patchPlan(p.id, { done_on: ticked(p, e.date || "", day) }); };
  const move = (id, to) => { const p = planOf(id); if (p && !p.repeat && p.start_date && p.start_date !== to) patchPlan(id, movedPlan(p, to)); };
  const open = (e) => { if (e.own) { const p = planOf(e.ref); if (p) setForm({ ...blankPlan(), ...p, start_date: p.start_date || "", end_date: p.end_date || "" }); } else if (e.kind === "renewal") setView("renewals"); else if (e.kind === "post") openPost(e.ref); else go(e.tab); };
  const add = useCallback((f) => setForm(f), []);
  // N opens the form, as + Add does; never while something is being typed
  useEffect(() => {
    const onKey = (e) => { if (e.key !== "n" || e.ctrlKey || e.metaKey || e.altKey || /^(INPUT|TEXTAREA|SELECT)$/.test(e.target?.tagName) || e.target?.isContentEditable || document.querySelector('[role="dialog"]')) return; e.preventDefault(); setForm(blankPlan(today(), { kind: "task" })); };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, []);

  const names = { today: t("Hari ini", "Today"), month: t("Bulan", "Month"), year: t("Tahun", "Year"), renewals: t("Pembaharuan", "Renewals"), cash: t("Ramalan tunai", "Cash forecast"), goals: t("Matlamat", "Goals"), budget: t("Bajet", "Budget"), relief: t("Pelepasan", "Reliefs"), reports: t("Laporan", "Reports") };
  const backup = settings?.backup;
  return (
    <main className="mx-auto max-w-page px-4 pb-20 pt-10 sm:px-6" data-planner>
      <motion.div variants={fadeUp} initial="hidden" animate="show" className="mb-5 flex flex-wrap items-end justify-between gap-3">
        <div>
          <p className="text-[13px] tabular-nums text-muted">{dayNames()[new Date(`${day}T00:00:00Z`).getUTCDay()]} · {fmtDate(day)}</p>
          <h1 className="font-display text-3xl">{t("Perancang", "Planner")}</h1>
          <p className="mt-1 max-w-2xl text-sm text-muted">{t("Terisi sendiri daripada post, bil, invois, projek, CRM dan tarikh LHDN. Tambah rancangan anda di atasnya.", "Fills itself from posts, bills, invoices, projects, CRM and LHDN's dates. Add your own plans on top.")}</p>
        </div>
        <div className="flex flex-wrap gap-2">
          <Button variant="ghost" onClick={() => setPhone(true)} data-open-phone><Smartphone size={14} /> {t("Kalendar telefon", "Phone calendar")}</Button>
          <Button onClick={() => add(blankPlan(day))} data-add-plan><Plus size={14} /> {t("Tambah", "Add")}</Button>
        </div>
      </motion.div>

      {missing && <p className="mb-4 rounded-tile bg-warn/10 p-3 text-sm text-warn">{t("Jadual belum ada: jalankan supabase/114_planner.sql sekali.", "The tables are not there yet: run supabase/114_planner.sql once.")}</p>}
      {broken && <p className="mb-4 rounded-tile bg-danger/10 p-3 text-sm text-danger">{t("Ada senarai yang gagal dibaca, jadi halaman ini mungkin tidak lengkap: {e}", "A list could not be read, so this page may be incomplete: {e}", { e: broken })}</p>}

      <div className="mb-5 flex gap-1 overflow-x-auto rounded-pill bg-surface-2 p-1" role="tablist" aria-label={t("Paparan", "Views")}>
        {VIEWS.map((v) => <button key={v} type="button" role="tab" aria-selected={view === v} onClick={() => setView(v)} data-view={v} className={`min-h-[40px] shrink-0 rounded-pill px-4 text-sm lg:min-h-[34px] ${view === v ? "bg-surface text-ink shadow-card" : "text-muted hover:text-ink"}`}>{names[v]}</button>)}
      </div>

      {view === "today" && <PlannerToday events={events} plans={plansT.rows} goals={goals} txs={txT.rows} today={day} onOpen={open} onTick={tick} onAdd={add} onGoals={() => setView("goals")} busy={busy} />}
      {view === "month" && <PlannerMonth events={events} today={day} month={month} setMonth={setMonth} kinds={kinds} setKinds={setKinds} onOpen={open} onTick={tick} onAdd={add} onMove={move} busy={busy} />}
      {view === "year" && <PlannerYear events={events} year={year} setYear={setYear} today={day} onOpen={open} onAdd={add} onMonth={(m) => { setMonth(m); setView("month"); }} />}
      {view === "renewals" && <PlannerRenewals rows={renewT.rows} loading={renewT.loading} error={renewT.error} today={day} businesses={businesses} clients={clientsT.rows} subs={subsT.rows} busy={busy} save={saveRenewal} remove={removeRenewal} onToast={onToast} />}
      {view === "cash" && <PlannerCash data={data} cash={kept.cash || {}} saveCash={(v) => keep("cash", v)} loading={reading} busy={busy} go={go} />}
      {view === "goals" && <PlannerGoals goals={goals} saveGoals={(list) => keep("goals", { list })} txs={txT.rows} today={day} books={[...books].reverse()} busy={busy} onToast={onToast} />}
      {view === "budget" && <PlannerBudget data={data} budget={kept.budget || {}} saveBudget={(v) => keep("budget", v)} books={books} book={book} setBook={setBook} loading={reading} busy={busy} go={go} />}
      {view === "relief" && <PlannerRelief data={data} stored={stored} loading={reading} go={go} />}
      {view === "reports" && <PlannerReports data={data} stored={stored} books={books} book={book} setBook={setBook} loading={reading} onToast={onToast} />}

      <p className="mt-8 flex flex-wrap items-center gap-2 text-xs text-muted" data-backup><CloudUpload size={13} aria-hidden="true" />
        {backup?.at ? t("Sandaran terakhir ke Google Drive: {d}", "Last backup to Google Drive: {d}", { d: `${fmtDate(new Date(Date.parse(backup.at) + 8 * 3600_000).toISOString())}` }) : t("Sandaran harian ke Google Drive akan bermula pada 04:35.", "The daily backup to Google Drive starts at 04:35.")}
        {backup?.error ? <span className="text-danger">{t("Cubaan terakhir gagal: {e}", "The last try failed: {e}", { e: backup.error })}</span> : backup?.url ? <a className="underline" href={backup.url} target="_blank" rel="noreferrer">{t("buka fail", "open the file")}</a> : null}</p>

      <PlanForm form={form} setForm={setForm} onSave={savePlan} onDelete={removePlan} busy={busy} />
      <PhoneCalendar open={phone} onClose={() => setPhone(false)} feed={kept.feed} saveFeed={(v) => keep("feed", v)} base={import.meta.env.VITE_SUPABASE_URL} busy={busy} onToast={onToast} />
    </main>
  );
}
