import { useEffect, useMemo, useState } from "react";
import { CalendarPlus, ChevronLeft, ChevronRight, GripVertical, X } from "lucide-react";
import { useLang } from "../lib/i18n";
import { dayNames } from "../lib/brand";
import { domainShort } from "../lib/domainWords";
import { headline, standing } from "../lib/today";
import { approveBy } from "../lib/postReview";
import { addDays, canResend, coverage, moveCheck, myt, refOf } from "../lib/slots";
import Mark, { MARKS } from "./PostMark";

/* The schedule, one week at a time with every post's title in its slot (Wan, 24 Dec 2026: "build both A"). It was four weeks of small
   tiles that said a slot was filled and not with what (3 Oct 2026), and a 21-day list under it. From lg up: seven day columns, a row a
   slot. Below that: the seven days as buttons and the chosen day as a list. ws.regulab and LinkedIn each have their own (`only`).

   A draft or approved post can be MOVED (Wan, 3 Oct 2026: "allow us to drag and drop the post to dedicated time"): drag its
   card onto an empty slot of the same lane, or press the grip, then an empty slot; the week can be changed in between (a touch screen
   has no drag, and Esc cancels). A post already scheduled in Buffer or posted is locked, because Buffer holds its time. A slot that is
   taken, past, off the stream's days or not one of its slots refuses the drop and says why; the database refuses the same moves
   (supabase/026), so a second tab cannot slip one through. */

