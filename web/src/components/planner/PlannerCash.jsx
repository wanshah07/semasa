import { useMemo, useState } from "react";
import { Area, AreaChart, CartesianGrid, ReferenceLine, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import { Plus, Trash2 } from "lucide-react";
import { useLang } from "../../lib/i18n";
import { fmtDate } from "../../lib/billing";
import { forecast } from "../../lib/cashflow";
import Button from "../ui/Button";
import Card from "../ui/Card";
import { Input, Label, Select } from "../ui/Field";
import { rm } from "./bits";

const ACCENT = "rgb(var(--c-accent))", LINE = "rgb(var(--c-line))", MUTED = "rgb(var(--c-muted))", DANGER = "rgb(var(--c-danger))";
const short = (n) => (Math.abs(n) >= 1000 ? `${Math.round(n / 100) / 10}k` : String(Math.round(n)));

/** What will be left in the accounts over the next 90 days (lib/cashflow.js), from a balance only Wan can type. */
export default function PlannerCash({ data, cash, saveCash, loading, busy, go }) {
  const { t } = useLang();
  const { today } = data;
  const [typed, setTyped] = useState({});
  const [extra, setExtra] = useState({ title: "", amount: "", direction: "out", date: today, repeat: "" });
  const [all, setAll] = useState(false);
  const f = useMemo(() => forecast({ today, days: 90, cash, subs: data.subs, docs: data.docs, renewals: data.renewals, txs: data.txs }), [today, cash, data]);
  const floor = Number(cash.floor) || 0;
  const value = (k) => typed[k] ?? (cash[k] ?? "");
  const leave = async (k) => {
    if (!(k in typed)) return;
    const v = String(typed[k]).trim(), next = v === "" ? "" : Number(v);
    if (String(cash[k] ?? "") !== v && (v === "" || Number.isFinite(next))) await saveCash({ ...cash, [k]: next, ...(k === "balance" ? { as_of: today } : {}) });
    setTyped((x) => { const { [k]: _, ...rest } = x; return rest; });
  };
  const box = (k, label, hint, props = {}) => (
    <label key={k}><Label hint={hint}>{label}</Label><Input type="number" step="0.01" inputMode="decimal" className="tabular-nums" value={value(k)} disabled={busy} onChange={(e) => setTyped({ ...typed, [k]: e.target.value })} onBlur={() => leave(k)} onKeyDown={(e) => { if (e.key === "Enter") e.currentTarget.blur(); }} data-cash={k} {...props} /></label>
  );
  const addExtra = async (e) => {
    e.preventDefault();
    if (!extra.title.trim() || !(Number(extra.amount) > 0) || !extra.date) return;
    if (await saveCash({ ...cash, extras: [...(cash.extras || []), { ...extra, id: Math.random().toString(36).slice(2, 9), title: extra.title.trim(), amount: Number(extra.amount) }] })) setExtra({ ...extra, title: "", amount: "" });
  };
  const dropExtra = (id) => saveCash({ ...cash, extras: (cash.extras || []).filter((x) => x.id !== id) });
  const dip = f.start && f.days.find((d) => d.balance < floor);
  const why = { completion: t("dibayar apabila kerja siap", "paid when the job is done"), late: t("sudah lewat, tarikh bayaran tidak pasti", "already late, no sure date"), price: t("nilai RM tidak diketahui", "no RM figure"), quiet: t("tiada resit lagi; mungkin sudah berhenti", "no receipt any more; it may have stopped") };
  if (loading) return <p className="p-6 text-sm text-muted">{t("Membaca transaksi…", "Reading the transactions…")}</p>;
  const shown = all ? f.items : f.items.slice(0, 14);
  const signed = (n) => `${n < 0 ? "−" : "+"}${rm(Math.abs(n))}`;
  return (
    <div className="space-y-4" data-planner-cash>
      <Card className="p-4">
        <div className="grid items-end gap-3 sm:grid-cols-2 lg:grid-cols-5">
          {box("balance", t("Baki semua akaun (RM)", "Balance, all accounts (RM)"), f.start ? t("ditaip {d}", "typed {d}", { d: fmtDate(cash.as_of) }) : t("mula di sini", "start here"))}
          {box("salary", t("Gaji bersih sebulan (RM)", "Take-home pay a month (RM)"), "")}
          {box("salary_day", t("Hari gaji masuk", "Pay day"), t("1 hingga 31", "1 to 31"), { min: 1, max: 31, step: 1, placeholder: "28" })}
          {box("living", t("Belanja biasa sebulan (RM)", "Usual spending a month (RM)"), t("selain bil", "besides bills"), { placeholder: String(f.usual.monthly || 0) })}
          {box("floor", t("Baki paling rendah yang selesa (RM)", "Lowest balance you are happy with (RM)"), t("untuk amaran", "for the warning"), { placeholder: "0" })}
        </div>
        <p className="mt-2 text-xs text-muted">{cash.living === "" || cash.living == null ? t("Belanja biasa diambil daripada purata {n} bulan lepas yang sudah disemak: {a} sebulan. Taip angka lain jika tidak tepat.", "Usual spending is the average of the last {n} months you have checked: {a} a month. Type another figure if it is wrong.", { n: f.usual.months, a: rm(f.usual.monthly) }) : t("Purata sebenar beberapa bulan lepas: {a} sebulan.", "The real average of recent months: {a} a month.", { a: rm(f.usual.monthly) })}
          {f.start?.moved ? ` ${t("Baki digerakkan {a} mengikut transaksi selepas {d}.", "The balance has moved {a} with the payments since {d}.", { a: signed(f.start.moved), d: fmtDate(cash.as_of) })}` : ""}{f.start && f.start.age > 14 ? ` ${t("Baki ini sudah {n} hari: taip yang baharu.", "This balance is {n} days old: type a new one.", { n: f.start.age })}` : ""}</p>
      </Card>

      {!f.start && <p className="rounded-tile bg-warn/10 p-3 text-sm text-warn" data-cash-empty>{t("Taip baki akaun anda dahulu. Tanpanya, angka di bawah hanya menunjukkan perubahan, bukan baki sebenar.", "Type your account balance first. Without it, the figures below show only the change, not a real balance.")}</p>}
      {dip && <p className="rounded-tile bg-danger/10 p-3 text-sm text-danger" data-cash-dip>{t("Baki dijangka turun di bawah {f} mulai {d}, dan paling rendah {a} pada {l}.", "The balance is expected to fall under {f} from {d}, with {a} at its lowest on {l}.", { f: rm(floor), d: fmtDate(dip.date), a: rm(f.low.balance), l: fmtDate(f.low.date) })}</p>}

      <div className="grid gap-3 sm:grid-cols-2 xl:grid-cols-4">
        {[[t("Dalam 30 hari", "In 30 days"), f.at[30]], [t("Dalam 60 hari", "In 60 days"), f.at[60]], [t("Dalam 90 hari", "In 90 days"), f.at[90]], [t("Paling rendah", "Lowest"), f.low.balance, fmtDate(f.low.date)]].map(([k, v, h]) => (
          <Card key={k} className="p-4"><p className="text-xs font-medium text-muted">{k}</p><p className={`mt-1.5 font-display text-2xl tabular-nums ${v < floor && f.start ? "text-danger" : ""}`}>{rm(v)}</p><p className="mt-0.5 text-xs text-muted">{h || (f.start ? t("baki dijangka", "expected balance") : t("perubahan sahaja", "change only"))}</p></Card>
        ))}
      </div>
      <Card className="p-4">
        <h2 className="font-display text-lg">{t("Baki 90 hari akan datang", "Balance over the next 90 days")}</h2>
        <div className="mt-2 h-[260px]" role="img" aria-label={t("Baki dijangka setiap hari; paling rendah {a} pada {d}", "The expected balance each day; {a} at its lowest on {d}", { a: rm(f.low.balance), d: fmtDate(f.low.date) })}>
          <ResponsiveContainer width="100%" height="100%">
            <AreaChart data={f.days} margin={{ left: 0, right: 12, top: 8 }}>
              <CartesianGrid vertical={false} stroke={LINE} />
              <XAxis dataKey="date" tickFormatter={(d) => fmtDate(d).slice(0, 5)} tick={{ fontSize: 11, fill: MUTED }} stroke={LINE} minTickGap={40} />
              <YAxis tickFormatter={short} tick={{ fontSize: 11, fill: MUTED }} stroke={LINE} width={48} />
              <Tooltip labelFormatter={(d) => fmtDate(d)} formatter={(v) => [rm(v), t("Baki", "Balance")]} contentStyle={{ fontSize: 12, borderRadius: 10 }} />
              <ReferenceLine y={floor} stroke={DANGER} strokeDasharray="4 4" />
              <Area type="stepAfter" dataKey="balance" stroke={ACCENT} strokeWidth={2} fill={ACCENT} fillOpacity={0.1} dot={false} isAnimationActive={false} />
            </AreaChart>
          </ResponsiveContainer>
        </div>
        <p className="mt-1 text-xs text-muted">{t("Garis putus-putus: baki paling rendah yang selesa ({f}). Ini anggaran, bukan baki bank.", "Dashed line: the lowest balance you are happy with ({f}). This is an estimate, not your bank balance.", { f: rm(floor) })}</p>
      </Card>

      <div className="grid grid-cols-1 items-start gap-4 lg:grid-cols-[minmax(0,1fr)_360px]">
        <Card className="p-4" data-cash-items>
          <h2 className="font-display text-lg">{t("Apa yang dikira", "What is counted")}</h2>
          <p className="text-xs text-muted">{t("Masuk {i}, bil dan bayaran {o}, belanja biasa {l} dalam 90 hari.", "In {i}, bills and payments {o}, usual spending {l} over 90 days.", { i: rm(f.totals.in), o: rm(f.totals.out), l: rm(f.totals.living) })}</p>
          <ul className="mt-2 divide-y divide-line/60 text-sm">
            {shown.map((x) => <li key={x.id} className="flex items-center gap-3 py-2"><span className="w-20 shrink-0 text-xs tabular-nums text-muted">{fmtDate(x.date)}</span><span className="min-w-0 flex-1 truncate">{t(x.bm, x.en)}{x.who ? <span className="text-muted"> · {x.who}</span> : null}{x.late && <span className="text-xs text-danger"> · {t("lewat", "late")}</span>}</span>
              {x.kind === "extra" && <button type="button" className="text-muted hover:text-danger" disabled={busy} onClick={() => dropExtra(x.ref)} aria-label={t("Buang {n}", "Remove {n}", { n: x.bm })}><Trash2 size={13} /></button>}
              <span className={`shrink-0 tabular-nums ${x.amount > 0 ? "text-ok" : ""}`}>{signed(x.amount)}</span></li>)}
          </ul>
          {f.items.length > 14 && <Button size="sm" variant="ghost" className="mt-1" onClick={() => setAll(!all)}>{all ? t("Tunjuk sedikit", "Show fewer") : t("Tunjuk semua ({n})", "Show all ({n})", { n: f.items.length })}</Button>}
        </Card>
        <div className="space-y-4">
          <Card className="p-4">
            <h2 className="font-display text-lg">{t("Tambah wang masuk atau keluar", "Add money in or out")}</h2>
            <form className="mt-2 grid grid-cols-2 gap-2" onSubmit={addExtra} data-cash-extra>
              <Input className="col-span-2" value={extra.title} maxLength={80} onChange={(e) => setExtra({ ...extra, title: e.target.value })} placeholder={t("Contoh: Bonus, sewa, zakat", "e.g. Bonus, rent, zakat")} aria-label={t("Nama", "Name")} />
              <Select value={extra.direction} onChange={(v) => setExtra({ ...extra, direction: v })} options={[["out", t("Keluar", "Out")], ["in", t("Masuk", "In")]]} aria-label={t("Arah", "Direction")} />
              <Input type="number" min="0" step="0.01" value={extra.amount} onChange={(e) => setExtra({ ...extra, amount: e.target.value })} placeholder="RM" aria-label={t("Jumlah", "Amount")} />
              <Input type="date" value={extra.date} onChange={(e) => setExtra({ ...extra, date: e.target.value })} aria-label={t("Tarikh", "Date")} />
              <Select value={extra.repeat} onChange={(v) => setExtra({ ...extra, repeat: v })} options={[["", t("Sekali", "Once")], ["monthly", t("Setiap bulan", "Every month")]]} aria-label={t("Ulang", "Repeat")} />
              <Button type="submit" className="col-span-2" disabled={busy || !extra.title.trim() || !(Number(extra.amount) > 0)}><Plus size={14} /> {t("Tambah", "Add")}</Button>
            </form>
          </Card>
          {f.left.length > 0 && <Card className="p-4" data-cash-left><h2 className="font-display text-lg">{t("Belum dikira", "Not counted")}</h2><ul className="mt-1 divide-y divide-line/60 text-sm">{f.left.map((x) => <li key={x.id} className="py-2"><p className="flex justify-between gap-2"><span className="min-w-0 truncate">{t(x.bm, x.en)}{x.who ? ` · ${x.who}` : ""}</span>{x.amount ? <span className="shrink-0 tabular-nums">{rm(x.amount)}</span> : null}</p><p className="text-xs text-muted">{why[x.why]}</p></li>)}</ul>
            {f.left.some((x) => x.why === "price" && x.kind === "bill") && <button type="button" className="mt-1 text-xs text-muted underline" onClick={() => go("langganan")}>{t("Isi harga di Langganan", "Fill in a price in Subscriptions")}</button>}</Card>}
        </div>
      </div>
    </div>
  );
}
