import { useMemo, useState } from "react";
import { Bar as Column, BarChart, CartesianGrid, Legend, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import { ChevronLeft, ChevronRight, FileSpreadsheet, Printer } from "lucide-react";
import { useLang } from "../../lib/i18n";
import { addMonths, daysBetween, monthOf } from "../../lib/planner";
import { TX_CATEGORY_WORDS } from "../../lib/transactions";
import { budgetMonth, budgetYear, reliefLeft, withBudget } from "../../lib/plannerMoney";
import { REPORTS, buildReport, monthName, reportHtml, saveExcel } from "../../lib/plannerReport";
import { printReport } from "../../lib/expertReport";
import { fmtDate } from "../../lib/billing";
import Button from "../ui/Button";
import Card from "../ui/Card";
import { Input, Select } from "../ui/Field";
import { Bar, rm } from "./bits";

const ACCENT = "rgb(var(--c-accent))", LINE = "rgb(var(--c-line))", MUTED = "rgb(var(--c-muted))";
const Loading = () => { const { t } = useLang(); return <p className="p-6 text-sm text-muted">{t("Membaca transaksi…", "Reading the transactions…")}</p>; };

/** Budget against spending, a month at a time, for one set of books. */
export function PlannerBudget({ data, budget, saveBudget, books, book, setBook, loading, busy, go }) {
  const { t, lang } = useLang();
  const L = lang === "en" ? 1 : 0, { today } = data;
  const [month, setMonth] = useState(monthOf(today));
  const [every, setEvery] = useState(false);
  const [typed, setTyped] = useState({});                       // category → what is being typed, saved when the box is left
  const args = { today, book, budget, txs: data.txs, receipts: data.receipts, subs: data.subs };
  const m = useMemo(() => budgetMonth({ month, ...args }), [month, book, budget, data]); // eslint-disable-line react-hooks/exhaustive-deps
  const year = useMemo(() => budgetYear({ year: month.slice(0, 4), ...args }), [month, book, budget, data]); // eslint-disable-line react-hooks/exhaustive-deps
  const leave = async (code) => {
    if (!(code in typed)) return;
    const now = m.rows.find((r) => r.code === code)?.budget;
    if (String(now ?? "") !== typed[code].trim()) await saveBudget(withBudget(budget, book, month, code, typed[code].trim()));
    setTyped((x) => { const { [code]: _, ...rest } = x; return rest; });
  };
  const T = m.totals;
  const inUse = m.rows.filter((r) => r.budget != null || r.spent || r.planned || r.check), listed = every || !m.since ? m.rows : inUse;
  if (loading) return <Loading />;
  return (
    <div className="space-y-4">
      <div className="flex flex-wrap items-center gap-2">
        <Button size="sm" variant="ghost" onClick={() => setMonth(monthOf(addMonths(`${month}-01`, -1)))} aria-label={t("Bulan sebelum", "Previous month")}><ChevronLeft size={15} /></Button>
        <h2 className="min-w-[150px] text-center font-display text-lg">{monthName(month, lang)}</h2>
        <Button size="sm" variant="ghost" onClick={() => setMonth(monthOf(addMonths(`${month}-01`, 1)))} aria-label={t("Bulan seterusnya", "Next month")}><ChevronRight size={15} /></Button>
        <Select value={book} onChange={setBook} options={books} aria-label={t("Akaun", "Books")} />
      </div>
      <div className="grid gap-3 sm:grid-cols-2 xl:grid-cols-4">
        {[[t("Wang masuk", "Money in"), rm(T.income), t("disahkan", "confirmed")], [t("Belanja", "Spent"), rm(T.spent), T.budget ? t("daripada bajet {a}", "of a {a} budget", { a: rm(T.budget) }) : t("belum ada bajet", "no budget yet")],
          [t("Masuk tolak keluar", "In less out"), rm(T.net), ""], [t("Bil belum dibayar", "Bills still to pay"), rm(T.planned), t("bulan ini, ikut Langganan", "this month, from Subscriptions")]].map(([k, v, h]) => <Card key={k} className="p-4"><p className="text-xs font-medium text-muted">{k}</p><p className="mt-1.5 font-display text-2xl tabular-nums">{v}</p><p className="mt-0.5 text-xs text-muted">{h}</p></Card>)}
      </div>
      {(T.check > 0 || T.checkIn > 0 || T.foreign > 0) && <p className="rounded-tile bg-warn/10 p-3 text-sm text-warn" data-budget-check>{t("Belum dikira: {a} keluar dan {b} masuk yang belum anda semak", "Not counted: {a} out and {b} in that you have not checked", { a: rm(T.check), b: rm(T.checkIn) })}{T.foreign > 0 ? t(", dan {n} bayaran mata wang asing tanpa nilai RM", ", and {n} foreign payments with no RM figure", { n: T.foreign }) : ""}. <button type="button" className="underline" onClick={() => go("transaksi")}>{t("Semak di Transaksi", "Check in Transactions")}</button></p>}
      <Card className="p-2 sm:p-4" data-planner-budget={month}>
        <div className="hidden grid-cols-[150px_120px_minmax(0,1fr)_120px_120px] gap-3 px-2 pb-2 text-xs font-medium text-muted md:grid"><span>{t("Kategori", "Category")}</span><span>{t("Bajet", "Budget")}</span><span /><span className="text-right">{t("Belanja", "Spent")}</span><span className="text-right">{t("Baki", "Left")}</span></div>
        <ul>
          {listed.map((r) => {
            const name = (TX_CATEGORY_WORDS[r.code] || [r.code, r.code])[L];
            return (
              <li key={r.code} className="grid grid-cols-[minmax(0,1fr)_110px] items-center gap-x-3 gap-y-1.5 border-t border-line/60 px-2 py-2.5 text-sm md:grid-cols-[150px_120px_minmax(0,1fr)_120px_120px]" data-budget={r.code}>
                <span>{name}</span>
                <Input type="number" min="0" step="0.01" inputMode="decimal" className="!px-3 !py-1.5 text-right tabular-nums" aria-label={t("Bajet {n}", "Budget for {n}", { n: name })} disabled={busy || book === "all"} value={typed[r.code] ?? (r.budget ?? "")} placeholder="0"
                  onChange={(e) => setTyped({ ...typed, [r.code]: e.target.value })} onBlur={() => leave(r.code)} onKeyDown={(e) => { if (e.key === "Enter") e.currentTarget.blur(); }} />
                <div className="col-span-2 md:col-span-1">{r.budget ? <Bar pct={r.pct} over={r.over} extra={(r.planned / r.budget) * 100} label={`${name}: ${r.pct}%`} /> : null}</div>
                <span className="text-xs tabular-nums md:text-right md:text-sm">{rm(r.spent)}{r.planned > 0 && <span className="block text-xs text-muted">+ {rm(r.planned)} {t("bil", "bills")}</span>}{r.check > 0 && <span className="block text-xs text-warn">{rm(r.check)} {t("belum disemak", "unchecked")}</span>}</span>
                <span className={`text-right text-xs tabular-nums md:text-sm ${r.over ? "text-danger" : "text-muted"}`}>{r.left == null ? "–" : r.over ? t("lebih {a}", "over by {a}", { a: rm(-r.left) }) : rm(r.left)}</span>
              </li>
            );
          })}
        </ul>
        {m.since && inUse.length < m.rows.length && <Button size="sm" variant="ghost" className="mx-2 mt-1" onClick={() => setEvery(!every)}>{every ? t("Tunjuk yang digunakan sahaja", "Show only those in use") : t("Tunjuk semua kategori ({n} lagi)", "Show every category ({n} more)", { n: m.rows.length - inUse.length })}</Button>}
        <p className="px-2 pt-2 text-xs text-muted">{book === "all" ? t("Pilih satu akaun untuk menetapkan bajet.", "Choose one set of books to set a budget.") : m.since && m.since !== month ? t("Bajet ini ditetapkan pada {m} dan terus dipakai. Mengubahnya di sini berkuat kuasa mulai bulan ini.", "This budget was set in {m} and carries on. Changing it here takes effect from this month.", { m: monthName(m.since, lang) }) : t("Bajet terus dipakai pada bulan seterusnya sehingga anda mengubahnya.", "A budget carries on to the next months until you change it.")}</p>
      </Card>
      <Card className="p-4">
        <h3 className="font-display text-lg">{t("Sepanjang {y}", "Through {y}", { y: month.slice(0, 4) })}</h3>
        <div className="mt-2 h-[240px]" role="img" aria-label={t("Masuk dan belanja setiap bulan", "Money in and spent each month")}>
          <ResponsiveContainer width="100%" height="100%">
            <BarChart data={year.map((x) => ({ ...x, label: monthName(x.month, lang).slice(0, 3) }))} margin={{ left: 0, right: 8 }} barGap={2}>
              <CartesianGrid vertical={false} stroke={LINE} /><XAxis dataKey="label" tick={{ fontSize: 11, fill: MUTED }} stroke={LINE} interval={0} /><YAxis tickFormatter={(n) => (n >= 1000 ? `${Math.round(n / 1000)}k` : n)} tick={{ fontSize: 11, fill: MUTED }} stroke={LINE} width={40} />
              <Tooltip formatter={(v, k) => [rm(v), k]} contentStyle={{ fontSize: 12, borderRadius: 10 }} cursor={{ fill: "rgba(148,163,184,0.12)" }} /><Legend wrapperStyle={{ fontSize: 12 }} />
              <Column dataKey="income" name={t("Masuk", "In")} fill={MUTED} fillOpacity={0.45} radius={[4, 4, 0, 0]} maxBarSize={18} /><Column dataKey="spent" name={t("Belanja", "Spent")} fill={ACCENT} radius={[4, 4, 0, 0]} maxBarSize={18} />
            </BarChart>
          </ResponsiveContainer>
        </div>
      </Card>
    </div>
  );
}

/** What can still be claimed, and how long is left to spend on it. */
export function PlannerRelief({ data, stored, loading, go }) {
  const { t, lang } = useLang();
  const { today } = data, L = lang === "en";
  const [year, setYear] = useState(Number(today.slice(0, 4)));
  const rows = useMemo(() => reliefLeft({ year, stored: stored[year] || {}, ...data }), [year, stored, data]);
  const used = rows.filter((r) => r.used > 0), open = rows.filter((r) => !r.used);
  const days = daysBetween(today, `${year}-12-31`);
  if (loading) return <Loading />;
  const line = (r) => (
    <li key={r.code} className="py-3" data-relief-left={r.code}>
      <div className="flex justify-between gap-3 text-sm"><span>{L ? r.en : r.bm}</span><span className="shrink-0 tabular-nums">{t("baki {a}", "{a} left", { a: rm(r.left) })}</span></div>
      <div className="mt-1.5"><Bar pct={r.pct} label={`${L ? r.en : r.bm}: ${r.pct}%`} /></div>
      <p className="mt-1 text-xs text-muted">{t("direkod {a} daripada had {b}", "{a} recorded of a {b} limit", { a: rm(r.used), b: rm(r.cap) })}{r.over ? ` · ${t("lebih had tidak dikira", "over the limit is not counted")}` : ""}</p>
    </li>
  );
  return (
    <div className="space-y-4">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <Select value={String(year)} onChange={(v) => setYear(Number(v))} options={[-1, 0, 1].map((n) => Number(today.slice(0, 4)) + n).filter((y) => y >= 2026).map((y) => [String(y), t("Tahun taksiran {y}", "Year of assessment {y}", { y })])} aria-label={t("Tahun taksiran", "Year of assessment")} />
        <p className={`text-sm ${days >= 0 && days <= 30 ? "text-warn" : "text-muted"}`} data-relief-days>{days > 0 ? t("{n} hari lagi untuk berbelanja bagi TT {y} (hingga {d})", "{n} days left to spend for YA {y} (until {d})", { n: days, y: year, d: fmtDate(`${year}-12-31`) }) : days === 0 ? t("Hari ini hari terakhir untuk TT {y}", "Today is the last day for YA {y}", { y: year }) : t("Tahun {y} sudah tutup: hanya resit yang ada boleh dituntut", "{y} has closed: only receipts you already have count", { y: year })}</p>
      </div>
      {used.length > 0 && <Card className="p-4"><h2 className="font-display text-lg">{t("Sudah ada tuntutan", "Already begun")}</h2><ul className="divide-y divide-line/60">{used.map(line)}</ul></Card>}
      <Card className="p-4"><h2 className="font-display text-lg">{t("Belum direkod apa-apa", "Nothing recorded yet")}</h2><ul className="gap-x-8 divide-y divide-line/60 md:columns-2 md:divide-y-0">{open.map((r) => <li key={r.code} className="flex break-inside-avoid justify-between gap-3 py-1.5 text-sm" data-relief-left={r.code}><span>{L ? r.en : r.bm}</span><span className="shrink-0 tabular-nums text-muted">{rm(r.cap)}</span></li>)}</ul></Card>
      <p className="text-xs text-muted">{t("Had ialah maksimum yang dibenarkan LHDN. Tuntut hanya belanja sebenar yang memenuhi syarat dan ada resit. Angka datang daripada halaman Cukai dan tanda pelepasan dalam Transaksi.", "The limit is the most LHDN allows. Claim only what was really spent, meets the conditions and has a receipt. The figures come from the Tax page and the relief tags in Transactions.")} <button type="button" className="underline" onClick={() => go("cukai")}>{t("Buka Cukai", "Open Tax")}</button></p>
    </div>
  );
}

/** The four reports, on paper or in Excel. */
export function PlannerReports({ data, stored, books, book, setBook, loading, onToast }) {
  const { t, lang } = useLang();
  const L = lang === "en" ? 1 : 0, { today } = data;
  const [kind, setKind] = useState("money"), [period, setPeriod] = useState(monthOf(today)), [busy, setBusy] = useState(false);
  const periods = useMemo(() => { const y = Number(today.slice(0, 4)); return [[String(y), t("Tahun {y}", "Year {y}", { y })], [String(y - 1), t("Tahun {y}", "Year {y}", { y: y - 1 })], [String(y + 1), t("Tahun {y}", "Year {y}", { y: y + 1 })], ...Array.from({ length: 14 }, (_, i) => monthOf(addMonths(`${monthOf(today)}-01`, 1 - i))).map((m) => [m, monthName(m, lang)])]; }, [today, lang]); // eslint-disable-line react-hooks/exhaustive-deps
  const report = useMemo(() => (loading ? null : buildReport({ kind, period, lang, data: { ...data, stored, book, bookName: books.find((b) => b[0] === book)?.[1] } })), [kind, period, lang, data, stored, book, books, loading]);
  if (loading || !report) return <Loading />;
  const paper = () => printReport(reportHtml(report, { lang, stamp: t("dijana {d}", "made {d}", { d: fmtDate(today) }), landscape: kind === "tx" }));
  const excel = async () => { setBusy(true); try { await saveExcel(report); } catch (e) { onToast(t("Excel gagal: {e}", "Excel failed: {e}", { e: String(e?.message || e).slice(0, 120) }), "danger"); } finally { setBusy(false); } };
  const num = (v) => (typeof v === "number" ? (v < 0 ? `(${rm(-v).slice(3)})` : rm(v).slice(3)) : v ?? "");
  return (
    <div className="space-y-4">
      <Card className="flex flex-wrap items-center gap-2 p-3">
        <Select value={kind} onChange={setKind} options={Object.entries(REPORTS).map(([k, v]) => [k, v[L]])} aria-label={t("Laporan", "Report")} />
        <Select value={period} onChange={setPeriod} options={periods} aria-label={t("Tempoh", "Period")} />
        {["money", "tx"].includes(kind) && <Select value={book} onChange={setBook} options={books} aria-label={t("Akaun", "Books")} />}
        <span className="flex-1" />
        <Button size="sm" onClick={paper} data-report-pdf><Printer size={14} /> {t("PDF / cetak", "PDF / print")}</Button>
        <Button size="sm" variant="ghost" disabled={busy} onClick={excel} data-report-excel><FileSpreadsheet size={14} /> Excel</Button>
      </Card>
      <Card className="overflow-hidden" data-planner-report={kind}>
        <div className="bg-accent px-5 py-4 text-accent-ink"><h2 className="font-display text-xl">{report.title}</h2><p className="text-sm">{report.sub}</p></div>
        <div className="space-y-6 p-4 sm:p-5">
          {report.sections.map((s) => (
            <section key={s.title} className="overflow-x-auto"><h3 className="mb-1 font-medium">{s.title}</h3>
              <table className="w-full text-sm"><thead className="text-left text-xs text-muted"><tr>{s.head.map((h, i) => <th key={h + i} className={`px-2 py-1.5 font-medium ${i && s.rows.some((r) => typeof r[i] === "number") ? "text-right" : ""}`}>{h}</th>)}</tr></thead>
                <tbody>{s.rows.slice(0, 60).map((r, i) => <tr key={i} className="border-t border-line/60">{r.map((v, j) => <td key={j} className={`px-2 py-1.5 ${typeof v === "number" ? "text-right tabular-nums" : ""}`}>{num(v)}</td>)}</tr>)}
                  {!s.rows.length && <tr><td className="px-2 py-3 text-muted" colSpan={s.head.length}>{t("Tiada rekod dalam tempoh ini.", "Nothing recorded in this period.")}</td></tr>}</tbody>
                {s.total && <tfoot><tr className="border-t-2 border-ink/60 font-medium">{s.total.map((v, j) => <td key={j} className={`px-2 py-1.5 ${typeof v === "number" ? "text-right tabular-nums" : ""}`}>{num(v)}</td>)}</tr></tfoot>}</table>
              {s.rows.length > 60 && <p className="mt-1 text-xs text-muted">{t("60 daripada {n} ditunjuk; PDF dan Excel ada semuanya.", "60 of {n} shown; the PDF and Excel have them all.", { n: s.rows.length })}</p>}
              {s.note && <p className="mt-1 text-xs text-muted">{s.note}</p>}</section>
          ))}
        </div>
      </Card>
      <p className="text-xs text-muted">{t("PDF: tekan PDF / cetak, kemudian pilih “Simpan sebagai PDF”. Pada iPhone, cubit pratonton keluar dan kongsi.", "PDF: press PDF / print, then choose “Save as PDF”. On an iPhone, pinch the preview open and share it.")}</p>
    </div>
  );
}
