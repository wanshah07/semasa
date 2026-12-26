import { useMemo } from "react";
import { AlertTriangle, CalendarClock, ListTodo, Plus, Target } from "lucide-react";
import { useLang } from "../../lib/i18n";
import { dayNames } from "../../lib/brand";
import { fmtDate } from "../../lib/billing";
import { addDays, blankPlan, onDay, undated } from "../../lib/planner";
import { goalState } from "../../lib/plannerMoney";
import Button from "../ui/Button";
import Card from "../ui/Card";
import { Bar, DayList, EventRow, rm } from "./bits";

export const goalText = (g, n) => (g.unit === "RM" ? rm(n) : `${Number(n).toLocaleString("en-MY", { maximumFractionDigits: 1 })} ${g.unit || ""}`.trim());

/** What is late, what is today, what is coming, and how the goals stand. */
export default function PlannerToday({ events, plans, goals, txs, today, onOpen, onTick, onAdd, onGoals, busy }) {
  const { t } = useLang();
  const late = useMemo(() => events.filter((e) => e.state === "late"), [events]);
  const now = useMemo(() => onDay(events, today).filter((e) => e.state !== "late"), [events, today]);
  const days = useMemo(() => Array.from({ length: 7 }, (_, i) => addDays(today, i + 1)).map((d) => ({ d, list: events.filter((e) => e.date === d && e.kind !== "post") })).filter((x) => x.list.length), [events, today]);
  const loose = undated(plans);
  const head = (Icon, title, right) => <div className="mb-2 flex items-center justify-between gap-2"><h2 className="flex items-center gap-2 font-display text-lg"><Icon size={17} aria-hidden="true" /> {title}</h2>{right}</div>;
  const name = (d) => dayNames()[new Date(`${d}T00:00:00Z`).getUTCDay()];
  return (
    <div className="grid grid-cols-1 items-start gap-4 lg:grid-cols-3">
      <div className="space-y-4 lg:order-2">
        {late.length > 0 && <Card className="border-danger/40 p-4" data-planner-late>{head(AlertTriangle, t("Lewat ({n})", "Late ({n})", { n: late.length }))}<ul className="space-y-0.5">{late.slice(0, 12).map((e) => <EventRow key={e.id} e={e} withDate onOpen={onOpen} onTick={onTick} busy={busy} />)}</ul></Card>}
        <Card className="p-4" data-planner-today>
          {head(CalendarClock, t("Hari ini", "Today"), <Button size="sm" variant="ghost" onClick={() => onAdd(blankPlan(today, { kind: "task" }))}><Plus size={13} /> {t("Tambah", "Add")}</Button>)}
          <DayList events={now} onOpen={onOpen} onTick={onTick} busy={busy} empty={t("Tiada apa-apa dijadualkan hari ini.", "Nothing is on today.")} />
        </Card>
        {loose.length > 0 && <Card className="p-4">{head(ListTodo, t("Tugasan tanpa tarikh", "Tasks with no date"))}<ul className="space-y-0.5">{loose.slice(0, 15).map((p) => <EventRow key={p.id} e={{ id: p.id, ref: p.id, kind: "task", bm: p.title, en: p.title, own: true, state: "open" }} onOpen={onOpen} onTick={onTick} busy={busy} />)}</ul></Card>}
      </div>
      <Card className="p-4 lg:order-3" data-planner-next>
        {head(CalendarClock, t("7 hari akan datang", "The next 7 days"))}
        {days.map(({ d, list }) => <div key={d} className="mt-2"><p className="text-xs font-medium text-muted">{name(d)}, {fmtDate(d)}</p><ul className="space-y-0.5">{list.map((e) => <EventRow key={e.id} e={e} onOpen={onOpen} onTick={onTick} busy={busy} />)}</ul></div>)}
        {!days.length && <p className="py-3 text-sm text-muted">{t("Tiada tarikh penting minggu ini.", "No dates this week.")}</p>}
      </Card>
      <Card className="p-4 lg:order-1" data-planner-goal>
        {head(Target, t("Matlamat", "Goals"), <Button size="sm" variant="ghost" onClick={onGoals}>{t("Buka", "Open")}</Button>)}
        {goals.map((g, i) => {
          const s = goalState(g, today, txs);
          return (
            <div key={g.id} className={i ? "mt-4" : ""}>
              <p className="text-sm">{g.title}</p>
              <p className={`tabular-nums ${i ? "text-sm" : "font-display text-2xl"}`}>{goalText(g, s.now)} <span className="text-xs text-muted">/ {goalText(g, s.target)}</span></p>
              <div className="mt-1.5"><Bar pct={s.pct} label={`${g.title}: ${s.pct}%`} /></div>
              <p className="mt-1 text-xs text-muted">{s.pct}% · {s.done ? t("tercapai", "reached") : s.ahead >= 0 ? t("ikut jadual", "on track") : t("{a} di belakang jadual", "{a} behind", { a: goalText(g, Math.abs(s.ahead)) })} · {t("{n} hari lagi", "{n} days left", { n: s.daysLeft })}</p>
            </div>
          );
        })}
        {!goals.length && <div className="py-2 text-sm text-muted"><p>{t("Belum ada matlamat. Contoh: jualan RM100,000 pada 2027, dikira sendiri daripada Transaksi.", "No goal yet. For example: RM100,000 in sales in 2027, added up from Transactions.")}</p><Button size="sm" className="mt-3" onClick={onGoals}><Plus size={13} /> {t("Tetapkan matlamat", "Set a goal")}</Button></div>}
      </Card>
    </div>
  );
}