const WEEK = 7;
const MIN_WEEK = -4, MAX_WEEK = 8;                         // as far as a post is ever placed ahead (nextFreeSlot: 60 days)
const URGENT_DAYS = 3;                                    // an empty slot this close is a red flag; further out it is only room
const MONTHS = { bm: ["Jan", "Feb", "Mac", "Apr", "Mei", "Jun", "Jul", "Ogo", "Sep", "Okt", "Nov", "Dis"], en: ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"] };
const DAY3 = { bm: ["Ahd", "Isn", "Sel", "Rab", "Kha", "Jum", "Sab"], en: ["Sun", "Mon", "Tue", "Wed", "Thu", "Fri", "Sat"] };
const LANES = { regulab: "ws.regulab", linkedin: "LinkedIn" };
const LEGEND = ["posted", "scheduled", "approved", "draft"];
const MOVABLE = ["draft", "approved"];
const TINT = {
  posted: "border-line bg-transparent text-muted", scheduled: "border-line bg-surface", approved: "border-ok/40 bg-ok/10", draft: "border-warn/50 bg-warn/10",
  failed: "border-danger/50 bg-danger/5", missed: "border-danger/50 bg-danger/5",
};

/** The slot rows of a week: the slots each of its days posts on, and any other time a post was given that week. */
const rowsOf = (days) => [...new Set([...days.flatMap((d) => d.cells.map((c) => c.slot)), ...days.flatMap((d) => d.extra.map((p) => p.slot))])].sort();
const postsAt = (d, slot) => [...(d.cells.find((c) => c.slot === slot)?.posts || []), ...d.extra.filter((p) => p.slot === slot)];
const filledOf = (d) => d.cells.filter((c) => c.posts.length).length;

function Lane({ stream, days, brand, onOpen, onNewIdea, canMove, drag, dragPost, startDrag, endDrag, pick, onDropHere, posts, filter, at, setAt, titled }) {
  const { t, lang } = useLang();
  const rows = rowsOf(days);
  const names = dayNames();
  const dragHere = dragPost && (dragPost.stream || "regulab") === stream;       // only a post of THIS stream may land in this lane
  const accepts = (e) => canMove && Array.from(e.dataTransfer.types || []).includes(`application/x-semasa-${stream}`);
  const picking = !!(dragHere && drag.how === "pick");
  const domains = (d) => (d.posting ? (d.domains || []).map((x) => domainShort(x, lang)).join(", ") : t("rehat", "off"));
  const dayLabel = (d) => (d.today ? t("Hari ini", "Today") : names[d.dow]);
  const newIdea = (d, slot) => onNewIdea({ stream, date: d.date, slot, domain: (d.domains || [])[0] || "" });

  function grip(p) {
    if (!canMove || !(MOVABLE.includes(p.status) || canResend(p))) return null;
    const mine = drag && drag.id === p.id;
    return (
      <button type="button" onClick={() => pick(p)} aria-pressed={!!mine} title={t("Pindah: pilih, kemudian klik slot kosong", "Move: pick it, then click an empty slot")}
        aria-label={t("Pindah post ini: pilih, kemudian klik slot kosong", "Move this post: pick it, then click an empty slot")}
        className={`grid shrink-0 place-items-center rounded-lg text-muted hover:bg-ink/10 hover:text-ink max-lg:h-11 max-lg:w-8 lg:-mr-1 lg:h-6 lg:w-5 lg:opacity-0 lg:focus-visible:opacity-100 lg:group-hover:opacity-100 lg:[@media(hover:none)]:opacity-100 ${mine ? "!opacity-100 bg-ink/10" : ""}`}>
        <GripVertical size={14} aria-hidden="true" /></button>
    );
  }
  const dimmed = (state) => (filter === "all" || (filter === "draft" ? ["draft", "missed"].includes(state) : state === "empty") ? "" : "opacity-30");
  const dropOn = (d, slot) => ({
    onDragOver: (e) => { if (accepts(e)) { e.preventDefault(); e.dataTransfer.dropEffect = "move"; } },
    onDrop: (e) => { if (accepts(e)) { e.preventDefault(); onDropHere(d.date, slot, e.dataTransfer.getData("text/plain")); } },
  });
  /** What an empty slot is: room to write for, a place the post in hand may land, or nothing (it has passed, or is not a slot of this day). */
  function emptyOf(d, i, slot) {
    const c = d.cells.find((x) => x.slot === slot);
    if (!c?.gap) return null;
    const live = !!(dragHere && moveCheck({ post: dragPost, date: d.date, slot, posts, brand }).ok);
    return { live, urgent: d.ahead >= 0 && d.ahead < URGENT_DAYS, act: () => (picking ? onDropHere(d.date, slot) : newIdea(d, slot)),
      words: live ? t("Letak di sini", "Drop here") : t("Tulis idea", "Write an idea"),
      say: `${dayLabel(d)} ${d.date.slice(8)}/${d.date.slice(5, 7)} ${slot}: ${live ? t("pindahkan post ke sini", "move the post here") : t("kosong, tulis idea untuk slot ini", "empty, write an idea for this slot")}` };
  }
  const emptyTone = (e) => (e.live ? "border-accent bg-accent/15 font-semibold text-accent ring-2 ring-accent/50" : e.urgent ? "border-danger/60 text-danger hover:bg-danger/5" : "border-line text-muted hover:border-accent hover:text-accent");
  const sayPost = (p, d, slot, clash) => `${dayLabel(d)} ${d.date.slice(8)}/${d.date.slice(5, 7)} ${slot} · ${lang === "en" ? MARKS[standing(p)]?.[3] : MARKS[standing(p)]?.[2]} · ${headline(p) || refOf(p, brand)}${clash ? ` · ${t("dua post satu slot", "two posts on one slot")}` : ""}`;
  /** "Draf, luluskan sebelum 06:20", with the day when the run is not on the slot's own. */
  const deadline = (p) => {
    const by = myt(approveBy(p.date, p.slot)), today = myt().date;
    const day = by.date === today ? t("hari ini", "today") : by.date === addDays(today, 1) ? t("esok", "tomorrow") : `${by.date.slice(8)}/${by.date.slice(5, 7)}`;
    return t("Draf, luluskan sebelum {s}, {d}", "Draft, approve before {s}, {d}", { s: by.time, d: day });
  };
  const chosen = days[Math.min(at, days.length - 1)];

  return (
    <section aria-label={LANES[stream]} data-schedule-lane={stream}>
      {titled && <h2 className="mb-2 font-sans text-base font-semibold">{LANES[stream]}</h2>}

      {/* lg and up: the week as a grid */}
      <div className="hidden grid-cols-[48px_repeat(7,minmax(0,1fr))] gap-1.5 lg:grid" data-week-grid>
        <span />
        {days.map((d) => (
          <div key={d.date} className={`rounded-tile px-2.5 pb-1.5 pt-2 text-[13px] ${d.today ? "bg-[#0F766E]/15" : ""}`} aria-current={d.today ? "date" : undefined}>
            <b className="block truncate font-semibold tabular-nums">{dayLabel(d)} {d.date.slice(8)}/{d.date.slice(5, 7)}</b>
            <span className="block truncate text-xs tabular-nums text-muted" title={domains(d)}>{d.posting && `${filledOf(d)}/${d.cells.length}`}{d.posting && domains(d) ? " · " : ""}{domains(d)}</span>
          </div>
        ))}
        {rows.map((slot) => (
          <div key={slot} className="contents">
            <span className="pt-2.5 text-right text-xs tabular-nums text-muted">{slot}</span>
            {days.map((d, i) => {
              const here = postsAt(d, slot);
              const e = here.length ? null : emptyOf(d, i, slot);
              return (
                <div key={d.date} className="flex min-w-0 flex-col gap-1" {...dropOn(d, slot)}>
                  {here.map((p) => {
                    const s = standing(p);
                    const movable = canMove && (MOVABLE.includes(p.status) || canResend(p));
                    return (
                      <div key={p.id} draggable={movable} onDragStart={movable ? (ev) => startDrag(ev, p) : undefined} onDragEnd={movable ? endDrag : undefined} data-cell={s}
                        className={`group flex min-h-[46px] flex-1 items-start rounded-xl border px-2 py-1.5 text-xs transition-opacity ${TINT[s] || TINT.draft} ${here.length > 1 ? "ring-2 ring-danger" : ""} ${
                          drag && drag.id === p.id ? "opacity-40" : dimmed(s)} ${movable ? "cursor-grab active:cursor-grabbing" : "hover:border-accent/60"}`}>
                        <button type="button" onClick={() => onOpen(p.id)} title={headline(p)} aria-label={sayPost(p, d, slot, here.length > 1)} className="flex min-w-0 flex-1 cursor-pointer items-start gap-1.5 self-stretch text-left leading-[1.35]">
                          <Mark state={s} size={14} className="mt-px" />
                          <span className="line-clamp-2 min-w-0 [overflow-wrap:anywhere]">{headline(p) || t("(tiada cangkuk)", "(no hook)")}</span>
                        </button>
                        {grip(p)}
                      </div>
                    );
                  })}
                  {e && (
                    <button type="button" onClick={e.act} aria-label={e.say} data-cell="empty" className={`flex min-h-[46px] flex-1 items-center justify-center gap-1.5 rounded-xl border border-dashed px-2 text-xs transition-opacity ${emptyTone(e)} ${e.live ? "" : dimmed("empty")}`}>
                      <CalendarPlus size={14} aria-hidden="true" className="shrink-0" /> {e.words}</button>
                  )}
                </div>
              );
            })}
          </div>
        ))}
      </div>

      {/* below lg: the days as buttons, the chosen day as a list */}
      <div className="lg:hidden" data-week-days>
        <div className="grid grid-cols-7 gap-1" role="group" aria-label={t("Hari", "Day")}>
          {days.map((d, i) => {
            const on = d.date === chosen.date;
            const hole = d.cells.some((c) => c.gap) && d.ahead >= 0 && d.ahead < URGENT_DAYS;
            return (
              <button key={d.date} type="button" onClick={() => setAt(i)} aria-pressed={on} data-day={d.date}
                aria-label={`${dayLabel(d)} ${d.date.slice(8)}/${d.date.slice(5, 7)}: ${t("{f} daripada {n} slot terisi", "{f} of {n} slots filled", { f: filledOf(d), n: d.cells.length })}`}
                className={`min-h-[62px] rounded-tile py-1 text-xs font-medium ${on ? "bg-[#0F766E] text-white" : "bg-surface-2 text-muted"}`}>
                {DAY3[lang === "en" ? "en" : "bm"][d.dow]}<b className={`block text-base font-semibold tabular-nums ${on ? "" : "text-ink"}`}>{Number(d.date.slice(8))}</b>
                <span className={`tabular-nums ${hole && !on ? "text-danger" : ""}`}>{d.posting ? `${filledOf(d)}/${d.cells.length}` : "–"}</span>
              </button>
            );
          })}
        </div>
        <div className="semasa-card mt-3.5 overflow-hidden rounded-card border border-line/80 bg-surface pt-3.5 shadow-card">
          <div className="px-3.5 pb-3">
            <h3 className="font-sans text-[17px] font-semibold">{dayLabel(chosen)}, {chosen.date.slice(8)}/{chosen.date.slice(5, 7)}</h3>
            <p className="text-[13px] tabular-nums text-muted">{chosen.posting ? t("{f}/{n} slot terisi", "{f}/{n} slots filled", { f: filledOf(chosen), n: chosen.cells.length }) : ""}{chosen.posting && domains(chosen) ? " · " : ""}{domains(chosen)}</p>
          </div>
          <ol>
            {rows.flatMap((slot) => {
              const here = postsAt(chosen, slot);
              const e = here.length ? null : emptyOf(chosen, days.indexOf(chosen), slot);
              if (e) return [(
                <li key={slot} className="border-t border-line px-3.5">
                  <button type="button" onClick={e.act} aria-label={e.say} data-cell="empty" className={`grid min-h-[60px] w-full grid-cols-[42px_minmax(0,1fr)_20px] items-center gap-2.5 text-left text-[13px] font-semibold ${e.live ? "text-accent" : e.urgent ? "text-danger" : "text-muted"}`}>
                    <span className="font-normal tabular-nums text-muted">{slot}</span>{e.live ? e.words : t("Kosong: tulis idea", "Empty: write an idea")}<CalendarPlus size={18} aria-hidden="true" /></button></li>
              )];
              return here.map((p) => {
                const s = standing(p);
                return (
                  <li key={p.id} className={`flex items-center gap-1 border-t border-line px-3.5 ${drag && drag.id === p.id ? "opacity-40" : ""}`} data-cell={s}>
                    <button type="button" onClick={() => onOpen(p.id)} aria-label={sayPost(p, chosen, slot, here.length > 1)} className="grid min-h-[60px] min-w-0 flex-1 grid-cols-[42px_minmax(0,1fr)_20px] items-center gap-2.5 py-2 text-left text-[13px]">
                      <span className="tabular-nums text-muted">{slot}</span>
                      <span className={`min-w-0 leading-snug [overflow-wrap:anywhere] ${s === "posted" ? "text-muted" : "font-medium"}`}>{headline(p) || t("(tiada cangkuk)", "(no hook)")}
                        {here.length > 1 && <span className="block text-xs text-danger">{t("dua post satu slot", "two posts on one slot")}</span>}
                        {s === "draft" && <span className="block text-xs text-warn">{deadline(p)}</span>}
                        {["failed", "missed"].includes(s) && <span className="block text-xs text-danger">{lang === "en" ? MARKS[s][3] : MARKS[s][2]}</span>}</span>
                      <Mark state={s} size={18} />
                    </button>
                    {grip(p)}
                  </li>
                );
              });
            })}
            {!rows.some((slot) => postsAt(chosen, slot).length || emptyOf(chosen, days.indexOf(chosen), slot)) && <li className="border-t border-line px-3.5 py-4 text-[13px] text-muted">{t("Tiada post pada hari ini.", "No posts on this day.")}</li>}
          </ol>
        </div>
      </div>
    </section>
  );
}

/** Both streams, each in its own lane, or the one lane named by `only` (the ws.regulab and LinkedIn pages each show their own).
    `onMove(post, date, slot)` moves a post (it explains a refusal itself); without it the week is read-only. `menu` is drawn at the end
    of the week's bar. */
export default function ScheduleMap({ posts, brand, onOpen, onNewIdea, onMove, only = "", menu = null }) {
  const { t, lang } = useLang();
  const [week, setWeek] = useState(0);
  const [at, setAt] = useState(0);                                  // the day shown below lg, counted from the week's first
  const [filter, setFilter] = useState("all");
  const [drag, setDrag] = useState(null);                           // {id, how: "drag" | "pick"}: the post in hand
  const dragPost = drag ? posts.find((p) => p.id === drag.id) || null : null;
  const stop = () => setDrag(null);
  useEffect(() => {
    if (!drag) return undefined;
    const onKey = (e) => { if (e.key === "Escape") setDrag(null); };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [drag]);
  useEffect(() => { if (drag && !dragPost) setDrag(null); }, [drag, dragPost]);     // the post went away (a refresh, another tab)

  const daysOf = useMemo(() => Object.fromEntries(Object.keys(LANES).map((stream) => [stream,
    coverage({ posts, brand, stream, days: WEEK, from: week * WEEK }).map((d, i) => ({ ...d, ahead: week * WEEK + i, today: week === 0 && i === 0 }))])), [posts, brand, week]);
  const seen = Object.keys(LANES).filter((s) => !only || s === only).flatMap((s) => daysOf[s]);
  const drafts = seen.reduce((n, d) => n + [...d.cells.flatMap((c) => c.posts), ...d.extra].filter((p) => p.status === "draft").length, 0);
  const empty = seen.reduce((n, d) => n + d.cells.filter((c) => c.gap).length, 0);
  const [first, last] = [seen[0].date, seen[WEEK - 1].date];
  const mon = (iso) => MONTHS[lang === "en" ? "en" : "bm"][Number(iso.slice(5, 7)) - 1];
  const span = `${Number(first.slice(8))}${first.slice(5, 7) === last.slice(5, 7) ? "" : ` ${mon(first)}`} ${t("hingga", "to")} ${Number(last.slice(8))} ${mon(last)}`;
  const turn = (n) => { setWeek((w) => Math.min(MAX_WEEK, Math.max(MIN_WEEK, n === 0 ? 0 : w + n))); setAt(0); };

  const canMove = typeof onMove === "function";
  const startDrag = (e, p) => {
    e.dataTransfer.setData("text/plain", p.id);
    e.dataTransfer.setData(`application/x-semasa-${p.stream || "regulab"}`, "1");
    e.dataTransfer.effectAllowed = "move";
    window.setTimeout(() => setDrag({ id: p.id, how: "drag" }), 0);   // after the browser has taken its drag image
  };
  const pick = (p) => setDrag((cur) => (cur && cur.id === p.id ? null : { id: p.id, how: "pick" }));
  const dropHere = async (date, slot, idFromEvent) => {
    const post = (idFromEvent && posts.find((p) => p.id === idFromEvent)) || dragPost;
    setDrag(null);
    if (post && canMove) await onMove(post, date, slot);
  };
  const lane = (stream) => (
    <Lane stream={stream} days={daysOf[stream]} posts={posts} brand={brand} onOpen={onOpen} onNewIdea={onNewIdea} canMove={canMove} drag={drag} dragPost={dragPost}
      startDrag={startDrag} endDrag={stop} pick={pick} onDropHere={dropHere} filter={filter} at={at} setAt={setAt} titled={!only} />
  );
  const round = "grid h-11 w-11 shrink-0 place-items-center rounded-full border border-line bg-surface text-ink hover:bg-surface-2 disabled:opacity-40 lg:h-10 lg:w-10";
  return (
    <div className="space-y-3">
      <div className="flex items-center gap-2" data-week-bar>
        <button type="button" className={round} disabled={week <= MIN_WEEK} onClick={() => turn(-1)} aria-label={t("Minggu sebelumnya", "Previous week")}><ChevronLeft size={16} aria-hidden="true" /></button>
        <button type="button" className={round} disabled={week >= MAX_WEEK} onClick={() => turn(1)} aria-label={t("Minggu seterusnya", "Next week")}><ChevronRight size={16} aria-hidden="true" /></button>
        <h2 className="min-w-0 flex-1 px-1 font-sans text-base font-semibold tabular-nums sm:flex-none sm:px-2 sm:text-lg" aria-live="polite">{span}</h2>
        {week !== 0 && <button type="button" onClick={() => turn(0)} className="inline-flex min-h-[44px] shrink-0 items-center rounded-pill border border-line bg-surface px-3.5 text-sm font-medium hover:bg-surface-2 lg:min-h-[40px]">{t("Hari ini", "Today")}</button>}
        <div className="ml-auto hidden gap-1.5 lg:flex" role="group" aria-label={t("Tonjolkan", "Highlight")}>
          {[["all", t("Semua", "All")], ["draft", `${t("Draf", "Drafts")} · ${drafts}`], ["empty", `${t("Kosong", "Empty")} · ${empty}`]].map(([k, l]) => (
            <button key={k} type="button" aria-pressed={filter === k} onClick={() => setFilter(k)} className={`min-h-[36px] rounded-pill px-3.5 text-[13px] font-medium tabular-nums ${filter === k ? "bg-ink text-bg" : "bg-surface-2 text-muted hover:text-ink"}`}>{l}</button>
          ))}
        </div>
        {menu}
      </div>
      {/* fixed, never in the page's flow: a banner that pushed the week down would move the target from under the pointer */}
      {drag && dragPost && (
        <div role="status" className="fixed inset-x-3 bottom-[calc(4.5rem+env(safe-area-inset-bottom))] z-40 mx-auto flex max-w-3xl flex-wrap items-center gap-2 rounded-tile border border-accent/60 bg-surface px-3 py-2 text-[13px] shadow-lift lg:bottom-3">
          <span className="min-w-0 flex-1">
            {t("Memindahkan", "Moving")} <b>{headline(dragPost).slice(0, 70) || refOf(dragPost, brand)}</b>.{" "}
            {t("Pilih slot kosong. Untuk minggu lain, guna anak panah di atas.", "Choose an empty slot. For another week, use the arrows at the top.")}
            {dragPost.status === "approved" && ` ${t("Selepas dipindah ia kembali ke draf: luluskan semula.", "After the move it goes back to draft: approve it again.")}`}
            {canResend(dragPost) && ` ${t("Hanya saluran yang gagal dihantar semula.", "Only the failed channels are sent again.")}`}
          </span>
          <button type="button" onClick={stop} className="inline-flex min-h-[44px] items-center gap-1 rounded-pill border border-line bg-surface px-3 hover:border-accent lg:min-h-[32px]">
            <X size={13} aria-hidden="true" /> {t("Batal", "Cancel")}</button>
        </div>
      )}
      {only !== "linkedin" && lane("regulab")}
      {only !== "regulab" && lane("linkedin")}
      <p className="flex flex-wrap gap-x-4 gap-y-1 text-xs text-muted" aria-label={t("Petunjuk", "Legend")}>
        {LEGEND.map((k) => <span key={k} className="inline-flex items-center gap-1.5"><Mark state={k} size={14} /> {lang === "en" ? MARKS[k][3] : MARKS[k][2]}</span>)}
        <span className="inline-flex items-center gap-1.5"><CalendarPlus size={14} aria-hidden="true" /> {t("kosong (merah: dalam 3 hari)", "empty (red: within 3 days)")}</span>
      </p>
    </div>
  );
}
