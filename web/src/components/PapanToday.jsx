import { useEffect, useMemo, useState } from "react";
import { AlertTriangle, ArrowRight, CalendarPlus, Check, Radio } from "lucide-react";
import { useLang } from "../lib/i18n";
import { fmtDate } from "../lib/billing";
import { dayNames } from "../lib/brand";
import { domainName } from "../lib/domainWords";
import { approvalLine, attention, dueFirst, headline, leftWords, todayRows } from "../lib/today";
import { addDays, dowOf, myt } from "../lib/slots";
import { isUnsplash } from "./Unsplash";
import Button from "./ui/Button";
import Card from "./ui/Card";
import SmallImg from "./SmallImg";
import Mark from "./PostMark";

/* The day's work, at the top of Papan (Wan, 24 Dec 2026: "build both A"): the drafts that miss their slot if nobody approves them, what
   needs a look, and today's slots. Nothing is approved or written here: every button opens the page that does it. */
const SOON_MS = 12 * 3600_000;
const PLAT = { facebook: "Facebook", instagram: "Instagram", threads: "Threads", linkedin: "LinkedIn", tiktok: "TikTok" };
const LINE = { ok: [Check, "text-ok"], note: [AlertTriangle, "text-warn"], stop: [AlertTriangle, "text-danger"] };

