import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { AlertTriangle, Check, ChevronLeft, ChevronRight, Info, RotateCcw } from "lucide-react";
import { TABLES, errText, supabase } from "../lib/SupabaseClient";
import { charLen, langOf, normaliseSlides, platformsOf, scan, scanMedia, textOf } from "../lib/compliance";
import { flagWords } from "../lib/complianceBm";
import { fitText } from "../lib/captionFit";
import { fixNote } from "../lib/fixFull";
import { approvalPatch, checkList, liveSlots, reviewPost, reviewQueue } from "../lib/postReview";
import { addDays, approvePosition, duplicatesOf, fmtLeft, handedOver, myt } from "../lib/slots";
import { withDecision } from "../lib/workflow";
import { fmtDate } from "../lib/billing";
import { useLang } from "../lib/i18n";
import ImageLightbox, { useLightbox } from "./ImageLightbox";
import PostWorkflow from "./PostWorkflow";
import SmallImg from "./SmallImg";
import { isUnsplash } from "./Unsplash";
import Button from "./ui/Button";
import Card from "./ui/Card";

const PLAT_LABEL = { instagram: "Instagram", facebook: "Facebook", threads: "Threads", linkedin: "LinkedIn" };
const SOON_MS = 12 * 3600_000;

/** The pages a reader will see, in the order they are sent: every slide of a set, each single picture, each film. */
function pagesOf(rows) {
  return rows.flatMap((m) => {
    if (m.meta?.film_purged_at || m.meta?.files_purged_at) return [];
    if (m.type === "video") return m.generated_media_url ? [{ id: m.id, url: m.generated_media_url, video: true }] : [];
    const urls = m.mode === "slides" && m.meta?.slide_urls?.length ? m.meta.slide_urls : [m.generated_media_url].filter(Boolean);
    return urls.map((url, i) => ({ id: `${m.id}-${i}`, url, alt: m.meta?.alt || "" }));
  });
}

/* The review desk (Wan, 23 Dec 2026: "Build direction A"): the drafts waiting, the page and the caption, and the checks with the approve
   button, on one screen. The queue is ordered by the publisher's run each post has to be approved before, so the most urgent is on top.
   Nothing is edited here: the pencil opens the full editor. The rules are the editor's own (lib/postReview.js), and Approve writes only
   if the post is still exactly the one on screen. */
