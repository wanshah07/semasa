/* Perancang (Wan, 26 Dec 2026: "Build stages 1 and 2"): what the page needs on top of the shared calendar. The events themselves, the
   phone calendar and the Telegram report are ONE file, supabase/functions/semasa-calendar/planner.js, re-exported here. */
import { addDays, addMonths, daysBetween } from "../../../supabase/functions/semasa-calendar/planner.js";
export * from "../../../supabase/functions/semasa-calendar/planner.js";

export const AREAS = { work: ["Kerja", "Work"], personal: ["Peribadi", "Personal"], family: ["Keluarga", "Family"], health: ["Kesihatan", "Health"] };
export const REPEATS = { "": ["Tidak berulang", "Once"], weekly: ["Setiap minggu", "Every week"], monthly: ["Setiap bulan", "Every month"], yearly: ["Setiap tahun", "Every year"] };

export const monthOf = (iso) => iso.slice(0, 7);
export const lastDay = (month) => addDays(addMonths(`${month}-01`, 1), -1);
/** The weeks a month is drawn in, Monday first, each day { date, inMonth }. */
export function monthGrid(month) {
  const first = `${month}-01`, last = lastDay(month);
  const dow = (new Date(`${first}T00:00:00Z`).getUTCDay() + 6) % 7;
  const start = addDays(first, -dow), weeks = [];
  for (let d = start; d <= last; d = addDays(d, 7)) weeks.push(Array.from({ length: 7 }, (_, i) => { const x = addDays(d, i); return { date: x, inMonth: monthOf(x) === month }; }));
  return weeks;
}

/** The bars of one month of the year view: Wan's plans, cut at the month's edges and put on as few lines as they need. */
export function monthBars(events, month) {
  const first = `${month}-01`, last = lastDay(month), lines = [];
  const bars = events.filter((e) => e.kind === "plan" && !(e.repeats && !e.end) && e.date <= last && (e.end || e.date) >= first)
    .map((e) => ({ e, from: Number((e.date < first ? first : e.date).slice(8)), to: Number(((e.end || e.date) > last ? last : e.end || e.date).slice(8)) }))
    .sort((a, b) => a.from - b.from || b.to - a.to);
  for (const b of bars) {
    let line = lines.findIndex((end) => end < b.from);
    if (line < 0) { line = lines.length; lines.push(0); }
    lines[line] = b.to; b.line = line;
  }
  return { bars, lines: lines.length };
}

export const blankPlan = (date = "", over = {}) => ({ kind: "plan", title: "", start_date: date, end_date: "", at_time: "", repeat: "", area: "work", is_goal: false, is_private: false, remind: false, done_on: [], notes: "", ...over });
/** What is wrong with the form: [] when it can be saved. */
export function validatePlan(f, t = (bm) => bm) {
  const bad = [];
  if (!String(f.title || "").trim()) bad.push(t("tajuk", "a title"));
  if (f.kind !== "task" && !f.start_date) bad.push(t("tarikh mula", "a start date"));
  if (f.end_date && (!f.start_date || f.end_date < f.start_date)) bad.push(t("tarikh tamat selepas tarikh mula", "an end date after the start"));
  if (f.repeat && !f.start_date) bad.push(t("tarikh mula untuk yang berulang", "a start date for a repeating one"));
  if (f.remind && (!f.start_date || !f.at_time)) bad.push(t("tarikh dan masa untuk peringatan", "a date and an hour for the reminder"));
  return bad;
}
export const planRow = (f) => ({
  kind: f.kind === "task" ? "task" : "plan", title: String(f.title).trim().slice(0, 200), start_date: f.start_date || null, end_date: f.end_date && f.end_date !== f.start_date ? f.end_date : null, at_time: f.at_time || "",
  repeat: f.repeat || "", area: f.area || "work", is_goal: f.kind !== "task" && Boolean(f.is_goal), is_private: Boolean(f.is_private), notes: f.notes || "",
  // the bot sends a reminder once a day at most: a changed hour or day may ring again (backend/semasa/telegram_money.py ping)
  ...("remind" in f ? { remind: f.kind === "task" && Boolean(f.remind), reminded_on: null } : {}),
});
/** A plan carried to another day keeps its length. */
export function movedPlan(plan, toDate) {
  const span = plan.end_date ? daysBetween(plan.start_date, plan.end_date) : 0;
  return { start_date: toDate, end_date: span ? addDays(toDate, span) : null };
}
/** done_on after a tick on `date`: ticking twice takes the tick off again. A task with no date is ticked on `today`. */
export function ticked(plan, date, today) {
  const done = plan.done_on || [];
  if (!plan.start_date) return done.length ? [] : [today];
  return done.includes(date) ? done.filter((d) => d !== date) : [...done, date].sort();
}

/* The phone calendar link */
export function newToken(random = (n) => crypto.getRandomValues(new Uint8Array(n))) { return [...random(24)].map((b) => b.toString(16).padStart(2, "0")).join(""); }
export const feedUrl = (base, token) => `${String(base || "").replace(/\/+$/, "")}/functions/v1/semasa-calendar/${token}.ics`;
export const webcal = (url) => url.replace(/^https?:/, "webcal:");
