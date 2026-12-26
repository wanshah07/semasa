import { Check, Landmark, Receipt, CreditCard, FolderClock, UserRound, ListTodo, CalendarDays, FileText, RefreshCw } from "lucide-react";
import { useLang } from "../../lib/i18n";
import { fmtDate, money } from "../../lib/billing";
import { KINDS } from "../../lib/planner";

/* One look for an event everywhere in the planner. The icon carries the kind and the colour only helps, so nothing is told by colour
   alone; red is kept for what is late. */
export const LOOK = {
  tax: { icon: Landmark, dot: "bg-danger", chip: "bg-danger/10" }, invoice: { icon: Receipt, dot: "bg-ok", chip: "bg-ok/10" }, bill: { icon: CreditCard, dot: "bg-warn", chip: "bg-warn/10" },
  project: { icon: FolderClock, dot: "bg-gold", chip: "bg-gold/10" }, crm: { icon: UserRound, dot: "bg-wait", chip: "bg-wait/10" }, task: { icon: ListTodo, dot: "bg-ink", chip: "bg-surface-2" },
  renewal: { icon: RefreshCw, dot: "bg-gold", chip: "bg-gold/10" },
  plan: { icon: CalendarDays, dot: "bg-accent", chip: "bg-accent/10" }, post: { icon: FileText, dot: "bg-ink/30", chip: "bg-surface-2" },
};
export const rm = (n, currency = "MYR") => money(n, { currency }).replace(/^MYR /, "RM ");

/** One event as a row. `onTick` only for Wan's own tasks and plans; pressing the row opens it where it lives. */
export function EventRow({ e, onOpen, onTick, withDate = false, busy = false }) {
  const { t, lang } = useLang();
  const L = lang === "en" ? 1 : 0, look = LOOK[e.kind], Icon = look.icon, done = e.state === "done", late = e.state === "late";
  const sub = [withDate || e.end ? (e.end ? `${fmtDate(e.date)} – ${fmtDate(e.end)}` : fmtDate(e.date)) : "", e.time, e.who, KINDS[e.kind][L], e.auto ? t("bayar auto", "pays itself") : "", e.expected ? t("jangkaan", "expected") : ""].filter(Boolean).join(" · ");
  return (
    <li className="flex items-center gap-2" data-event={e.kind}>
      {onTick && e.own && e.kind === "task" ? (
        <button type="button" disabled={busy} onClick={() => onTick(e)} aria-pressed={done} aria-label={t("Tanda siap: {n}", "Mark done: {n}", { n: e.bm })}
          className="grid h-11 w-9 shrink-0 place-items-center lg:h-8"><span className={`grid h-5 w-5 place-items-center rounded-md border ${done ? "border-ok bg-ok/15 text-ok" : "border-line"}`}>{done && <Check size={13} />}</span></button>
      ) : <span className={`grid h-8 w-9 shrink-0 place-items-center rounded-lg ${look.chip}`}><Icon size={15} aria-hidden="true" /></span>}
      <button type="button" onClick={() => onOpen(e)} className="min-w-0 flex-1 rounded-lg px-1.5 py-1.5 text-left hover:bg-surface-2/70">
        <span className={`block truncate text-sm ${done ? "text-muted line-through" : ""}`}>{L ? e.en : e.bm}</span>
        <span className={`block truncate text-xs ${late ? "text-danger" : "text-muted"}`}>{late ? `${t("Lewat", "Late")} · ` : ""}{sub}</span>
      </button>
      {e.amount ? <span className="shrink-0 text-xs tabular-nums">{rm(e.amount, e.currency)}</span> : null}
    </li>
  );
}

/** Three posts a day would drown the rest: they are one line, opened on Bank post. */
export function PostsLine({ posts, onOpen }) {
  const { t } = useLang();
  if (!posts.length) return null;
  return (
    <li className="flex items-center gap-2" data-event="posts">
      <span className="grid h-8 w-9 shrink-0 place-items-center rounded-lg bg-surface-2"><FileText size={15} aria-hidden="true" /></span>
      <button type="button" onClick={() => onOpen(posts[0])} className="min-w-0 flex-1 rounded-lg px-1.5 py-1.5 text-left hover:bg-surface-2/70">
        <span className="block text-sm">{t("{n} post", ["{n} post", "{n} posts"], { n: posts.length })}</span>
        <span className="block truncate text-xs text-muted">{posts.map((p) => p.time).filter(Boolean).join(" · ")}{posts.some((p) => p.status === "draft") ? ` · ${t("{n} belum diluluskan", "{n} not approved yet", { n: posts.filter((p) => p.status === "draft").length })}` : ""}</span>
      </button>
    </li>
  );
}
export function DayList({ events, onOpen, onTick, busy, empty }) {
  const posts = events.filter((e) => e.kind === "post"), rest = events.filter((e) => e.kind !== "post");
  if (!events.length) return <p className="py-3 text-sm text-muted">{empty}</p>;
  return <ul className="space-y-0.5">{rest.map((e) => <EventRow key={e.id} e={e} onOpen={onOpen} onTick={onTick} busy={busy} />)}<PostsLine posts={posts} onOpen={onOpen} /></ul>;
}
export function Bar({ pct, over = false, extra = 0, label }) {
  return (
    <div className="flex h-2 overflow-hidden rounded-pill bg-surface-2" role="img" aria-label={label}>
      <div className={over ? "bg-danger" : "bg-accent"} style={{ width: `${Math.min(100, Math.max(0, pct))}%` }} />
      {extra > 0 && !over && <div className="ml-0.5 bg-accent/30" style={{ width: `${Math.min(100 - Math.min(100, pct), extra)}%` }} />}
    </div>
  );
}