export default function ReviewDesk({ drafts, posts, media, brand, settings, user, onToast, onChanged, picked, setPicked, onEdit }) {
  const { t, lang: uiLang } = useLang();
  const [now, setNow] = useState(Date.now());
  useEffect(() => { const id = window.setInterval(() => setNow(Date.now()), 60_000); return () => window.clearInterval(id); }, []);
  // approved here but still "draft" in the list until the next reload: hidden until the row itself changes
  const [done, setDone] = useState({});
  const waiting = useMemo(() => drafts.filter((p) => done[p.id] !== p.updated_at), [drafts, done]);
  const groups = useMemo(() => reviewQueue(waiting, now), [waiting, now]);
  const order = useMemo(() => groups.flatMap((g) => g.posts), [groups]);
  const at = Math.max(0, order.findIndex((p) => p.id === picked));
  const post = order[at] || null;
  // keep a picture of where the picked post was, so when it leaves the queue the next one takes its place
  const lastAt = useRef(0);
  const back = useRef("");                                // a post sent back by Undo: picked again once the list has it
  useEffect(() => {
    if (back.current && order.some((p) => p.id === back.current)) { const id = back.current; back.current = ""; setPicked(id); return; }
    if (order.some((p) => p.id === picked)) { lastAt.current = order.findIndex((p) => p.id === picked); return; }
    const next = order[Math.min(lastAt.current, order.length - 1)] || order[0];
    if (next) setPicked(next.id);
  }, [order, picked, setPicked]);
  const step = useCallback((d) => {
    if (!order.length) return;
    setPicked(order[(at + d + order.length) % order.length].id);
  }, [order, at, setPicked]);
  const [last, setLast] = useState(null);                // the post just approved, for Undo

  async function undo() {
    const row = last;
    if (!row) return;
    const { data, error } = await supabase.from(TABLES.posts).update({ status: "draft", ...("decisions" in row ? { decisions: withDecision(row, "back to draft") } : {}) })
      .eq("id", row.id).eq("status", "approved").eq("updated_at", row.updated_at).select("id");
    if (error) return onToast(errText(error), "danger");
    if (!(data || []).length) {
      setLast(null);
      return onToast(t("Post itu sudah berubah selepas diluluskan. Buka tab Diluluskan.", "That post changed after it was approved. Open the Approved tab."), "warn");
    }
    setLast(null); back.current = row.id;
    onToast(t("Kembali ke draf.", "Back to draft."), "ok");
    onChanged();
  }

  const undoBar = last && (
    <p className="mb-3 flex flex-wrap items-center gap-2 rounded-tile bg-ok/10 px-3 py-2 text-[13px]" role="status" data-desk-undo>
      <Check size={14} className="shrink-0 text-ok" />
      <span className="min-w-0 flex-1 [overflow-wrap:anywhere]">{t("Diluluskan: {h}", "Approved: {h}", { h: last.hook || last.id.slice(0, 8) })}
        <span className="text-muted"> · {fmtDate(last.date)} {last.slot}</span></span>
      <Button size="sm" variant="ghost" onClick={undo}><RotateCcw size={12} /> {t("Buat asal", "Undo")}</Button>
    </p>
  );
  if (!post) return (
    <div className="mt-4">{undoBar}
      <p className="rounded-card border border-dashed border-line p-10 text-center text-sm text-muted">
        {t("Tiada draf menunggu anda.", "No draft is waiting for you.")}</p></div>
  );

  const dayName = (iso) => (iso === myt(now).date ? t("hari ini", "today") : iso === addDays(myt(now).date, 1) ? t("esok", "tomorrow") : fmtDate(iso));
  const headOf = (g) => (g.key === "missed" ? t("Terlepas larian penerbit", "Missed the publisher's run")
    : g.key === "none" ? t("Belum ada slot", "No slot yet")
      : t("Sebelum {s}, {d}", "Before {s}, {d}", { s: myt(g.by).time, d: dayName(myt(g.by).date) }));

  return (
    <div className="mt-4" data-review-desk>
      {undoBar}
      <div className="grid gap-4 md:grid-cols-[240px_minmax(0,1fr)] xl:grid-cols-[272px_minmax(0,1fr)]">
        {/* the queue: a column from md up; on a phone one row that scrolls sideways above the post */}
        <nav aria-label={t("Draf menunggu", "Drafts waiting")} data-desk-queue
          className="-mx-4 flex min-w-0 gap-4 overflow-x-auto px-4 pb-1 md:sticky md:top-24 md:mx-0 md:block md:max-h-[calc(100dvh-8rem)] md:self-start md:overflow-y-auto md:overflow-x-hidden md:px-0">
          {groups.map((g) => (
            <section key={g.key} className="shrink-0 md:mb-3">
              <h2 className="mb-1 flex items-baseline gap-2 md:justify-between whitespace-nowrap px-1 font-sans text-[12px] font-semibold md:px-2">
                {headOf(g)}
                {g.by && <span className={`font-normal tabular-nums ${g.by - now < SOON_MS ? "text-warn" : "text-muted"}`}>{t("{x} lagi", "{x} left", { x: fmtLeft(g.by - now) })}</span>}
              </h2>
              <div className="flex gap-2 md:block md:space-y-1">
                {g.posts.map((p) => <QueueRow key={p.id} post={p} on={p.id === post.id} pic={firstPic(p, media)} onPick={() => setPicked(p.id)} t={t} />)}
              </div>
            </section>
          ))}
        </nav>
        <DeskPost key={post.id} post={post} at={at} total={order.length} step={step} posts={posts} media={media} brand={brand} settings={settings} user={user}
          onToast={onToast} onChanged={onChanged} onEdit={onEdit} uiLang={uiLang} t={t} now={now}
          onApproved={(row) => { setDone((d) => ({ ...d, [post.id]: post.updated_at })); setLast(row); }} />
      </div>
    </div>
  );
}

function firstPic(post, media) {
  for (const id of post.media_ids || []) {
    const m = media.byId[id];
    if (m && m.status === "done" && m.type !== "video" && m.generated_media_url) return m.generated_media_url;
  }
  return "";
}

