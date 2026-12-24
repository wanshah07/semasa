import { useEffect, useMemo, useRef, useState } from "react";
import { CornerDownLeft, FileText, Lightbulb, Search, X } from "lucide-react";
import { useLang } from "../lib/i18n";
import { fmtDate } from "../lib/billing";
import { segmentOf, tabsOf } from "../lib/tabs";
import { domainName } from "../lib/domainWords";
import { reviewQueue } from "../lib/postReview";
import { ideaItem, pageItem, postItem, search } from "../lib/quickSearch";
import { standing } from "../lib/today";
import Mark, { MARKS } from "./PostMark";

/* One box that finds any page, post or idea (Wan, 24 Dec 2026: "Build the search box"). Ctrl K or ⌘ K, or the box in the top bar. It
   reads the lists App already holds, so opening it fetches nothing. Mounted only while open (App.jsx), so each opening starts clean. */
const IDEA_STATE = { new: ["menunggu", "waiting"], working: ["sedang ditulis", "being written"], drafted: ["draf siap", "drafted"], error: ["gagal", "failed"], rejected: ["ditolak", "rejected"] };

export default function QuickSearch({ tab, posts, ideas, onClose, onPage, onPost, onIdea }) {
  const { t, lang } = useLang();
  const [q, setQ] = useState("");
  const [at, setAt] = useState(0);
  const input = useRef(null);
  const list = useRef(null);
  const close = useRef(onClose);
  close.current = onClose;

  const pages = useMemo(() => {
    const bm = Object.fromEntries(tabsOf((x) => x).map((p) => [p.id, p.label])), en = Object.fromEntries(tabsOf((x, y) => y ?? x).map((p) => [p.id, p.label]));
    // the schedules are inside the post pages, and they are what the word "jadual" means here
    const more = [{ id: "post", go: { stream: "regulab", status: "schedule" }, label: t("Jadual ws.regulab", "ws.regulab schedule"), words: "jadual schedule kalendar calendar slot minggu week" },
      { id: "li-post", go: { stream: "linkedin", status: "schedule" }, label: t("Jadual LinkedIn", "LinkedIn schedule"), words: "jadual schedule kalendar calendar slot minggu week" }];
    const byId = Object.fromEntries(tabsOf(t).map((p) => [p.id, p]));
    return [...tabsOf(t).map((p) => pageItem(p, `${bm[p.id]} ${en[p.id]}`)), ...more.map((p) => pageItem({ ...p, icon: byId[p.id].icon, key: `${p.id}-jadual` }))];
  }, [t]);
  const items = useMemo(() => [...pages, ...posts.map(postItem), ...ideas.map(ideaItem)], [pages, posts, ideas]);
  // nothing typed yet: the drafts that must be approved next, then the places Wan opens most
  const start = useMemo(() => {
    const next = reviewQueue(posts.filter((p) => p.status === "draft")).filter((g) => g.by).flatMap((g) => g.posts).slice(0, 3).map(postItem);
    const daily = ["papan", "post", "idea", "isu", "chat"].map((id) => pages.find((p) => p.id === id && !p.row.go)).filter((p) => p && p.id !== tab);
    const sched = pages.find((p) => p.row.go?.stream === "regulab");
    return [...(next.length ? [{ kind: "post", items: next, total: next.length, next: true }] : []), { kind: "page", items: [...daily, sched], total: daily.length + 1 }];
  }, [posts, pages, tab]);
  const typed = q.trim() !== "";
  const groups = useMemo(() => (typed ? search(items, q) : start), [typed, items, q, start]);
  const flat = groups.flatMap((g) => g.items);
  const on = Math.min(at, Math.max(0, flat.length - 1));

  useEffect(() => {
    const back = document.activeElement;
    const overflow = document.body.style.overflow;
    document.body.style.overflow = "hidden";
    input.current?.focus();
    return () => { document.body.style.overflow = overflow; if (back?.isConnected) back.focus?.({ preventScroll: true }); };
  }, []);
  useEffect(() => { list.current?.querySelector('[aria-selected="true"]')?.scrollIntoView({ block: "nearest" }); }, [on, groups]);

  function open(it) {
    if (!it) return;
    // an open post editor holds words nobody saved yet: leaving it from here asks first
    if (document.querySelector("[data-unsaved]") && !window.confirm(t("Ada suntingan yang belum disimpan. Tinggalkan juga?", "There are unsaved edits. Leave anyway?"))) return;
    onClose();
    if (it.kind === "page") onPage(it.row);
    else if (it.kind === "post") onPost(it.row);
    else onIdea(it.row);
  }
  function onKey(e) {
    if (e.key === "Escape") { e.preventDefault(); e.stopPropagation(); close.current(); }
    else if (e.key === "ArrowDown" || e.key === "ArrowUp") { e.preventDefault(); if (flat.length) setAt((on + (e.key === "ArrowDown" ? 1 : flat.length - 1)) % flat.length); }
    else if (e.key === "Enter" && !e.nativeEvent.isComposing) { e.preventDefault(); open(flat[on]); }
    else if (e.key === "Tab") { e.preventDefault(); input.current?.focus(); }    // one control: the arrows choose, Tab never leaves the box
  }

  const NAME = { page: t("Halaman", "Pages"), post: t("Post", "Posts"), idea: "Idea" };
  const meta = (it) => {
    const r = it.row;
    if (it.kind === "page") return segmentOf(t, it.id)?.label !== it.title ? segmentOf(t, it.id)?.label || "" : "";
    const who = r.stream === "linkedin" ? "LinkedIn" : domainName(r.domain, lang) || "ws.regulab";
    if (it.kind === "idea") return [t(...(IDEA_STATE[r.status] || IDEA_STATE.new)), who].join(" · ");
    const word = r.status === "rejected" ? t("ditolak", "rejected") : t(...(MARKS[standing(r)] || MARKS.draft).slice(2));
    return [word, r.date ? `${fmtDate(r.date).slice(0, 5)}${r.slot ? ` ${r.slot}` : ""}` : "", who].filter(Boolean).join(" · ");
  };
  let k = -1;
  return (
    <div className="fixed inset-0 z-[70] flex justify-center bg-ink/40 sm:p-4 sm:pt-[12vh]" data-quick-search
      onMouseDown={(e) => { if (e.target === e.currentTarget) { e.preventDefault(); onClose(); } }}>
      <div role="dialog" aria-modal="true" aria-label={t("Cari dalam Semasa", "Search Semasa")} onKeyDown={onKey}
        className="flex h-dvh w-full flex-col bg-surface pt-[env(safe-area-inset-top,0px)] shadow-lift sm:h-auto sm:max-h-[min(560px,76vh)] sm:max-w-xl sm:self-start sm:rounded-card sm:border sm:border-line sm:pt-0">
        <div className="flex shrink-0 items-center gap-2 border-b border-line pl-4 pr-1.5">
          <Search size={18} aria-hidden="true" className="shrink-0 text-muted" />
          <input ref={input} value={q} onChange={(e) => { setQ(e.target.value); setAt(0); }} role="combobox" aria-expanded="true" aria-controls="qs-list" aria-autocomplete="list"
            aria-activedescendant={flat.length ? `qs-${on}` : undefined} aria-label={t("Cari halaman, post atau idea", "Search pages, posts or ideas")}
            placeholder={t("Cari halaman, post atau idea", "Search pages, posts or ideas")} autoComplete="off" autoCorrect="off" spellCheck={false} enterKeyHint="go"
            className="h-14 min-w-0 flex-1 bg-transparent text-base text-ink outline-none placeholder:text-muted" />
          <button type="button" onClick={onClose} aria-label={t("Tutup", "Close")} className="grid h-11 w-11 shrink-0 place-items-center rounded-full text-muted hover:bg-surface-2 hover:text-ink"><X size={18} /></button>
        </div>
        <div ref={list} id="qs-list" role="listbox" aria-label={t("Hasil", "Results")} className="min-h-0 flex-1 overflow-y-auto overscroll-contain p-2">
          {groups.map((g) => (
            <div key={g.kind} role="group" aria-label={g.next ? t("Luluskan dahulu", "Approve first") : NAME[g.kind]} className="pb-1.5">
              <p aria-hidden="true" className="flex justify-between px-3 pb-1 pt-2 text-xs font-semibold text-muted">
                {g.next ? t("Luluskan dahulu", "Approve first") : NAME[g.kind]}
                {g.total > g.items.length && <span className="font-normal tabular-nums">{t("{a} daripada {b}", "{a} of {b}", { a: g.items.length, b: g.total })}</span>}
              </p>
              {g.items.map((it) => {
                k += 1;
                const i = k;
                const Icon = it.kind === "page" ? it.row.icon : it.kind === "idea" ? Lightbulb : FileText;
                return (
                  <div key={`${it.kind}-${it.row.key || it.id}`} id={`qs-${i}`} role="option" aria-selected={i === on} onClick={() => open(it)} onMouseMove={() => { if (i !== on) setAt(i); }} data-qs={it.kind}
                    className={`flex min-h-[48px] cursor-pointer items-center gap-3 rounded-tile px-3 py-2 sm:min-h-[44px] ${i === on ? "bg-surface-2" : ""}`}>
                    {it.kind === "post" && it.row.status !== "rejected" ? <Mark state={standing(it.row)} size={17} /> : <Icon size={17} aria-hidden="true" className="shrink-0 text-muted" />}
                    <span className="min-w-0 flex-1">
                      <span className={`block text-sm text-ink ${it.kind === "page" ? "truncate" : "line-clamp-2 [overflow-wrap:anywhere] sm:line-clamp-1"}`}>{it.title || t("(tiada tajuk)", "(no title)")}</span>
                      {it.kind !== "page" && <span className="block truncate text-xs tabular-nums text-muted">{meta(it)}</span>}
                    </span>
                    {it.kind === "page" && <span className="shrink-0 text-xs text-muted">{meta(it)}</span>}
                    {i === on && <CornerDownLeft size={14} aria-hidden="true" className="hidden shrink-0 text-muted sm:block" />}
                  </div>
                );
              })}
            </div>
          ))}
          {typed && !flat.length && <p className="px-3 py-10 text-center text-sm text-muted" data-qs-none>
            {t("Tiada padanan untuk “{q}”. Cuba satu perkataan daripada tajuknya.", "Nothing matches “{q}”. Try one word from its title.", { q: q.trim() })}</p>}
        </div>
        <p role="status" className="sr-only">{typed ? t("{n} hasil", ["{n} result", "{n} results"], { n: flat.length }) : ""}</p>
        <p className="hidden shrink-0 gap-4 border-t border-line px-4 py-2 text-xs text-muted sm:flex" aria-hidden="true">
          <span>{t("↑ ↓ pilih", "↑ ↓ choose")}</span><span>{t("Enter buka", "Enter open")}</span><span>{t("Esc tutup", "Esc close")}</span>
        </p>
      </div>
    </div>
  );
}
