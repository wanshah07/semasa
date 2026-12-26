import { useMemo, useState } from "react";
import { CartesianGrid, Legend, Line, LineChart, ReferenceLine, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import { Pencil, Plus, Trash2 } from "lucide-react";
import { useLang } from "../../lib/i18n";
import { fmtDate } from "../../lib/billing";
import { GOAL_SOURCES, blankGoal, goalState, validateGoal } from "../../lib/plannerMoney";
import Button from "../ui/Button";
import Card from "../ui/Card";
import { Input, Label, Modal, Select } from "../ui/Field";
import { goalText } from "./PlannerToday";
import { Bar } from "./bits";

const ACCENT = "rgb(var(--c-accent))", LINE = "rgb(var(--c-line))", MUTED = "rgb(var(--c-muted))";

/** The goals: the first one is the main one and gets the chart. A result is typed, or added up from confirmed transactions. */
export default function PlannerGoals({ goals, saveGoals, txs, today, books, busy, onToast }) {
  const { t, lang } = useLang();
  const L = lang === "en" ? 1 : 0;
  const [form, setForm] = useState(null);
  const [value, setValue] = useState(""), [date, setDate] = useState(today);
  const main = goals[0];
  const s = useMemo(() => (main ? goalState(main, today, txs) : null), [main, today, txs]);
  const put = (g) => saveGoals(goals.some((x) => x.id === g.id) ? goals.map((x) => (x.id === g.id ? g : x)) : [...goals, g]);
  const save = async (e) => {
    e.preventDefault();
    const bad = validateGoal(form, t);
    if (bad.length) return onToast(t("Lengkapkan: {f}", "Fill in: {f}", { f: bad.join(", ") }), "danger");
    if (await put({ ...form, id: form.id || crypto.randomUUID(), target: Number(form.target), start_value: Number(form.start_value) || 0 })) setForm(null);
  };
  const log = async (g, v, d) => { if (v === "" || !Number.isFinite(Number(v))) return; if (await put({ ...g, results: [...(g.results || []).filter((r) => r.date !== d), { date: d, value: Number(v) }].sort((a, b) => a.date.localeCompare(b.date)) })) setValue(""); };
  const drop = (g) => { if (window.confirm(t("Padam matlamat “{n}”?", "Delete the goal “{n}”?", { n: g.title }))) saveGoals(goals.filter((x) => x.id !== g.id)); };
  const set = (k) => (e) => setForm({ ...form, [k]: e?.target ? e.target.value : e });
  const dayOf = (n) => fmtDate(new Date(n).toISOString());
  const ticks = useMemo(() => { const p = s?.points || []; if (!p.length) return []; const a = p[0].at, z = p[p.length - 1].at; return [0, 1, 2, 3, 4].map((i) => a + Math.round(((z - a) * i) / 4 / 864e5) * 864e5); }, [s]);
  const short = (n) => (Math.abs(n) >= 1000 ? `${Math.round(n / 100) / 10}k` : String(n));

  return (
    <div className="space-y-4">
      {main && (
        <div className="grid grid-cols-1 items-start gap-4 lg:grid-cols-[minmax(0,1fr)_320px]">
          <Card className="p-4 sm:p-5" data-goal-main>
            <div className="flex flex-wrap items-start justify-between gap-2"><div><p className="text-xs text-muted">{t("Matlamat utama", "Main goal")}</p><h2 className="font-display text-xl">{main.title}</h2></div>
              <div className="flex gap-1"><Button size="sm" variant="ghost" onClick={() => setForm(main)}><Pencil size={13} /> {t("Sunting", "Edit")}</Button><Button size="sm" variant="ghost" onClick={() => drop(main)} aria-label={t("Padam", "Delete")}><Trash2 size={13} /></Button></div></div>
            <div className="mt-3 grid grid-cols-2 gap-3 sm:grid-cols-4">
              {[[t("Sekarang", "Now"), goalText(main, s.now)], [t("Sasaran", "Target"), goalText(main, s.target)], [t("Kemajuan", "Progress"), `${s.pct}%`], [t("Lawan jadual", "Against plan"), `${s.ahead >= 0 ? "+" : "−"}${goalText(main, Math.abs(s.ahead))}`]].map(([k, v]) => <div key={k} className="rounded-tile bg-surface-2/60 p-3"><p className="text-xs text-muted">{k}</p><p className="mt-0.5 text-base font-medium tabular-nums">{v}</p></div>)}
            </div>
            <div className="mt-4 h-[260px]" role="img" aria-label={t("Dirancang lawan sebenar", "Planned against actual")}>
              <ResponsiveContainer width="100%" height="100%">
                <LineChart data={s.points} margin={{ left: 0, right: 12, top: 8 }}>
                  <CartesianGrid vertical={false} stroke={LINE} />
                  <XAxis dataKey="at" type="number" domain={["dataMin", "dataMax"]} ticks={ticks} tickFormatter={(n) => dayOf(n).slice(0, 5)} tick={{ fontSize: 11, fill: MUTED }} stroke={LINE} minTickGap={24} />
                  <YAxis tickFormatter={short} tick={{ fontSize: 11, fill: MUTED }} stroke={LINE} width={44} />
                  <Tooltip labelFormatter={dayOf} formatter={(v, k) => [goalText(main, v), k]} contentStyle={{ fontSize: 12, borderRadius: 10 }} />
                  <Legend wrapperStyle={{ fontSize: 12 }} />
                  <ReferenceLine x={Date.parse(`${today}T00:00:00Z`)} stroke={MUTED} strokeDasharray="2 3" />
                  <Line dataKey="planned" name={t("Dirancang", "Planned")} stroke={MUTED} strokeWidth={2} strokeDasharray="5 4" dot={false} />
                  <Line dataKey="actual" name={t("Sebenar", "Actual")} stroke={ACCENT} strokeWidth={2} dot={{ r: 3 }} connectNulls />
                </LineChart>
              </ResponsiveContainer>
            </div>
            <p className="mt-2 text-xs text-muted">{fmtDate(main.start_date)} – {fmtDate(main.end_date)} · {(GOAL_SOURCES[main.source] || GOAL_SOURCES.manual)[L]}</p>
          </Card>
          <Card className="p-4">
            <h3 className="font-display text-lg">{t("Rekod hasil", "Log a result")}</h3>
            {main.source === "manual" ? (
              <form className="mt-2 space-y-2" onSubmit={(e) => { e.preventDefault(); log(main, value, date); }}>
                <label className="block"><Label>{t("Tarikh", "Date")}</Label><Input type="date" value={date} max={today} onChange={(e) => setDate(e.target.value)} /></label>
                <label className="block"><Label hint={t("jumlah semuanya, bukan tambahan", "the whole total, not what was added")}>{t("Jumlah sekarang", "Total now")} ({main.unit || "#"})</Label><Input type="number" step="any" value={value} onChange={(e) => setValue(e.target.value)} data-goal-value /></label>
                <Button type="submit" disabled={busy || value === ""}>{t("Rekod", "Log")}</Button>
              </form>
            ) : <p className="mt-2 text-sm text-muted">{t("Dikira sendiri daripada Transaksi yang sudah disemak. Yang belum disemak tidak dikira.", "Added up from checked Transactions. Unchecked ones do not count.")}</p>}
            <ul className="mt-3 divide-y divide-line/70 text-sm">{[...(main.results || [])].reverse().slice(0, 8).map((r) => <li key={r.date} className="flex justify-between gap-2 py-1.5"><span className="text-muted">{fmtDate(r.date)}</span><span className="tabular-nums">{goalText(main, r.value)}</span><button type="button" className="text-xs text-muted hover:text-danger" onClick={() => put({ ...main, results: main.results.filter((x) => x !== r) })}>{t("buang", "remove")}</button></li>)}</ul>
          </Card>
        </div>
      )}
      <div className="grid gap-4 md:grid-cols-2 xl:grid-cols-3">
        {goals.slice(1).map((g) => {
          const x = goalState(g, today, txs);
          return (
            <Card key={g.id} className="p-4" data-goal={g.id}>
              <div className="flex items-start justify-between gap-2"><p className="font-medium">{g.title}</p><div className="flex"><button type="button" className="p-2 text-muted hover:text-ink" onClick={() => setForm(g)} aria-label={t("Sunting", "Edit")}><Pencil size={13} /></button><button type="button" className="p-2 text-muted hover:text-danger" onClick={() => drop(g)} aria-label={t("Padam", "Delete")}><Trash2 size={13} /></button></div></div>
              <p className="tabular-nums">{goalText(g, x.now)} <span className="text-xs text-muted">/ {goalText(g, x.target)} · {x.pct}%</span></p>
              <div className="mt-2"><Bar pct={x.pct} label={`${g.title}: ${x.pct}%`} /></div>
              <div className="mt-3 flex flex-wrap gap-2">{g.source === "manual" && [1, 5].map((n) => <Button key={n} size="sm" variant="ghost" disabled={busy} onClick={() => log(g, x.now + n, today)}>+{n}</Button>)}<Button size="sm" variant="ghost" onClick={() => saveGoals([g, ...goals.filter((y) => y.id !== g.id)])}>{t("Jadikan utama", "Make it main")}</Button></div>
            </Card>
          );
        })}
      </div>
      <Button variant={goals.length ? "ghost" : "primary"} onClick={() => setForm(blankGoal(today))}><Plus size={14} /> {t("Tambah matlamat", "Add a goal")}</Button>

      <Modal open={Boolean(form)} onClose={() => setForm(null)} title={form?.id ? t("Sunting matlamat", "Edit goal") : t("Matlamat baharu", "New goal")}>
        {form && (
          <form className="grid gap-3 sm:grid-cols-2" data-goal-form data-unsaved={form.title ? "" : undefined} onSubmit={save}>
            <label className="sm:col-span-2"><Label>{t("Matlamat", "Goal")}</Label><Input value={form.title} onChange={set("title")} placeholder={t("Contoh: Jualan RM100,000 pada 2027", "e.g. RM100,000 in sales in 2027")} /></label>
            <label><Label>{t("Dikira daripada", "Counted from")}</Label><Select className="w-full" value={form.source} onChange={(v) => setForm({ ...form, source: v, ...(v === "manual" ? {} : { unit: "RM" }) })} options={Object.entries(GOAL_SOURCES).map(([k, v]) => [k, v[L]])} /></label>
            {form.source === "manual" ? <label><Label hint={t("RM, buku, kg", "RM, books, kg")}>{t("Unit", "Unit")}</Label><Input value={form.unit} onChange={set("unit")} maxLength={12} /></label>
              : <label><Label>{t("Akaun", "Books")}</Label><Select className="w-full" value={form.book || "all"} onChange={set("book")} options={books} /></label>}
            <label><Label>{t("Bermula daripada", "Starting from")}</Label><Input type="number" step="any" value={form.start_value} onChange={set("start_value")} /></label>
            <label><Label>{t("Sasaran", "Target")}</Label><Input type="number" step="any" value={form.target} onChange={set("target")} /></label>
            <label><Label>{t("Mula", "Start")}</Label><Input type="date" value={form.start_date} onChange={set("start_date")} /></label>
            <label><Label>{t("Tamat", "End")}</Label><Input type="date" value={form.end_date} onChange={set("end_date")} /></label>
            <div className="flex justify-end sm:col-span-2"><Button type="submit" disabled={busy}>{t("Simpan", "Save")}</Button></div>
          </form>
        )}
      </Modal>
    </div>
  );
}