function QueueRow({ post, on, pic, onPick, t }) {
  const ref = useRef(null);
  useEffect(() => { if (on) ref.current?.scrollIntoView({ block: "nearest", inline: "nearest" }); }, [on]);
  return (
    <button type="button" ref={ref} onClick={onPick} aria-current={on ? "true" : undefined} data-desk-row
      className={`grid w-56 grid-cols-[44px_minmax(0,1fr)] items-center gap-3 rounded-tile border p-2 text-left md:w-full ${on ? "border-accent bg-accent/10" : "border-line bg-surface hover:bg-surface-2 md:border-transparent md:bg-transparent"}`}>
      {pic ? <SmallImg url={pic} className="h-11 w-11 rounded-lg object-cover" />
        : <span className="flex h-11 w-11 items-center justify-center rounded-lg bg-surface-2 text-[10px] text-muted">{t("tiada", "none")}</span>}
      <span className="min-w-0">
        <span className="line-clamp-2 text-[13px] font-semibold leading-snug [overflow-wrap:anywhere]">{post.hook || t("(tiada cangkuk)", "(no hook)")}</span>
        <span className="mt-0.5 block text-[11.5px] tabular-nums text-muted">{post.date ? `${fmtDate(post.date)} ${post.slot || ""}` : t("tiada slot", "no slot")}</span>
      </span>
    </button>
  );
}