export default function PapanToday({ posts, media, brand, settings, go, openPosts }) {
  const { t, lang } = useLang();
  const [now, setNow] = useState(Date.now());
  useEffect(() => { const id = window.setInterval(() => setNow(Date.now()), 60_000); return () => window.clearInterval(id); }, []);
  const rows = posts.rows;
  const pics = media?.rows;
  const byId = useMemo(() => Object.fromEntries((pics || []).map((m) => [m.id, m])), [pics]);
  const due = useMemo(() => dueFirst(rows.filter((p) => p.status === "draft"), now), [rows, now]);
  const lines = useMemo(() => Object.fromEntries(due.groups.flatMap((g) => g.posts).map((p) => [p.id,
    approvalLine({ post: p, posts: rows, byId, mediaRows: pics || [], brand, indoExtra: settings?.bahasa?.indo, t, isSearch: isUnsplash, now })])),
  [due, rows, byId, pics, brand, settings?.bahasa?.indo, t, now]);
  const day = useMemo(() => todayRows({ posts: rows, brand, now }), [rows, brand, now]);
  const look = useMemo(() => attention({ posts: rows, brand, lights: settings?.source_lights, now }), [rows, brand, settings?.source_lights, now]);
  const streamOf = (p) => p?.stream || "regulab";

  const today = myt(now).date;
  const shortDay = (iso) => (iso === today ? t("hari ini", "today") : iso === addDays(today, 1) ? t("esok", "tomorrow") : `${dayNames()[dowOf(iso)]} ${iso.slice(8)}/${iso.slice(5, 7)}`);
  const cap = (s) => s.charAt(0).toUpperCase() + s.slice(1);
  const what = (p) => (streamOf(p) === "linkedin" ? "LinkedIn" : domainName(p.domain, lang) || "ws.regulab");
  const count = (...states) => day.filter((r) => states.includes(r.state)).length;
  const tally = [[count("posted"), t("keluar", "out")], [count("scheduled"), t("dijadualkan", "scheduled")], [count("approved"), t("diluluskan", "approved")],
    [count("draft"), t("draf", "draft")], [count("failed", "missed"), t("bermasalah", "in trouble")], [count("empty"), t("kosong", "empty")]].filter(([n]) => n);

  const LOOK = {
    failed: (a) => [AlertTriangle, "text-danger", t("{c} gagal pada {n} post, terbaharu {d}", ["{c} failed on {n} post, {d}", "{c} failed on {n} posts, latest {d}"], { c: a.channels.map((c) => PLAT[c] || c).join(", "), n: a.n, d: `${fmtDate(a.post.date).slice(0, 5)} ${a.post.slot || ""}`.trim() }),
      t("Lihat", "See"), () => go("post", a.post.id)],
    missed: (a) => [AlertTriangle, "text-danger", t("{n} post terlepas siarannya", ["{n} post missed its turn", "{n} posts missed their turn"], { n: a.n }), t("Lihat", "See"), () => openPosts({ stream: streamOf(a.post), status: "schedule" })],
    clash: (a) => [AlertTriangle, "text-warn", t("Dua post pada slot {d} {s}", "Two posts on the slot {d} {s}", { d: shortDay(a.date), s: a.slot }), t("Lihat", "See"), () => openPosts({ stream: a.stream, status: "schedule" })],
    source: (a) => [Radio, "text-danger", t("Sumber tidak hidup: {l}", "Source down: {l}", { l: a.names.map(([bm, en]) => t(bm, en)).join(", ") }), t("Lihat", "See"), () => go("isu")],
    gap: (a) => [CalendarPlus, "text-warn", a.n > 1 ? t("{n} slot kosong dalam 3 hari, terdekat {d} {s}", "{n} empty slots in 3 days, next {d} {s}", { n: a.n, d: shortDay(a.date), s: a.slot })
      : t("Slot {d} {s} masih kosong", "The slot {d} {s} is still empty", { d: shortDay(a.date), s: a.slot }), t("Buka jadual", "Open schedule"), () => openPosts({ stream: a.stream, status: "schedule" })],
  };

  if (posts.loading && !rows.length) return <div className="mt-5 h-64 animate-pulse rounded-card bg-surface-2" role="status" aria-label={t("Memuatkan", "Loading")} />;
  return (
    <div className="mt-5 grid grid-cols-[minmax(0,1fr)] items-start gap-4 lg:grid-cols-[minmax(0,1fr)_minmax(300px,400px)] lg:grid-rows-[auto_1fr]" data-papan-today>
      <Card as="section" className="lg:row-span-2" aria-label={t("Luluskan dahulu", "Approve first")} data-due-first>
        <div className="px-4 pt-4 sm:px-5">
          <h2 className="font-sans text-lg font-semibold">{t("Luluskan dahulu", "Approve first")}</h2>
          <p className="text-[13px] text-muted">{t("Penerbit ambil post pada 06:20, 11:20 dan 19:20. Lepas masa itu, slotnya terlepas.",
            "The publisher picks posts up at 06:20, 11:20 and 19:20. After that, the slot is missed.")}</p>
        </div>
        {due.groups.map((g) => {
          const by = myt(g.by);
          const soon = g.by - now < SOON_MS;
          return (
            <section key={g.key}>
              <h3 className="flex flex-wrap items-baseline justify-between gap-x-3 px-4 pb-1 pt-3.5 font-sans text-[13px] font-semibold sm:px-5">
                {t("Sebelum {s}, {d}", "Before {s}, {d}", { s: by.time, d: shortDay(by.date) })}
                <span className={`tabular-nums ${soon ? "font-semibold text-warn" : "font-normal text-muted"}`}>{t("{x} lagi", "{x} left", { x: leftWords(g.by - now, t) })}</span>
              </h3>
              <ul>
                {g.posts.map((p) => {
                  const line = lines[p.id];
                  const [Icon, tone] = LINE[line.state];
                  const pic = (p.media_ids || []).map((id) => byId[id]).find((m) => m && m.status === "done" && m.type !== "video" && m.generated_media_url);
                  const open = () => openPosts({ stream: streamOf(p), pick: p.id });
                  return (
                    <li key={p.id} className="grid grid-cols-[56px_minmax(0,1fr)] items-center gap-x-3.5 gap-y-3 px-4 py-2.5 sm:grid-cols-[56px_minmax(0,1fr)_auto] sm:px-5" data-due-row={line.state}>
                      {pic ? <SmallImg url={pic.generated_media_url} className="h-14 w-14 rounded-[10px] object-cover" />
                        : <span className="flex h-14 w-14 items-center justify-center rounded-[10px] bg-surface-2 text-center text-[11px] leading-tight text-muted">{t("tiada gambar", "no picture")}</span>}
                      <div className="min-w-0">
                        <p className="text-[15px] font-semibold leading-snug [overflow-wrap:anywhere]">{headline(p) || t("(tiada cangkuk)", "(no hook)")}</p>
                        <p className="mt-0.5 text-[13px] tabular-nums text-muted">{cap(shortDay(p.date))} {p.slot} · {what(p)}</p>
                        <p className={`mt-0.5 flex items-start gap-1.5 text-[13px] ${tone}`}><Icon size={15} aria-hidden="true" className="mt-[2px] shrink-0" /><span className="min-w-0 [overflow-wrap:anywhere]">{line.text}</span></p>
                      </div>
                      <Button variant={soon ? "primary" : "ghost"} className="col-span-2 min-h-[44px] justify-center sm:col-span-1 lg:min-h-[40px]" onClick={open}
                        aria-label={t("Semak: {h}", "Review: {h}", { h: headline(p) })}>{t("Semak", "Review")} <ArrowRight size={15} aria-hidden="true" /></Button>
                    </li>
                  );
                })}
              </ul>
            </section>
          );
        })}
        {!due.groups.length && <p className="flex items-center gap-2 px-4 pt-4 text-sm sm:px-5"><Check size={16} className="shrink-0 text-ok" aria-hidden="true" />
          {t("Tiada draf yang perlu diluluskan segera.", "No draft needs your approval soon.")}</p>}
        <div className="px-4 pb-3 pt-2 sm:px-5">
          {due.more > 0 ? (
            <button type="button" onClick={() => openPosts()} className="inline-flex min-h-[44px] items-center gap-2 text-left text-sm font-medium text-accent hover:underline">
              {t("{n} draf lagi di meja semakan", ["{n} more draft on the review desk", "{n} more drafts on the review desk"], { n: due.more })} <ArrowRight size={15} aria-hidden="true" className="shrink-0" /></button>
          ) : <span className="block h-1" />}
        </div>
      </Card>

      {look.length > 0 && (
        <Card as="section" className="px-4 py-4 sm:px-5 lg:order-last" aria-label={t("Perlu perhatian", "Needs a look")} data-attention>
          <h2 className="font-sans text-base font-semibold">{t("Perlu perhatian", "Needs a look")}</h2>
          <ul className="mt-1.5 space-y-1">
            {look.map((a) => {
              const [Icon, tone, words, label, act] = LOOK[a.key](a);
              return (
                <li key={a.key} data-look={a.key} className="grid min-h-[44px] grid-cols-[18px_minmax(0,1fr)_auto] items-center gap-2.5 text-[13px]">
                  <Icon size={16} aria-hidden="true" className={tone} />
                  <span className="[overflow-wrap:anywhere]">{words}</span>
                  <button type="button" onClick={act} className="inline-flex min-h-[44px] items-center rounded-pill border border-line px-3 text-[13px] font-medium hover:bg-surface-2 lg:min-h-[36px]">{label}</button>
                </li>
              );
            })}
          </ul>
        </Card>
      )}

      <Card as="section" className="px-4 py-4 sm:px-5" aria-label={t("Hari ini", "Today")} data-today>
        <div className="flex flex-wrap items-baseline justify-between gap-x-3">
          <h2 className="font-sans text-lg font-semibold">{t("Hari ini", "Today")}</h2>
          <p className="text-[13px] tabular-nums text-muted">{tally.map(([n, w]) => `${n} ${w}`).join(" · ")}</p>
        </div>
        <ol className="mt-1.5">
          {day.map((r) => (
            <li key={`${r.stream}-${r.slot}-${r.post?.id || "x"}`}>
              <button type="button" onClick={() => (r.post ? r.post.status === "draft" ? openPosts({ stream: r.stream, pick: r.post.id }) : go("post", r.post.id) : openPosts({ stream: r.stream, status: "schedule" }))}
                className="-mx-2 grid min-h-[44px] w-[calc(100%+1rem)] grid-cols-[42px_18px_minmax(0,1fr)] items-center gap-2.5 rounded-tile px-2 py-1 text-left text-[13px] hover:bg-surface-2 lg:min-h-[36px]">
                <span className="tabular-nums text-muted">{r.slot}</span>
                {r.post ? <Mark state={r.state} /> : <CalendarPlus size={16} aria-hidden="true" className="text-danger" />}
                <span className={`min-w-0 leading-snug [overflow-wrap:anywhere] lg:line-clamp-2 ${r.state === "posted" ? "text-muted" : r.post?.status === "draft" ? "font-semibold" : r.state === "empty" ? "text-danger" : ""}`}>
                  {r.post ? headline(r.post) || t("(tiada cangkuk)", "(no hook)") : t("Kosong", "Empty")}{r.stream === "linkedin" && <span className="font-normal text-muted"> · LinkedIn</span>}</span>
              </button>
            </li>
          ))}
          {!day.length && <li className="py-2 text-[13px] text-muted">{t("Tiada slot hari ini.", "No slots today.")}</li>}
        </ol>
      </Card>
    </div>
  );
}
