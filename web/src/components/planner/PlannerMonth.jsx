import { useMemo, useState } from "react";
import { ChevronLeft, ChevronRight, Plus } from "lucide-react";
import { useLang } from "../../lib/i18n";
import { fmtDate } from "../../lib/billing";
import { KINDS, addMonths, blankPlan, monthGrid, monthOf, onDay } from "../../lib/planner";
import { monthName } from "../../lib/plannerReport";
import Button from "../ui/Button";
import Card from "../ui/Card";
import { DayList, LOOK } from "./bits";

const DOW = { bm: ["Isn", "Sel", "Rab", "Kha", "Jum", "Sab", "Ahd"], en: ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"] };
const TYPE = "application/x-semasa-plan";

/** The month. Wan's own plans that do not repeat can be dragged to another day; everything else keeps the date it has where it lives. */
export default function PlannerMonth({ events, today, month, setMonth, kinds, setKinds, onOpen, onTick, onAdd, onMove, busy }) {
  const { t, lang } = useLang();
  const L = lang === "en" ? 1 : 0;
  const [day, setDay] = useState(today);
  const [over, setOver] = useState("");
  const shown = useMemo(() => events.filter((e) => kinds.includes(e.kind)), [events, kinds]);
  const weeks = useMemo(() => monthGrid(month), [month]);
  const step = (n) => { const m = monthOf(addMonths(`${month}-01`, n)); setMonth(m); setDay(m === monthOf(today) ? today : `${m}-01`); };
  const toggle = (k) => setKinds(kinds.includes(k) ? kinds.filter((x) => x !== k) : [...kinds, k]);
  return (
    <div className="grid grid-cols-1 items-start gap-4 lg:grid-cols-[minmax(0,1fr)_320px]">
      <Card className="p-3 sm:p-4" data-planner-month={month}>
        <div className="mb-3 flex flex-wrap items-center justify-between gap-2">
          <div className="flex items-center gap-1">
            <Button size="sm" variant="ghost" onClick={() => step(-1)} aria-label={t("Bulan sebelum", "Previous month")}><ChevronLeft size={15} /></Button>
            <h2 className="min-w-[150px] text-center font-display text-lg">{monthName(month, lang)}</h2>
            <Button size="sm" variant="ghost" onClick={() => step(1)} aria-label={t("Bulan seterusnya", "Next month")}><ChevronRight size={15} /></Button>
          </div>
          {month !== monthOf(today) && <Button size="sm" variant="ghost" onClick={() => { setMonth(monthOf(today)); setDay(today); }}>{t("Bulan ini", "This month")}</Button>}
        </div>
        <div className="mb-3 flex flex-wrap gap-1.5" role="group" aria-label={t("Jenis yang ditunjuk", "Kinds shown")}>
          {Object.keys(KINDS).map((k) => (
            <button key={k} type="button" aria-pressed={kinds.includes(k)} onClick={() => toggle(k)} className={`inline-flex min-h-[36px] items-center gap-1.5 rounded-pill border px-2.5 text-xs lg:min-h-[28px] ${kinds.includes(k) ? "border-line bg-surface" : "border-transparent text-muted line-through"}`}>
              <span className={`h-2 w-2 rounded-full ${LOOK[k].dot}`} aria-hidden="true" />{KINDS[k][L]}</button>
          ))}
        </div>
        <div className="grid grid-cols-7 gap-1 text-center text-xs text-muted">{DOW[L ? "en" : "bm"].map((d) => <div key={d} className="py-1">{d}</div>)}</div>
        <div className="grid grid-cols-7 gap-1">
          {weeks.flat().map(({ date, inMonth }) => {
            const list = onDay(shown, date), rest = list.filter((e) => e.kind !== "post"), posts = list.length - rest.length;
            return (
              <div key={date} data-day={date} className={`group relative min-h-[52px] rounded-lg border text-left lg:min-h-[104px] ${over === date ? "border-accent bg-accent/10" : day === date ? "border-ink/50" : "border-line/70"} ${inMonth ? "" : "opacity-45"}`}
                onDragOver={(e) => { if ([...e.dataTransfer.types].includes(TYPE)) { e.preventDefault(); setOver(date); } }} onDragLeave={() => setOver("")}
                onDrop={(e) => { const id = e.dataTransfer.getData(TYPE); setOver(""); if (id) { e.preventDefault(); onMove(id, date); } }}>
                <button type="button" onClick={() => setDay(date)} aria-label={`${fmtDate(date)}: ${t("{n} perkara", ["{n} item", "{n} items"], { n: list.length })}`} aria-pressed={day === date} className="absolute inset-0 rounded-lg" />
                <div className="pointer-events-none relative p-1">
                  <span className={`inline-grid h-6 min-w-6 place-items-center rounded-full px-1 text-xs tabular-nums ${date === today ? "bg-ink text-bg" : ""}`}>{Number(date.slice(8))}</span>
                  <div className="mt-0.5 flex flex-wrap gap-0.5 lg:hidden">{rest.slice(0, 5).map((e) => <span key={e.id} className={`h-1.5 w-1.5 rounded-full ${LOOK[e.kind].dot}`} />)}{posts > 0 && <span className={`h-1.5 w-1.5 rounded-full ${LOOK.post.dot}`} />}</div>
                  <div className="mt-0.5 hidden space-y-0.5 lg:block">
                    {rest.slice(0, 3).map((e) => {
                      const mine = e.own && !e.repeats;
                      return <span key={e.id} draggable={mine} onDragStart={(ev) => { ev.dataTransfer.setData(TYPE, e.ref); ev.dataTransfer.effectAllowed = "move"; }} onClick={() => setDay(date)}
                        className={`block truncate rounded px-1.5 py-0.5 text-[11px] leading-4 ${LOOK[e.kind].chip} ${mine ? "pointer-events-auto cursor-grab" : ""} ${e.state === "done" ? "text-muted line-through" : e.state === "late" ? "text-danger" : ""}`} title={L ? e.en : e.bm}>{L ? e.en : e.bm}</span>;
                    })}
                    {(rest.length > 3 || posts > 0) && <span className="block truncate px-1.5 text-[11px] text-muted">{[rest.length > 3 ? `+${rest.length - 3}` : "", posts ? t("{n} post", ["{n} post", "{n} posts"], { n: posts }) : ""].filter(Boolean).join(" · ")}</span>}
                  </div>
                </div>
              </div>
            );
          })}
        </div>
      </Card>
      <Card className="p-4 lg:sticky lg:top-20" data-planner-day={day}>
        <div className="mb-2 flex items-center justify-between gap-2"><h2 className="font-display text-lg">{fmtDate(day)}</h2><Button size="sm" onClick={() => onAdd(blankPlan(day))}><Plus size={13} /> {t("Tambah", "Add")}</Button></div>
        <DayList events={onDay(shown, day)} onOpen={onOpen} onTick={onTick} busy={busy} empty={t("Tiada apa-apa pada hari ini.", "Nothing on this day.")} />
        <p className="mt-3 hidden text-xs text-muted lg:block">{t("Seret rancangan sendiri ke hari lain untuk memindahkannya.", "Drag your own plan to another day to move it.")}</p>
      </Card>
    </div>
  );
}