function DeskPost({ post, at, total, step, posts, media, brand, settings, user, onToast, onChanged, onEdit, onApproved, uiLang, t, now }) {
  const stream = post.stream || "regulab";
  const lang = langOf(post);
  const plats = platformsOf(post);
  const reg = brand.regulab;
  const indo = settings.bahasa?.indo;
  const ids = useMemo(() => post.media_ids || [], [post.media_ids]);
  const [page, setPage] = useState(0);
  const [plat, setPlat] = useState(plats[0]);
  const [form, setForm] = useState("");                 // "" | "revise" | "reject"
  const [risking, setRisking] = useState(false);
  const [busy, setBusy] = useState(false);

  // the attached rows as the database has them: the list on the page holds only the newest media
  const idsKey = ids.join(",");
  const [state, setState] = useState({ checked: false, rows: [] });
  const statusKey = ids.map((id) => media.byId[id]?.status || "?").join(",");
  useEffect(() => {
    let live = true;
    if (!idsKey) { setState({ checked: true, rows: [] }); return undefined; }
    supabase.from(TABLES.media).select("id,type,mode,status,generated_media_url,meta").in("id", idsKey.split(","))
      .then(({ data, error }) => { if (live && !error) setState({ checked: true, rows: data || [] }); });
    return () => { live = false; };
  }, [idsKey, statusKey, post.updated_at]);
  const attached = ids.map((id) => state.rows.find((m) => m.id === id) || media.byId[id]).filter(Boolean);
  const pages = pagesOf(attached.filter((m) => m.status === "done"));
  const shownPage = pages[Math.min(page, pages.length - 1)] || null;
  const lb = useLightbox(pages.filter((p) => !p.video).map((p, i, all) => ({ url: p.url, alt: p.alt, title: `${i + 1} / ${all.length}` })));

  const text = useMemo(() => fitText(post.text || {}, stream, handedOver(post) ? Object.keys(post.published) : []), [post, stream]);
  const current = useMemo(() => ({ ...post, text, lang, ...(post.slides !== undefined ? { slides: normaliseSlides(post.slides) } : {}),
    media: attached.filter((m) => m.status === "done").map(scanMedia) }), [post, text, lang, state]); // eslint-disable-line react-hooks/exhaustive-deps
  const flags = useMemo(() => scan(current, reg, reg.schedule, indo), [current, reg, indo]);
  const dups = useMemo(() => duplicatesOf(post, posts), [post, posts]);
  const review = reviewPost({ post, date: post.date, slot: post.slot, posts, flags, dups, mediaRows: media.rows, mediaIds: ids, state, brand, t,
    isSearch: isUnsplash, now });
  const checks = checkList({ post, review, flags, dups, pages: pages.length, checked: state.checked, date: post.date ? fmtDate(post.date) : "", slot: post.slot, t });
  const stops = review.shown.filter((f) => f.hard);
  const notes = review.shown.filter((f) => !f.hard);
  const revising = post.revise_state === "new" || post.revise_state === "working";
  const can = state.checked && !review.blocking && !busy && !revising;

  async function approve(withRisk = false) {
    if (busy) return;
    setBusy(true);
    try {
      const { data: live, error } = await liveSlots(supabase, TABLES.posts, post);
      if (error) throw new Error(errText(error));
      const pos = approvePosition({ post, date: post.date, slot: post.slot, posts: live || posts, brand });
      if (!pos) return onToast(t("Tiada slot kosong dalam 60 hari: buka editor dan pilih tarikh.", "No free slot in the next 60 days: open the editor and pick a date."), "warn");
      const patch = approvalPatch({ post, pos, content: { text, flags, hard_flags: review.hard }, current, riskFacts: withRisk === true ? review.riskFacts : [], reg, indoExtra: indo });
      // pinned to the row on screen: words the worker rewrote a moment ago are never approved unread
      const { data, error: bad } = await supabase.from(TABLES.posts).update(patch).eq("id", post.id).eq("status", "draft").eq("updated_at", post.updated_at).select();
      if (bad) throw new Error(errText(bad));
      if (!(data || []).length) {
        onToast(t("Post ini berubah semasa anda membacanya. Semak versi baharu, kemudian luluskan.", "This post changed while you were reading it. Check the new version, then approve."), "warn");
        return onChanged();
      }
      if (pos.moved) onToast(t("Diluluskan, dan dipindah ke {d} {s} (slot kosong seterusnya).", "Approved, and moved to {d} {s} (the next free slot).", { d: pos.date, s: pos.slot }), "ok");
      onApproved(data[0]);
      onChanged();
    } catch (e) { onToast(e.message || String(e), "danger"); } finally { setBusy(false); }
  }
  async function askFix() {
    setBusy(true);
    const { error } = await supabase.from(TABLES.posts).update({ revise_note: fixNote(review.shown), revise_state: "new", revise_error: null }).eq("id", post.id);
    setBusy(false);
    if (error) return onToast(errText(error), "danger");
    onToast(t("Dihantar. Semasa membetulkan perkara yang menyekat; perkataan lama disimpan dalam Sejarah.", "Sent. Semasa is fixing what blocks it; the old words are kept in History."), "ok");
    onChanged();
  }

  // A approves, J and K change the post. Never while typing, with a form or a viewer open, or with a modifier held down.
  const keys = useRef({});
  keys.current = { can, form, approve, step };
  useEffect(() => {
    const onKey = (e) => {
      if (e.metaKey || e.ctrlKey || e.altKey || e.repeat || e.defaultPrevented) return;
      if (e.target.closest?.("input,textarea,select,[contenteditable=true]") || document.querySelector('[role="dialog"]')) return;
      const k = e.key.toLowerCase();
      if (k === "j") keys.current.step(1);
      else if (k === "k") keys.current.step(-1);
      else if (k === "a" && keys.current.can && !keys.current.form) keys.current.approve();
      else return;
      e.preventDefault();
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, []);

  const caption = textOf({ ...post, text }, plat, lang);
  const ICON = { ok: [Check, "text-ok"], note: [Info, "text-muted"], stop: [AlertTriangle, "text-danger"] };
  return (
    <div className="min-w-0 space-y-4 xl:grid xl:grid-cols-[minmax(0,1fr)_288px] xl:grid-rows-[auto_1fr] xl:gap-4 xl:space-y-0">
      <section className="min-w-0 space-y-3 xl:row-span-2" aria-label={t("Halaman dan kapsyen", "Page and caption")}>
        <div className="rounded-card bg-surface-2 p-3 sm:p-5">
          <div className="mx-auto max-w-[440px]">
            {!shownPage ? <p className="flex aspect-square items-center justify-center rounded-lg border border-dashed border-line text-sm text-muted">
              {state.checked ? t("Belum ada gambar.", "No picture yet.") : t("Memuatkan…", "Loading…")}</p>
              : shownPage.video ? <video src={shownPage.url} controls playsInline className="max-h-[56dvh] w-full rounded-lg bg-black" />
                : <button type="button" className="block w-full cursor-zoom-in" onClick={() => lb.open(pages.filter((p) => !p.video).indexOf(shownPage))}
                  title={t("Klik untuk melihat besar", "Click to view large")} data-desk-page>
                  <img src={shownPage.url} alt={shownPage.alt || t("Halaman {n}", "Page {n}", { n: page + 1 })} className="max-h-[56dvh] w-full rounded-lg object-contain" /></button>}
          </div>
          {pages.length > 1 && (
            <div className="mt-3 flex items-center justify-center gap-1">
              <button type="button" aria-label={t("Halaman sebelumnya", "Previous page")} disabled={page === 0} onClick={() => setPage(page - 1)}
                className="flex h-11 w-9 shrink-0 items-center justify-center text-muted hover:text-ink disabled:opacity-30"><ChevronLeft size={18} /></button>
              <div className="flex min-w-0 gap-1.5 overflow-x-auto p-1">
                {pages.map((p, i) => (
                  <button type="button" key={p.id} onClick={() => setPage(i)} aria-label={t("Halaman {n}", "Page {n}", { n: i + 1 })} aria-current={i === page ? "true" : undefined}
                    className={`h-11 w-11 shrink-0 overflow-hidden rounded-md border ${i === page ? "border-accent ring-2 ring-accent" : "border-line opacity-75 hover:opacity-100"}`}>
                    {p.video ? <span className="text-xs">{i + 1}</span> : <SmallImg url={p.url} className="h-full w-full object-cover" />}</button>
                ))}
              </div>
              <button type="button" aria-label={t("Halaman seterusnya", "Next page")} disabled={page >= pages.length - 1} onClick={() => setPage(page + 1)}
                className="flex h-11 w-9 shrink-0 items-center justify-center text-muted hover:text-ink disabled:opacity-30"><ChevronRight size={18} /></button>
            </div>
          )}
        </div>
        <Card className="p-4">
          <div className="flex flex-wrap items-center gap-x-4 gap-y-1 border-b border-line pb-1">
            {plats.map((p) => (
              <button type="button" key={p} onClick={() => setPlat(p)} aria-pressed={p === plat}
                className={`min-h-[44px] border-b-2 text-[13px] font-semibold lg:min-h-[32px] ${p === plat ? "border-accent text-ink" : "border-transparent text-muted hover:text-ink"}`}>{PLAT_LABEL[p] || p}</button>
            ))}
            <span className="ml-auto text-[12px] tabular-nums text-muted">{t("{n} aksara", "{n} characters", { n: charLen(caption) })}</span>
          </div>
          <p className="mt-3 whitespace-pre-wrap text-sm leading-relaxed [overflow-wrap:anywhere]" data-desk-caption>{caption || <span className="text-muted">{t("Tiada kapsyen untuk saluran ini.", "No caption for this channel.")}</span>}</p>
        </Card>
      </section>

      <aside className="min-w-0 space-y-4" aria-label={t("Semakan dan keputusan", "Checks and decision")}>
        <div>
          <p className="flex items-center gap-2 text-[12px] text-muted"><span className="tabular-nums">{at + 1} / {total}</span>
            <span className="ml-auto flex">
              <button type="button" onClick={() => step(-1)} aria-label={t("Post sebelumnya", "Previous post")} className="flex h-11 w-11 items-center justify-center hover:text-ink lg:h-8 lg:w-8"><ChevronLeft size={16} /></button>
              <button type="button" onClick={() => step(1)} aria-label={t("Post seterusnya", "Next post")} className="flex h-11 w-11 items-center justify-center hover:text-ink lg:h-8 lg:w-8"><ChevronRight size={16} /></button>
            </span></p>
          <h2 className="text-lg leading-snug [overflow-wrap:anywhere]">{post.hook || t("(tiada cangkuk)", "(no hook)")}</h2>
          <p className="mt-1 text-[12.5px] text-muted">{[post.date ? `${fmtDate(post.date)} ${post.slot || ""}`.trim() : t("tiada slot", "no slot"), post.domain || post.angle, lang.toUpperCase()].filter(Boolean).join(" · ")}</p>
        </div>
        <ul className="space-y-3 text-[13px]" data-desk-checks>
          {checks.map((c) => {
            const [Icon, tone] = ICON[c.state];
            return (
              <li key={c.key} data-state={c.state} className="grid grid-cols-[18px_minmax(0,1fr)] gap-2">
                <Icon size={16} className={`mt-0.5 ${tone}`} aria-label={c.state === "ok" ? t("Lulus", "Passed") : c.state === "stop" ? t("Menyekat", "Blocks") : t("Nota", "Note")} />
                <span><span className="font-medium">{c.title}</span><span className={`line-clamp-3 text-[12px] [overflow-wrap:anywhere] ${c.state === "stop" ? "text-danger" : "text-muted"}`}>{c.detail}</span></span>
              </li>
            );
          })}
        </ul>
        {stops.length > 0 && (
          <ul className="space-y-1.5 rounded-tile bg-danger/10 p-3 text-[12.5px] text-danger" data-desk-stops>
            {stops.map((f, i) => { const w = flagWords(f, uiLang); return <li key={i} className="[overflow-wrap:anywhere]"><b>{w.where}</b>: {w.msg}</li>; })}
          </ul>
        )}
        {notes.length > 0 && (
          <details className="text-[12.5px] text-muted"><summary className="min-h-[44px] cursor-pointer py-3 lg:min-h-0 lg:py-0">{t("{n} nota, tidak menyekat", ["{n} note, not blocking", "{n} notes, not blocking"], { n: notes.length })}</summary>
            <ul className="mt-2 space-y-1.5">{notes.map((f, i) => { const w = flagWords(f, uiLang); return <li key={i} className="[overflow-wrap:anywhere]"><b>{w.where}</b>: {w.msg}</li>; })}</ul></details>
        )}
        {revising && <p className="rounded-tile bg-surface-2 p-3 text-[12.5px]">{t("Semasa sedang menulis semula post ini.", "Semasa is rewriting this post.")}</p>}
      </aside>

      {/* the decision: on a phone or tablet it stays on screen above the tab bar while the page and caption scroll; on a wide screen it
          follows the reader down the right column. It rests over the checks when they are longer than the screen, so it is always solid.
          The forms open inside it, so they are never behind it. */}
      <div className="sticky z-10 -mx-4 space-y-2 border-t border-line bg-surface px-4 py-3 md:mx-0 md:px-0 md:bg-bg xl:top-24 xl:self-start xl:rounded-tile xl:mb-4 xl:border xl:bg-surface xl:p-3"
        style={{ bottom: "var(--tabbar-h, 0px)" }} data-desk-actions>
        {form === "revise" && review.blocking > 0 && !revising && "revise_state" in post && (
          <Button size="sm" variant="soft" disabled={busy} onClick={askFix} data-desk-fix>{t("Betulkan perkara yang menyekat", "Fix what blocks it")}</Button>
        )}
        {form && <PostWorkflow key={form} only={form} post={post} dirty={false} locked={false} mediaById={media.byId} user={user} onToast={onToast} onChanged={onChanged}
          rejecting={form === "reject"} onRejecting={(v) => setForm(v ? "reject" : "")} />}
        {review.blocking > 0 && <p className="text-[12.5px] text-danger xl:hidden">{t("{n} perkara menyekat. Butirannya di bawah kapsyen.", ["{n} item blocks it. Details are under the caption.", "{n} items block it. Details are under the caption."], { n: review.blocking })}</p>}
        {review.riskFacts.length > 0 ? (risking
          ? <Button variant="danger" className="min-h-[44px] w-full justify-center" disabled={busy || !state.checked || revising} data-desk-risk-yes onClick={() => { setRisking(false); approve(true); }}>{t("Ya, luluskan dengan risiko", "Yes, approve with risk")}</Button>
          : <Button variant="soft" className="min-h-[44px] w-full justify-center" disabled={busy || !state.checked || revising} data-desk-risk onClick={() => setRisking(true)}>{t("Luluskan dengan risiko…", "Approve with risk…")}</Button>)
          : <Button className="min-h-[44px] w-full justify-center" disabled={!can} data-desk-approve onClick={() => approve()} title={review.blocking ? t("Selesaikan perkara yang menyekat dahulu", "Resolve what blocks it first") : review.goesTo}>
            <Check size={15} /> {t("Luluskan", "Approve")} <kbd className="hidden rounded border border-current/30 px-1.5 text-[11px] opacity-80 xl:inline">A</kbd></Button>}
        <div className="grid grid-cols-3 gap-2 text-[13px]">
          {[["revise", t("Minta baiki", "Ask to fix"), () => setForm(form === "revise" ? "" : "revise")],
            ["edit", t("Sunting", "Edit"), () => onEdit(post.id)],
            ["reject", t("Tolak", "Reject"), () => setForm(form === "reject" ? "" : "reject")]].map(([k, l, go]) => (
            <button type="button" key={k} onClick={go} disabled={busy} data-desk-action={k} aria-expanded={k === "edit" ? undefined : form === k}
              className={`min-h-[44px] whitespace-nowrap rounded-tile border border-line px-1 hover:bg-surface-2 disabled:opacity-50 xl:min-h-[36px] ${form === k ? "bg-surface-2" : ""} ${k === "reject" ? "text-danger" : ""}`}>{l}</button>
          ))}
        </div>
        <p className="hidden pt-1 text-[12px] text-muted xl:block"><kbd className="rounded border border-line px-1.5">J</kbd> <kbd className="rounded border border-line px-1.5">K</kbd> {t("tukar post", "change post")}</p>
      </div>
      <ImageLightbox {...lb.props} />
    </div>
  );
}
