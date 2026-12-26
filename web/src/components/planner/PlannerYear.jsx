import { useEffect, useMemo, useState } from "react";
import { ChevronLeft, ChevronRight } from "lucide-react";
import { useLang } from "../../lib/i18n";
import { fmtDate } from "../../lib/billing";
import { blankPlan, lastDay, monthBars, onDay } from "../../lib/planner";
import { monthName } from "../../lib/plannerReport";
import Button from "../ui/Button";
import Card from "../ui/Card";
import { LOOK } from "./bits";

const BAR = 20;

/** The whole year on one page: a row a month, a plan as a bar, the dates that matter as dots. Drag across days to make a plan. */
export default function PlannerYear({ events, year, setYear, today, onOpen, onAdd, onMonth }) {
  const { t, lang } = useLang();
  const [sel, setSel] = useState(null);                       // { month, a, b } while days are being dragged over
  const months = useMemo(() => Array.from({ length: 12 }, (_, i) => `${year}-${String(i + 1).padStart(2, "0")}`), [year]);
  const marks = useMemo(() => events.filter((e) => ["tax", "invoice", "bill", "project", "crm", "task"].includes(e.kind) || (e.kind === "plan" && e.repeats && !e.end)), [events]);
  useEffect(() => {                                            // let go anywhere: the plan runs over the days passed
    if (!sel) return undefined;
    const up = () => { const [a, b] = [sel.a, sel.b].sort((x, y) => x - y), d = (n) => `${sel.month}-${String(n).padStart(2, "0")}`; setSel(null); onAdd(blankPlan(d(a), { end_date: a === b ? "" : d(b) })); };
    window.addEventListener("pointerup", up, { once: true });
    return () => window.removeEventListener("pointerup", up);
  }, [sel, onAdd]);
  return (
    <Card className="p-3 sm:p-4" data-planner-year={year}>
      <div className="mb-3 flex flex-wrap items-center justify-between gap-2">
        <div className="flex items-center gap-1">
          <Button size="sm" variant="ghost" onClick={() => setYear(year - 1)} aria-label={t("Tahun sebelum", "Previous year")}><ChevronLeft size={15} /></Button>
          <h2 className="min-w-[64px] text-center font-display text-lg tabular-nums">{year}</h2>
          <Button size="sm" variant="ghost" onClick={() => setYear(year + 1)} aria-label={t("Tahun seterusnya", "Next year")}><ChevronRight size={15} /></Button>
        </div>
        <p className="text-xs text-muted">{t("Seret merentas hari untuk buat rancangan. Klik bar untuk menyuntingnya.", "Drag across days to make a plan. Click a bar to edit it.")}</p>
      </div>
      <div className="overflow-x-auto">
        <div className="min-w-[820px]">
          {months.map((m) => {
            const last = Number(lastDay(m).slice(8)), { bars, lines } = monthBars(events, m);
            return (
              <div key={m} className="flex border-t border-line/60 py-1">
                <button type="button" onClick={() => onMonth(m)} className={`w-14 shrink-0 rounded-lg text-left text-xs font-medium hover:underline ${m === today.slice(0, 7) ? "text-accent" : ""}`}>{monthName(m, lang).slice(0, 3)}</button>
                <div className="relative grid flex-1 select-none grid-cols-[repeat(31,minmax(0,1fr))]" style={{ paddingBottom: Math.max(1, lines) * BAR }}>
                  {Array.from({ length: last }, (_, i) => {
                    const d = `${m}-${String(i + 1).padStart(2, "0")}`, dow = new Date(`${d}T00:00:00Z`).getUTCDay(), dots = [...new Map(onDay(marks, d).filter((e) => e.date === d).map((e) => [e.kind, e])).values()];
                    const picked = sel?.month === m && i + 1 >= Math.min(sel.a, sel.b) && i + 1 <= Math.max(sel.a, sel.b);
                    return (
                      <button key={d} type="button" title={[fmtDate(d), ...dots.map((e) => (lang === "en" ? e.en : e.bm))].join(" · ")} aria-label={fmtDate(d)}
                        onPointerDown={(e) => { if (e.button) return; e.currentTarget.releasePointerCapture?.(e.pointerId); if (e.pointerType === "mouse") setSel({ month: m, a: i + 1, b: i + 1 }); }}
                        onPointerEnter={() => setSel((s) => (s && s.month === m ? { ...s, b: i + 1 } : s))}
                        onClick={(e) => { if (e.nativeEvent.pointerType !== "mouse") onAdd(blankPlan(d)); }}
                        className={`relative h-7 border-l border-line/40 text-[10px] tabular-nums ${picked ? "bg-accent/25" : dow === 0 || dow === 6 ? "bg-surface-2/70" : ""} ${d === today ? "font-bold text-ink ring-1 ring-ink" : "text-muted"}`}>
                        {i + 1}<span className="absolute inset-x-0 bottom-0.5 flex justify-center gap-px">{dots.slice(0, 3).map((e) => <i key={e.kind} className={`h-1 w-1 rounded-full ${LOOK[e.kind].dot}`} />)}</span>
                      </button>
                    );
                  })}
                  {bars.map((b) => (
                    <button key={b.e.id} type="button" onClick={() => onOpen(b.e)} title={b.e.bm} style={{ left: `${((b.from - 1) / 31) * 100}%`, width: `${((b.to - b.from + 1) / 31) * 100}%`, top: 28 + b.line * BAR }}
                      className={`absolute h-[17px] truncate rounded-md px-1.5 text-left text-[11px] leading-[17px] ${b.e.goal ? "bg-accent text-accent-ink" : "bg-ink/15 text-ink"}`}>{b.e.bm}</button>
                  ))}
                </div>
              </div>
            );
          })}
        </div>
      </div>
      <div className="mt-3 flex flex-wrap gap-x-4 gap-y-1 text-xs text-muted">
        <span className="inline-flex items-center gap-1.5"><i className="h-2.5 w-5 rounded bg-accent" />{t("Kerja matlamat", "Goal work")}</span><span className="inline-flex items-center gap-1.5"><i className="h-2.5 w-5 rounded bg-ink/15" />{t("Rancangan lain", "Other plans")}</span>
        {[["tax", t("Cukai", "Tax")], ["invoice", t("Invois", "Invoice")], ["bill", t("Bil", "Bill")], ["task", t("Tugasan", "Task")], ["plan", t("Berulang", "Repeating")]].map(([k, w]) => <span key={k} className="inline-flex items-center gap-1.5"><i className={`h-2 w-2 rounded-full ${LOOK[k].dot}`} />{w}</span>)}
      </div>
    </Card>
  );
}
