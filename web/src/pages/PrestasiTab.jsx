import { useMemo, useState } from "react";
import { motion } from "framer-motion";
import { Area, AreaChart, CartesianGrid, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import { BarChart3, CalendarClock, Eye, Flame, MessageCircle, Percent, Trophy, Users } from "lucide-react";
import { fadeUp } from "../design/motion";
import { TABLES } from "../lib/SupabaseClient";
import { useLang } from "../lib/i18n";
import { useTable } from "../lib/hooks";
import { stampMYT } from "../lib/format";
import { fmtDate } from "../lib/billing";
import { CHANNELS, DAYS, WINDOWS, bestWindow, byChannel, byOrigin, cellLabel, daily, filterRows, heatmap, interactionsOf, mytSlot, originOf, overview, ranked, viewsOf } from "../lib/analytics";
import Card from "../components/ui/Card";
import Button from "../components/ui/Button";
import { Segmented } from "../components/ui/Field";

/* Prestasi: what each post did, the way Threads' own analytics screen shows it (Wan, 9 Oct 2026, two screenshots): account
   reach/views, average views a post, engagement, replies, the peak post, the best publishing window, a day × 3-hour heatmap
   of posting performance and a window inspector. Rows come from semasa_post_metrics (supabase/034_post_metrics.sql), which
   backend/semasa/metrics.py fills from Buffer once a day; lib/analytics.js does the arithmetic in Malaysia time. The page
   writes nothing. TikTok and LinkedIn have figures for posts sent through Zernio (Wan, 11 Nov 2026). Posts that did not go through
   Semasa (Hermes posting by itself, a post typed in the app) are in the same rows and are filtered and compared by origin
   (Wan, 29 Nov 2026: "include and analyze all post including post by hermes nous and not thru semasa"). */

const today = () => new Date(Date.now() + 8 * 3600_000).toISOString().slice(0, 10);
const CHANNEL_WORDS = { threads: "Threads", instagram: "Instagram", facebook: "Facebook", tiktok: "TikTok", linkedin: "LinkedIn" };
const DAY_WORDS = { bm: ["Ahd", "Isn", "Sel", "Rab", "Kha", "Jum", "Sab"], en: DAYS };
const fmt = (n) => (n >= 10000 ? `${(n / 1000).toFixed(1)}k` : String(Math.round(n || 0)));

export default function PrestasiTab({ posts, go }) {
  const { t, lang } = useLang();
  const L = lang === "en" ? "en" : "bm";
  const metricsT = useTable(TABLES.postMetrics, { enabled: true, order: "sent_at", limit: 3000, realtime: false, everyMs: 300_000 });
  const [channel, setChannel] = useState("");
  const [origin, setOrigin] = useState("");                      // "" = every post, "semasa", "outside"
  const [days, setDays] = useState(30);
  const [picked, setPicked] = useState(null);                       // the heatmap cell under inspection: {dow, win}
  const day = today();
  const rows = useMemo(() => filterRows(metricsT.rows, { channel, days, today: day, origin }), [metricsT.rows, channel, days, day, origin]);
  // the comparison ignores the origin filter: it is the view that sets the two side by side
  const origins = useMemo(() => byOrigin(filterRows(metricsT.rows, { channel, days, today: day })), [metricsT.rows, channel, days, day]);
  const o = useMemo(() => overview(rows), [rows]);
  const cells = useMemo(() => heatmap(rows), [rows]);
  const best = useMemo(() => bestWindow(cells, 1), [cells]);
  const series = useMemo(() => daily(rows, day, days), [rows, day, days]);
  const split = useMemo(() => byChannel(rows), [rows]);
  const top = useMemo(() => ranked(rows).slice(0, 40), [rows]);
  const postsById = useMemo(() => Object.fromEntries((posts?.rows || []).map((p) => [p.id, p])), [posts]);
  const inspect = picked ? cells[picked.dow * 8 + picked.win] : best;
  const missing = /semasa_post_metrics/.test(metricsT.error || "");
  const lastRead = metricsT.rows.reduce((m, r) => (r.fetched_at > m ? r.fetched_at : m), "");
  const dayWords = DAY_WORDS[L];
  const ORIGIN_WORDS = { semasa: t("Melalui Semasa", "Through Semasa"), outside: t("Di luar Semasa", "Outside Semasa") };
  const [viaSemasa, outside] = origins;
  const reachKnown = channel === "instagram";
  const nameOf = (r) => (r.post_id && postsById[r.post_id]?.hook) || r.text_head || "";

  const tiles = [
    { label: reachKnown ? t("Jangkauan", "Reach") : t("Tontonan akaun", "Account views"), value: fmt(reachKnown ? o.reach : o.views), icon: reachKnown ? Users : Eye,
      hint: t("{n} post dalam {d} hari", "{n} posts in {d} days", { n: o.posts, d: days }) },
    { label: t("Purata tontonan", "Avg views"), value: fmt(o.avgViews), icon: BarChart3, hint: t("setiap post", "per post") },
    { label: t("Penglibatan", "Engagement"), value: `${o.engagement}%`, icon: Percent, hint: t("interaksi ÷ tontonan", "interactions ÷ views") },
    { label: t("Balasan", "Replies"), value: fmt(o.replies), icon: MessageCircle, hint: t("komen di semua saluran", "comments across channels") },
  ];

  return (
    <main className="mx-auto max-w-page px-4 pb-20 pt-10 sm:px-6">
      <motion.div variants={fadeUp} initial="hidden" animate="show" className="mb-6 flex flex-wrap items-end justify-between gap-3">
        <div>
          <h1 className="font-display text-3xl">{t("Prestasi", "Performance")}</h1>
          <p className="mt-1 max-w-2xl text-sm text-muted">{t("Apa yang setiap post buat di saluran: tontonan, penglibatan, balasan, 3 post puncak dan tetingkap siaran terbaik, dalam waktu Malaysia. Semua post dikira, termasuk yang Hermes atau Wan siarkan di luar Semasa. Angka dibaca dari Zernio dan Buffer sekali sehari.",
            "What every post did on its channel: views, engagement, replies, the top 3 posts and the best publishing window, in Malaysia time. Every post counts, including the ones Hermes or you posted outside Semasa. Figures are read from Zernio and Buffer once a day.")}</p>
        </div>
        <div className="flex flex-wrap items-center gap-2">
          <Segmented value={origin} onChange={(v) => { setOrigin(v); setPicked(null); }}
            options={[["", t("Semua post", "All posts")], ["semasa", ORIGIN_WORDS.semasa], ["outside", ORIGIN_WORDS.outside]]} />
          <Segmented value={String(days)} onChange={(v) => { setDays(Number(v)); setPicked(null); }}
            options={[["7", t("7 hari", "7 days")], ["30", t("30 hari", "30 days")], ["90", t("90 hari", "90 days")]]} />
        </div>
      </motion.div>

      <div role="tablist" aria-label={t("Platform", "Platform")} data-platform-tabs className="mb-5 flex gap-1.5 overflow-x-auto">
        {[["", t("Semua", "All")], ...CHANNELS.map((c) => [c, CHANNEL_WORDS[c]])].map(([v, label]) => (
          <button key={v || "all"} type="button" role="tab" aria-selected={channel === v} onClick={() => { setChannel(v); setPicked(null); }}
            className={`shrink-0 rounded-pill px-4 py-2 text-sm font-medium transition ${channel === v ? "bg-ink text-bg" : "bg-surface-2 text-muted hover:text-ink"}`}>{label}</button>
        ))}
      </div>
      {(channel === "linkedin" || channel === "tiktok") && !rows.length && <p className="mb-4 rounded-tile bg-surface-2 p-3 text-sm text-ink">{t("LinkedIn dan TikTok dibaca melalui Zernio, jadi hanya post yang dihantar melalui Zernio (sejak 10 Nov 2026) ada angka. Angka muncul selepas larian Metrics harian yang berikutnya.",
        "LinkedIn and TikTok are read through Zernio, so only posts sent through Zernio (since 10 Nov 2026) have figures. They appear after the next daily Metrics run.")}</p>}
      {missing && <p className="mb-4 rounded-tile bg-warn/10 p-3 text-sm text-warn">{t("Jadual belum ada: jalankan supabase/034_post_metrics.sql sekali, kemudian larian Metrics di GitHub.", "The table is not there yet: run supabase/034_post_metrics.sql once, then the Metrics workflow on GitHub.")}</p>}
      {metricsT.error && !missing && <p className="mb-4 rounded-tile bg-danger/10 p-3 text-sm text-danger">{metricsT.error}</p>}
      {!metricsT.loading && !metricsT.error && !metricsT.rows.length && (
        <p className="mb-4 rounded-tile bg-surface-2 p-3 text-sm text-muted">{t("Tiada angka lagi: larian Metrics (GitHub → Actions → Metrics → Run workflow) membaca Zernio dan Buffer dan mengisi jadual ini.",
          "No figures yet: the Metrics workflow (GitHub → Actions → Metrics → Run workflow) reads Zernio and Buffer and fills this table.")}</p>
      )}

      <div className="mb-6 grid gap-3 sm:grid-cols-2 xl:grid-cols-4">
        {tiles.map((s) => (
          <Card key={s.label} className="p-4">
            <div className="flex items-center justify-between"><span className="text-xs font-medium text-muted">{s.label}</span><s.icon size={16} className="text-muted" /></div>
            <p className="mt-2 font-display text-2xl tabular-nums">{s.value}</p>
            <p className="mt-0.5 text-xs text-muted">{s.hint}</p>
          </Card>
        ))}
      </div>

      <div className="mb-6 grid gap-4 lg:grid-cols-3 [&>*]:min-w-0">
        <Card className="p-4 lg:col-span-2">
          <div className="mb-2 flex items-center justify-between">
            <h2 className="text-sm font-medium">{t("Tontonan sehari", "Views a day")}</h2>
            <span className="text-[11px] text-muted">{t("{d} hari terakhir, waktu Malaysia", "last {d} days, Malaysia time", { d: days })}</span>
          </div>
          <div className="h-48">
            <ResponsiveContainer width="100%" height="100%">
              <AreaChart data={series} margin={{ top: 6, right: 8, left: -18, bottom: 0 }}>
                <defs><linearGradient id="prestasi-views" x1="0" y1="0" x2="0" y2="1"><stop offset="5%" stopColor="rgb(var(--c-accent))" stopOpacity={0.35} /><stop offset="95%" stopColor="rgb(var(--c-accent))" stopOpacity={0} /></linearGradient></defs>
                <CartesianGrid vertical={false} stroke="rgb(var(--c-line))" />
                <XAxis dataKey="date" tickFormatter={(d) => d.slice(8, 10)} tick={{ fontSize: 10 }} stroke="rgb(var(--c-muted))" interval={days > 30 ? 9 : days > 7 ? 4 : 0} />
                <YAxis tick={{ fontSize: 10 }} stroke="rgb(var(--c-muted))" allowDecimals={false} />
                <Tooltip contentStyle={{ fontSize: 12, borderRadius: 12 }} labelFormatter={(d) => fmtDate(d)}
                  formatter={(v, k) => [v, k === "views" ? t("Tontonan", "Views") : k === "posts" ? t("Post", "Posts") : t("Balasan", "Replies")]} />
                <Area dataKey="views" type="monotone" stroke="rgb(var(--c-accent))" fill="url(#prestasi-views)" strokeWidth={2} />
                <Area dataKey="posts" type="monotone" stroke="rgb(var(--c-muted))" fill="none" strokeWidth={1} strokeDasharray="4 4" />
              </AreaChart>
            </ResponsiveContainer>
          </div>
        </Card>
        <Card className="p-4" data-peak-posts>
          <h2 className="flex items-center gap-2 text-sm font-medium"><Trophy size={14} className="text-gold" /> {t("3 post puncak", "Top 3 posts")}</h2>
          {top.length ? (
            <ol className="mt-2 space-y-3">
              {top.slice(0, 3).map((r, i) => (
                <li key={r.id} className="flex gap-3 border-t border-line/60 pt-3 first:border-t-0 first:pt-0">
                  <span className="grid h-6 w-6 shrink-0 place-items-center rounded-full bg-gold/15 text-xs font-semibold text-gold">{i + 1}</span>
                  <div className="min-w-0 flex-1">
                    <p className="line-clamp-2 text-sm">{nameOf(r)}</p>
                    <p className="mt-0.5 text-xs text-muted">{CHANNEL_WORDS[r.channel] || r.channel} · {stampMYT(r.sent_at)}</p>
                    <div className="mt-1.5 flex flex-wrap items-center gap-x-4 gap-y-1 text-xs">
                      <span><b className="tabular-nums">{fmt(viewsOf(r))}</b> <span className="text-muted">{t("tontonan", "views")}</span></span>
                      <span><b className="tabular-nums">{fmt(interactionsOf(r))}</b> <span className="text-muted">{t("interaksi", "interactions")}</span></span>
                      <span><b className="tabular-nums">{fmt(r.comments || 0)}</b> <span className="text-muted">{t("balasan", "replies")}</span></span>
                      {r.url && <a className="text-accent underline" href={r.url} target="_blank" rel="noreferrer">{t("Buka post", "Open post")}</a>}
                      {r.post_id && go && <button type="button" className="text-accent underline" onClick={() => go("post", r.post_id)}>{t("Lihat dalam Post", "See in Posts")}</button>}
                    </div>
                  </div>
                </li>
              ))}
            </ol>
          ) : <p className="mt-2 text-sm text-muted">{t("Tiada post dalam julat ini.", "No post in this range.")}</p>}
        </Card>
      </div>

      <Card className="mb-6 p-4" data-origin-compare>
        <div className="mb-3 flex flex-wrap items-center justify-between gap-2">
          <h2 className="text-sm font-medium">{t("Melalui Semasa lawan di luar Semasa", "Through Semasa against outside Semasa")}</h2>
          <span className="text-[11px] text-muted">{t("{d} hari, {c}", "{d} days, {c}", { d: days, c: channel ? CHANNEL_WORDS[channel] : t("semua saluran", "all channels") })}</span>
        </div>
        <div className="grid gap-3 sm:grid-cols-2">
          {origins.map((g) => (
            <div key={g.origin} className="rounded-tile bg-surface-2/60 p-3">
              <p className="text-sm font-medium">{ORIGIN_WORDS[g.origin]} <span className="text-[11px] font-normal text-muted">· {t("{n} post", "{n} posts", { n: g.posts })}</span></p>
              <div className="mt-2 grid grid-cols-3 gap-2">
                <Stat label={t("Purata tontonan", "Avg views")} value={fmt(g.avgViews)} />
                <Stat label={t("Penglibatan", "Engagement")} value={`${g.engagement}%`} />
                <Stat label={t("Balasan", "Replies")} value={fmt(g.replies)} />
              </div>
            </div>
          ))}
        </div>
        <p className="mt-3 text-xs text-muted">{outside.posts && viaSemasa.posts && viaSemasa.avgViews
          ? t("Purata tontonan post di luar Semasa ialah {x}× purata post melalui Semasa.", "A post outside Semasa averages {x}× the views of one through Semasa.", { x: (outside.avgViews / viaSemasa.avgViews).toFixed(1) })
          : outside.posts ? t("Belum ada post melalui Semasa dalam julat ini untuk dibandingkan.", "No post through Semasa in this range to compare with.")
            : t("Belum ada post di luar Semasa dibaca dalam julat ini. Ia muncul selepas larian Metrics harian yang berikutnya, untuk akaun yang Semasa pegang.", "No post outside Semasa has been read in this range yet. It appears after the next daily Metrics run, for the accounts Semasa holds.")}</p>
      </Card>

      <div className="mb-6 grid gap-4 lg:grid-cols-3 [&>*]:min-w-0">
        <Card className="p-4 lg:col-span-2">
          <div className="mb-3 flex flex-wrap items-center justify-between gap-2">
            <div>
              <h2 className="flex items-center gap-2 text-sm font-medium"><Flame size={14} className="text-accent" /> {t("Prestasi siaran mengikut masa", "Posting performance by time")}</h2>
              <p className="text-[11px] text-muted">{t("Purata tontonan setiap post, hari × tetingkap 3 jam (MYT). Warna lebih pekat = purata lebih tinggi; angka = bilangan post. Klik satu sel.",
                "Average views a post, day × 3-hour window (MYT). Deeper colour = higher average; the number = posts. Click a cell.")}</p>
            </div>
            {best && <span className="rounded-pill bg-accent/15 px-2 py-0.5 text-[11px] text-accent">{t("Terbaik", "Best")}: {cellLabel(best)} · {fmt(best.avgViews)} {t("purata", "avg")}</span>}
          </div>
          <div className="overflow-x-auto">
            <div className="grid min-w-[520px] gap-1" style={{ gridTemplateColumns: "44px repeat(8, minmax(0, 1fr))" }}>
              <div />
              {WINDOWS.map((w) => <div key={w} className="text-center text-[10px] text-muted">{w}</div>)}
              {Array.from({ length: 7 }, (_, dow) => (
                <RowCells key={dow} dow={dow} cells={cells} picked={picked} best={best} setPicked={setPicked} label={dayWords[dow]} />
              ))}
            </div>
          </div>
        </Card>
        <Card className="p-4">
          <h2 className="flex items-center gap-2 text-sm font-medium"><CalendarClock size={14} className="text-accent" /> {t("Pemeriksa tetingkap", "Window inspector")}</h2>
          {inspect ? (
            <div className="mt-2">
              <p className="font-display text-xl">{cellLabel(inspect)}</p>
              <p className="text-xs text-muted">{picked ? t("sel yang dipilih", "the cell you picked") : t("tetingkap siaran terbaik", "the best publishing window")}</p>
              <div className="mt-3 grid grid-cols-2 gap-2">
                <Stat label={t("Purata tontonan", "Average views")} value={fmt(inspect.avgViews)} />
                <Stat label={t("Jumlah tontonan", "Total views")} value={fmt(inspect.views)} />
                <Stat label={t("Balasan", "Replies")} value={fmt(inspect.replies)} />
                <Stat label={t("Penglibatan", "Engagement")} value={`${inspect.engagement}%`} />
              </div>
              <p className="mt-3 text-xs font-medium text-muted">{t("{n} post", "{n} posts", { n: inspect.posts })}</p>
              <ol className="mt-1 flex flex-col gap-1">
                {ranked(inspect.rows).slice(0, 6).map((r) => (
                  <li key={r.id} className="flex items-center justify-between gap-2 text-xs">
                    <span className="truncate">{CHANNEL_WORDS[r.channel] || r.channel} · {nameOf(r)}</span>
                    <span className="shrink-0 font-mono tabular-nums">{fmt(viewsOf(r))}</span>
                  </li>
                ))}
              </ol>
              {picked && <Button size="sm" variant="ghost" className="mt-3" onClick={() => setPicked(null)}>{t("Kembali ke yang terbaik", "Back to the best")}</Button>}
            </div>
          ) : <p className="mt-2 text-sm text-muted">{t("Tiada post dalam julat ini.", "No post in this range.")}</p>}
        </Card>
      </div>

      <div className="mb-6 grid gap-3 sm:grid-cols-2 lg:grid-cols-3 xl:grid-cols-5">
        {split.map((c) => (
          <Card key={c.channel} className="p-4">
            <div className="flex items-center justify-between"><span className="text-sm font-medium">{CHANNEL_WORDS[c.channel]}</span><span className="text-[11px] text-muted">{t("{n} post", "{n} posts", { n: c.posts })}</span></div>
            <div className="mt-2 grid grid-cols-3 gap-2">
              <Stat label={c.channel === "facebook" ? t("Paparan", "Impressions") : t("Tontonan", "Views")} value={fmt(c.views)} />
              <Stat label={t("Purata", "Avg")} value={fmt(c.avgViews)} />
              <Stat label={t("Penglibatan", "Engagement")} value={`${c.engagement}%`} />
            </div>
          </Card>
        ))}
      </div>

      <Card className="overflow-x-auto">
        <table className="w-full text-sm">
          <thead className="text-left text-xs font-medium text-muted">
            <tr>
              <th className="px-4 py-3">{t("Post", "Post")}</th>
              <th className="px-3 py-3">{t("Saluran", "Channel")}</th>
              <th className="px-3 py-3">{t("Disiar (MYT)", "Sent (MYT)")}</th>
              <th className="px-3 py-3 text-right">{t("Tontonan", "Views")}</th>
              <th className="px-3 py-3 text-right">{t("Reaksi", "Reactions")}</th>
              <th className="px-3 py-3 text-right">{t("Balasan", "Replies")}</th>
              <th className="px-3 py-3 text-right">{t("Kongsi", "Shares")}</th>
              <th className="px-3 py-3 text-right">{t("Penglibatan", "Eng.")}</th>
            </tr>
          </thead>
          <tbody>
            {top.map((r) => {
              const s = mytSlot(r.sent_at);
              return (
                <tr key={r.id} className="border-t border-line/70 align-top">
                  <td className="max-w-md px-4 py-3">
                    <div className="line-clamp-2">{nameOf(r)}</div>
                    <div className="mt-0.5 flex flex-wrap items-center gap-2 text-xs">
                      {originOf(r) === "outside" && <span className="rounded-pill bg-gold/15 px-2 py-0.5 text-[10px] text-gold">{t("Di luar Semasa", "Outside Semasa")}</span>}
                      {r.url && <a className="text-accent underline" href={r.url} target="_blank" rel="noreferrer">{t("Buka", "Open")}</a>}
                      {r.post_id && go && <button type="button" className="text-accent underline" onClick={() => go("post", r.post_id)}>{t("Post", "Post")}</button>}
                    </div>
                  </td>
                  <td className="px-3 py-3">{CHANNEL_WORDS[r.channel] || r.channel}</td>
                  <td className="px-3 py-3 text-xs tabular-nums">{stampMYT(r.sent_at)}{s ? <div className="text-muted">{dayWords[s.dow]} · {WINDOWS[s.win]}</div> : null}</td>
                  <td className="px-3 py-3 text-right tabular-nums">{fmt(viewsOf(r))}{r.reach != null && <div className="text-xs text-muted">{t("jangkauan", "reach")} {r.reach}</div>}</td>
                  <td className="px-3 py-3 text-right tabular-nums">{r.reactions ?? t("Tiada", "None")}</td>
                  <td className="px-3 py-3 text-right tabular-nums">{r.comments ?? t("Tiada", "None")}</td>
                  <td className="px-3 py-3 text-right tabular-nums">{(r.shares ?? 0) + (r.reposts ?? 0) || t("Tiada", "None")}</td>
                  <td className="px-3 py-3 text-right tabular-nums">{r.engagement != null ? `${r.engagement}%` : t("Tiada", "None")}</td>
                </tr>
              );
            })}
            {!top.length && !metricsT.loading && <tr><td colSpan={8} className="px-4 py-8 text-center text-sm text-muted">{t("Tiada post dalam julat ini.", "No post in this range.")}</td></tr>}
          </tbody>
        </table>
      </Card>

      <p className="mt-4 text-[11px] text-muted">
        {t("Sumber: Zernio (kelima-lima platform, termasuk post yang disiarkan di luar Zernio pada akaun yang Semasa pegang) dan Buffer (Facebook, Instagram, Threads). Post tanpa rekod Semasa dikira \"di luar Semasa\". Bacaan terakhir: {at}.",
          "Source: Zernio (all five platforms, including posts published outside Zernio on the accounts Semasa holds) and Buffer (Facebook, Instagram, Threads). A post no Semasa record names counts as \"outside Semasa\". Last read: {at}.",
          { at: lastRead ? stampMYT(lastRead) : t("Tiada", "None") })}
      </p>
    </main>
  );
}

function RowCells({ dow, cells, picked, best, setPicked, label }) {
  return (
    <>
      <div className="flex items-center text-[11px] text-muted">{label}</div>
      {Array.from({ length: 8 }, (_, win) => {
        const c = cells[dow * 8 + win];
        const isPicked = picked && picked.dow === dow && picked.win === win;
        const isBest = !picked && best && best.dow === dow && best.win === win;
        return (
          <button type="button" key={win} onClick={() => setPicked({ dow, win })} title={`${cellLabel(c)}: ${c.posts} posts, avg ${c.avgViews}`}
            className={`flex h-9 items-center justify-center rounded-md text-[11px] tabular-nums transition ${isPicked || isBest ? "ring-2 ring-accent" : ""} ${c.posts ? "text-ink" : "text-muted/60"}`}
            style={{ background: c.posts ? `rgb(var(--c-accent) / ${0.12 + 0.75 * c.heat})` : "rgb(var(--c-surface-2))" }}>
            {c.posts || ""}
          </button>
        );
      })}
    </>
  );
}

function Stat({ label, value }) {
  return (
    <div className="rounded-tile bg-surface-2/60 p-2">
      <p className="[overflow-wrap:anywhere] text-[11px] font-medium text-muted">{label}</p>
      <p className="font-display text-lg tabular-nums">{value}</p>
    </div>
  );
}
