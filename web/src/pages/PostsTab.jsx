import { useEffect, useMemo, useRef, useState } from "react";
import { motion } from "framer-motion";
import { AlertTriangle, Briefcase, Megaphone, ShieldOff, Timer, Trash2 } from "lucide-react";
import { fadeUp } from "../design/motion";
import { useLang } from "../lib/i18n";
import { opensAt, publishingOn } from "../lib/publishing";
import { hardCount, langOf, scan, scanMedia, textOf, platformsOf } from "../lib/compliance";
import PostEditor from "../components/PostEditor";
import ReviewDesk from "../components/ReviewDesk";
import IdeaComposer from "../components/IdeaComposer";
import ScheduleView from "../components/ScheduleView";
import SlotCheck from "../components/SlotCheck";
import StatusDot from "../components/StatusDot";
import { TABLES, errText, supabase } from "../lib/SupabaseClient";
import { deleteCheck } from "../lib/postDelete";
import { fmtLeft, isPastDue, purgeLeftMs, refOf } from "../lib/slots";
import { fmtDate } from "../lib/billing";
import Button from "../components/ui/Button";
import Card from "../components/ui/Card";
import ViewToggle, { TBODY, TD, TH, THEAD, TR, TableFrame, useView } from "../components/ViewToggle";
import SmallImg from "../components/SmallImg";

const tabsOf = (t) => [["draft", t("Draf", "Drafts")], ["approved", t("Diluluskan", "Approved")], ["scheduled", t("Dijadualkan", "Scheduled")],
  ["posted", t("Diterbitkan", "Published")], ["archived", t("Arkib", "Archive")], ["rejected", t("Ditolak", "Rejected")],
  ["schedule", t("Jadual", "Schedule")], ["slotcheck", t("Semakan slot", "Slot check")]];
// a published post is archived (and compacted) by the publisher 24 hours after it went out (supabase/010_archive.sql)
const bucketOf = (p) => (p.status === "posted" && p.archived_at ? "archived" : p.status);
const TONE = { draft: "bg-surface-2 text-muted", approved: "bg-ok/10 text-ok", scheduled: "bg-accent/10 text-accent",
  posted: "bg-ink text-bg", archived: "bg-surface-2 text-muted", rejected: "bg-surface-2 text-muted line-through" };

/** The caption after its hook, on one line: the card shows the hook as its title and these words under it. */
function previewOf(caption, hook) {
  let c = String(caption || "").trim();
  const h = String(hook || "").trim();
  if (h && c.startsWith(h)) c = c.slice(h.length).replace(/^[\s.,:;!?…—–-]+/, "");   // the hook's own full stop goes with it
  return c.replace(/\s+/g, " ").trim();
}

function Thumb({ pic, small, stream }) {
  const size = small ? "h-12 w-12" : "h-16 w-16";
  // no picture yet: the stream's mark, so a card still says at a glance which voice it is in
  if (!pic) {
    const Icon = stream === "linkedin" ? Briefcase : Megaphone;
    return <span className={`${size} flex shrink-0 items-center justify-center rounded-tile bg-surface-2 text-muted`} aria-hidden="true"><Icon size={small ? 16 : 20} /></span>;
  }
  return pic.type === "video"
    ? <video src={pic.generated_media_url} className={`${size} shrink-0 rounded-tile bg-black object-cover`} muted />
    : <SmallImg url={pic.generated_media_url} className={`${size} shrink-0 rounded-tile object-cover`} />;
}

/* `stream`: the page is for one stream (Wan, 16 Nov 2026: LinkedIn has its own segment, and Bank post shows ws.regulab only).
   Everything on it, the counts, the list, the Schedule and the slot check, then reads that stream's posts and nothing else, and
   there is no stream to choose. Without it the page shows both, as before. */
export default function PostsTab({ posts, media, log, brand, user, settings, onToast, focusId, setFocusId, stream = "", at = null, onArrived }) {
  const { lang: uiLang, t } = useLang();
  const [status, setStatus] = useState("draft");
  const [listView, setListView] = useView("post");
  // the drafts open on the review desk (Wan, 23 Dec 2026: "Build direction A"); the card list and the table stay one press away, and
  // the choice is remembered apart from the other tabs, which have no desk
  const [draftView, setDraftView] = useView("post.draft", "desk");
  const [picked, setPicked] = useState(null);
  const desk = status === "draft" && draftView === "desk";
  // opened from Papan on one tab, or on one draft: that draft is picked on the desk, or opened in the editor when the drafts are cards
  useEffect(() => {
    if (!at) return;
    setFocusId(null); setStatus(at.status);
    if (at.pick) { if (draftView === "desk") setPicked(at.pick); else setFocusId(at.pick); }
    onArrived?.();
  }, [at]); // eslint-disable-line react-hooks/exhaustive-deps
  const compact = desk || status === "schedule";       // the desk and the schedule are work screens: a short heading, no intro
  const view = status === "draft" ? draftView : listView;
  const [pickedStream, setStreamF] = useState("all");
  const streamF = stream || pickedStream;
  const li = stream === "linkedin";
  const rows = useMemo(() => (stream ? posts.rows.filter((p) => (p.stream || "regulab") === stream) : posts.rows), [posts.rows, stream]);
  const [slotIdea, setSlotIdea] = useState(null);     // an empty Schedule slot being written for (kept stable while open)
  const mediaById = useMemo(() => Object.fromEntries(media.rows.map((m) => [m.id, m])), [media.rows]);

  // Move to the opened post's tab once per opening. It used to run on every change to posts.rows, so any live update
  // (the worker attaching a picture) threw Wan back from the tab he had just chosen, and closed an editor with unsaved
  // typing. A post opened before it has loaded (fresh from an idea) is still followed when it arrives.
  const followed = useRef(null);
  useEffect(() => {
    if (!focusId) { followed.current = null; return; }
    if (followed.current === focusId) return;
    const p = rows.find((r) => r.id === focusId);
    if (p) { setStatus(bucketOf(p)); followed.current = focusId; }
  }, [focusId, rows]);
  // the post opened from a row or a card is edited at the top of the list: bring it into view
  useEffect(() => {
    if (!focusId) return;
    const id = window.setTimeout(() => document.getElementById("post-editor")?.scrollIntoView({ behavior: "smooth", block: "start" }), 50);
    return () => window.clearTimeout(id);
  }, [focusId]);

  const counts = useMemo(() => {
    const c = {};
    for (const p of rows) c[bucketOf(p)] = (c[bucketOf(p)] || 0) + 1;
    return c;
  }, [rows]);
  const mediaFor = useMemo(() => ({ rows: media.rows, byId: mediaById }), [media.rows, mediaById]);
  const shown = rows.filter((p) => bucketOf(p) === status && (streamF === "all" || (p.stream || "regulab") === streamF))
    .sort((a, b) => `${a.date || "9"}${a.slot || ""}`.localeCompare(`${b.date || "9"}${b.slot || ""}`));
  const publishing = settings.publishing || {};
  const live = publishingOn(publishing);
  const opens = opensAt(publishing);
  // Delete from the list (Wan, 26 Oct 2026: "for idea and post, add button delete in table or in card"). The editor had the only one,
  // an icon at its foot. A draft or a rejected post goes at once; an approved one goes back to draft first (the database refuses to
  // delete it otherwise); one the publisher has scheduled or sent, or one already delivered to a channel, cannot be deleted here.
  const [deleting, setDeleting] = useState("");
  async function removePost(p) {
    const chk = deleteCheck(p);
    if (!chk.ok) return;
    const ask = chk.backToDraft
      ? t("Padam post ini? Ia sudah diluluskan: ia dikembalikan ke draf dahulu dan kelulusan hilang.", "Delete this post? It is approved: it goes back to draft first and the approval is lost.")
      : t("Padam post ini? Ia tidak boleh dikembalikan.", "Delete this post? This cannot be undone.");
    if (!window.confirm(ask)) return;
    setDeleting(p.id);
    try {
      if (chk.backToDraft) {
        const back = await supabase.from(TABLES.posts).update({ status: "draft" }).eq("id", p.id).eq("status", "approved").select("id");
        if (back.error) throw new Error(errText(back.error));
        if (!(back.data || []).length) throw new Error(t("Post ini berubah sementara itu: tidak dipadam.", "This post changed meanwhile: not deleted."));
      }
      const { error } = await supabase.from(TABLES.posts).delete().eq("id", p.id).in("status", ["draft", "rejected"]);
      if (error) throw new Error(errText(error));
      if (focusId === p.id) setFocusId(null);
      onToast(t("Post dipadam.", "Post deleted."), "info");
      posts.reload(); media.reload();
    } catch (e) { onToast(e.message || String(e), "danger"); } finally { setDeleting(""); }
  }
  const deleteButton = (p, { icon = false } = {}) => {
    const chk = deleteCheck(p);
    if (icon) return (
      <button type="button" disabled={!chk.ok || deleting === p.id} data-post-delete
        aria-label={t("Padam post ini", "Delete this post")}
        title={chk.ok ? t("Padam post ini", "Delete this post") : t(chk.why[0], chk.why[1])}
        onClick={(e) => { e.stopPropagation(); removePost(p); }}
        className="inline-flex h-11 w-11 shrink-0 items-center justify-center rounded-pill text-muted transition hover:bg-danger/10 hover:text-danger disabled:cursor-not-allowed disabled:opacity-40 lg:h-8 lg:w-8">
        <Trash2 size={15} />
      </button>
    );
    return (
      <Button size="sm" variant="danger" disabled={!chk.ok || deleting === p.id} data-post-delete
        title={chk.ok ? t("Padam post ini", "Delete this post") : t(chk.why[0], chk.why[1])}
        onClick={(e) => { e.stopPropagation(); removePost(p); }}>
        <Trash2 size={12} /> {t("Padam", "Delete")}
      </Button>
    );
  };

  const summary = (p) => {
    const lang = langOf(p);
    const first = textOf(p, platformsOf(p)[0], lang);
    const pics = (p.media_ids || []).map((id) => mediaById[id]).filter((m) => m && m.status === "done");
    return {
      pics, label: (tabsOf(t).find(([v]) => v === bucketOf(p)) || [null, p.status])[1],
      // LinkedIn has one channel, itself: naming it again read "LinkedIn · A · linkedin"
      forText: `${p.stream === "linkedin" ? "LinkedIn" : "ws.regulab"}${p.domain ? ` · ${p.domain}` : ""}${p.angle ? ` · ${p.angle}` : ""}${p.pillar ? ` · ${p.pillar}` : ""}${p.stream !== "linkedin" && (p.channels || []).length ? ` · ${p.channels.join(" + ")}` : ""}`,
      hook: p.hook || first.split("\n")[0] || t("(tiada kapsyen)", "(no caption)"),
      preview: previewOf(first, p.hook || first.split("\n")[0]),
      when: p.date ? `${fmtDate(p.date)} ${p.slot || ""} MYT`.replace("  ", " ") : "",
      hard: hardCount(scan({ ...p, media: pics.map(scanMedia) }, brand.regulab, brand.regulab.schedule, settings.bahasa?.indo)),
      ref: refOf(p, brand), late: isPastDue(p), purge: purgeLeftMs(p),
    };
  };

  return (
    <main className={`mx-auto max-w-page px-4 pb-20 sm:px-6 ${compact ? "pt-5" : "pt-10"}`}>
      <motion.div variants={fadeUp} initial="hidden" animate="show">
        <p className="text-[13px] font-semibold text-accent" data-post-stream={stream || "all"}>{li ? "Post · LinkedIn" : stream ? "Post · ws.regulab" : "Post"}</p>
        <h1 className={`leading-tight ${compact ? "mt-1 text-2xl" : "mt-2 text-3xl sm:text-4xl"}`}>{status === "schedule" ? t("Jadual siaran", "Posting schedule") : t("Satu pintu: kelulusan anda.", "One gate: your approval.")}</h1>
        {li && !compact && (
          <p className="mt-3 max-w-2xl text-sm text-muted">
            {t("Post LinkedIn anda sendiri: ditulis dalam English atas nama anda sebagai ahli kimia, tanpa jenama ws.regulab pada kad. Post ws.regulab ada di Kandungan → Bank post.",
              "Your own LinkedIn posts: written in English under your name as a chemist, with no ws.regulab branding on the card. ws.regulab posts are in Content → Post bank.")}
          </p>
        )}
        <p className={`mt-3 hidden max-w-2xl text-sm text-muted ${compact ? "" : "sm:block"}`}>
          {t("Setiap draf disemak dengan peraturan yang sama seperti Studio (tiada CTA, tiada laman web dalam kapsyen, "
            + "tiada sumber media sosial, BM Malaysia). Hanya post yang anda luluskan akan dihantar.",
          "Every draft is checked against the same rules as Studio (no CTA, no website in a caption, "
            + "no social media source, Malaysian BM). Only posts you approve are sent.")}
        </p>
      </motion.div>

      {!live && (
        <p className="mt-5 flex items-start gap-2 rounded-tile border border-warn/40 bg-warn/10 p-3 text-sm text-ink">
          <ShieldOff size={16} className="mt-0.5 shrink-0 text-warn" />
          {opens && !publishing.paused ? (
            uiLang === "en" ? (
              <span><b>Publishing opens by itself on {new Date(opens).toLocaleString("en-GB", { timeZone: "Asia/Kuala_Lumpur", dateStyle: "medium", timeStyle: "short" })} MYT.</b> Until
                then the publisher is a dry run: it records what it <i>would</i> send (see the log in each post) and sends nothing.</span>
            ) : (
              <span><b>Penerbitan dibuka sendiri pada {new Date(opens).toLocaleString("ms-MY", { timeZone: "Asia/Kuala_Lumpur", dateStyle: "medium", timeStyle: "short" })} MYT.</b> Sebelum
                itu penerbit hanya cubaan kering: ia merekod apa yang <i>akan</i> dihantar (lihat log dalam setiap post) dan tidak menghantar apa-apa.</span>
            )
          ) : uiLang === "en" ? (
            <span><b>Publishing is off.</b> Semasa sends nothing to Buffer or LinkedIn. The publisher runs
              as a dry run and records what it <i>would</i> send (see the log in each post). It can only be
              switched on in the Supabase SQL editor.</span>
          ) : (
            <span><b>Penerbitan dimatikan.</b> Semasa tidak menghantar apa-apa ke Buffer atau LinkedIn. Penerbit berjalan
              sebagai cubaan kering dan merekod apa yang <i>akan</i> dihantar (lihat log dalam setiap post). Ia hanya boleh
              dihidupkan di Supabase SQL editor.</span>
          )}
        </p>
      )}

      <div className={`${compact ? "mt-4" : "mt-6"} flex flex-wrap items-center justify-between gap-2`}>
        {/* one row that scrolls sideways on a phone (seven 44 px pills wrapped to two rows above the list) */}
        <div className="-mx-4 flex w-[calc(100%+2rem)] gap-2 overflow-x-auto px-4 text-xs sm:mx-0 sm:w-auto sm:flex-wrap sm:overflow-visible sm:px-0">
          {tabsOf(t).map(([v, l]) => (
            <button key={v} onClick={() => setStatus(v)} aria-pressed={status === v}
              className={`min-h-[44px] shrink-0 whitespace-nowrap rounded-pill px-3 py-1.5 lg:min-h-0 ${status === v ? "bg-ink text-bg" : "bg-surface-2 text-muted"}`}>
              {l} {counts[v] ? `· ${counts[v]}` : ""}
            </button>
          ))}
        </div>
        {status !== "schedule" && status !== "slotcheck" && (
          <div className="flex items-center gap-2">
            {!stream && (
              <select value={streamF} onChange={(e) => setStreamF(e.target.value)} aria-label={t("Aliran", "Stream")}
                className="rounded-pill border border-line bg-surface px-3 py-1.5 text-xs">
                <option value="all">{t("Semua", "All")}</option><option value="regulab">ws.regulab</option><option value="linkedin">LinkedIn</option>
              </select>
            )}
            <ViewToggle view={view} setView={status === "draft" ? setDraftView : setListView} desk={status === "draft"} />
          </div>
        )}
      </div>
      {status === "rejected" && shown.length > 0 && (
        <p className="mt-3 text-[12px] text-muted">{t("Post ditolak dipadam sendiri 72 jam selepas ditolak (kecuali yang ada rekod penghantaran). Pulihkan sebelum itu jika perlu.",
          "A rejected post deletes itself 72 hours after it was rejected (except one with a delivery record). Restore it before then if needed.")}</p>
      )}
      {posts.error && <p className="mt-4 rounded-tile bg-danger/10 p-3 text-sm text-danger">{posts.error}</p>}

      {status === "schedule" && (
        <ScheduleView posts={rows} brand={brand} onToast={onToast} onChanged={() => posts.reload()} lockStream={stream}
          onOpen={(id) => { const p = rows.find((r) => r.id === id); if (p) setStatus(bucketOf(p)); setFocusId(id); }}
          onNewIdea={setSlotIdea} />
      )}
      {status === "slotcheck" && (
        <SlotCheck posts={rows} onReload={() => posts.reload()} lockStream={stream}
          onOpen={(id) => { const p = rows.find((r) => r.id === id); if (p) setStatus(bucketOf(p)); setFocusId(id); }} />
      )}
      <IdeaComposer open={Boolean(slotIdea)} onClose={() => setSlotIdea(null)} trend={null} position={slotIdea} user={user} brand={brand} defaultStream={stream || "regulab"}
        onToast={onToast} onDone={() => posts.reload()} />
      {status !== "schedule" && status !== "slotcheck" && !desk && !shown.length && !posts.loading && (
        <p className="mt-4 rounded-card border border-dashed border-line p-10 text-center text-sm text-muted">{t("Tiada post di sini.", "No posts here.")}</p>
      )}
      {/* the post being edited opens above the list in either view */}
      {shown.filter((p) => p.id === focusId).map((p) => (
        <Card key={p.id} id="post-editor" className="mt-4 scroll-mt-32 p-4 ring-2 ring-accent/40">
          <PostEditor post={p} posts={posts.rows} mediaById={mediaById} mediaRows={media.rows} log={log.rows} brand={brand} user={user}
            indoExtra={settings.bahasa?.indo}
            onToast={onToast} onChanged={() => { posts.reload(); media.reload(); }} onClose={() => setFocusId(null)} />
        </Card>
      ))}
      {desk && !posts.loading && !shown.some((p) => p.id === focusId) && (
        <ReviewDesk drafts={shown} posts={posts.rows} media={mediaFor} brand={brand} settings={settings} user={user} picked={picked} setPicked={setPicked}
          onToast={onToast} onChanged={() => { posts.reload(); media.reload(); }} onEdit={(id) => { setPicked(id); setFocusId(id); }} />
      )}
      {status === "schedule" || status === "slotcheck" || desk ? null : view === "table" && shown.length > 0 ? (
        <div className="mt-4">
          <TableFrame label={t("Post", "Posts")}>
            <thead className={THEAD}>
              <tr>
                <th className={`${TH} w-8`}><span className="sr-only">{t("Semakan slot", "Slot check")}</span></th>
                <th className={TH}>{t("Gambar", "Picture")}</th>
                <th className={TH}>Status</th>
                <th className={TH}>{t("Slot", "Slot")}</th>
                <th className={TH}>{t("Untuk", "For")}</th>
                <th className={`${TH} w-[36%]`}>{t("Cangkuk", "Hook")}</th>
                <th className={TH}>{t("Semakan", "Checks")}</th>
                <th className={TH}><span className="sr-only">{t("Tindakan", "Actions")}</span></th>
              </tr>
            </thead>
            <tbody className={TBODY}>
              {shown.map((p) => {
                const s = summary(p);
                return (
                  <tr key={p.id} onClick={() => setFocusId(p.id)} className={`${TR} cursor-pointer hover:bg-surface-2/50 ${focusId === p.id ? "bg-accent/5" : ""}`}>
                    <td className={TD} data-label={t("Semakan slot", "Slot check")}><StatusDot post={p} /></td>
                    <td className={TD} data-label={t("Gambar", "Picture")}><Thumb pic={s.pics[0]} small stream={p.stream} /></td>
                    <td className={TD} data-label="Status"><span className={`whitespace-nowrap rounded-pill px-2 py-0.5 text-[11px] ${TONE[bucketOf(p)]}`}>{s.label}</span></td>
                    <td className={`${TD} whitespace-nowrap text-[12px] text-muted`} data-label={t("Slot", "Slot")}>{p.date ? `${fmtDate(p.date)} ${p.slot || ""}` : t("tiada slot", "no slot")}
                      {s.ref && <span className="block text-[10.5px]">{s.ref}</span>}
                      {s.late && <span className="block text-danger">{t("slot sudah lepas", "slot passed")}</span>}
                      {s.purge !== null && <span className="block">{t("dipadam dalam {x}", "deleted in {x}", { x: fmtLeft(s.purge) })}</span>}</td>
                    <td className={`${TD} text-[12px] text-muted`} data-label={t("Untuk", "For")}>{s.forText}</td>
                    <td className={`${TD} [overflow-wrap:anywhere]`} data-label={t("Cangkuk", "Hook")}><button type="button" className="text-left font-medium leading-snug hover:text-accent" onClick={() => setFocusId(p.id)}>
                      <span className="line-clamp-2">{s.hook}</span></button></td>
                    <td className={`${TD} whitespace-nowrap text-[12px] ${s.hard ? "text-danger" : "text-ok"}`} data-label={t("Semakan", "Checks")}>
                      {s.hard ? `■ ${t("{n} sekatan", "{n} blocking", { n: s.hard })}` : t("✓ lulus", "✓ passed")}</td>
                    <td className={TD} data-label={t("Tindakan", "Actions")}>{deleteButton(p, { icon: true })}</td>
                  </tr>
                );
              })}
            </tbody>
          </TableFrame>
        </div>
      ) : (
        <div className="mt-4 space-y-3">
          {shown.filter((p) => p.id !== focusId).map((p) => {
            const s = summary(p);
            return (
              <Card key={p.id} className="flex min-w-0 items-start gap-1 p-4">
                <button type="button" className="flex min-w-0 flex-1 items-start gap-3 text-left" onClick={() => setFocusId(p.id)}>
                  <Thumb pic={s.pics[0]} stream={p.stream} />
                  <span className="min-w-0 flex-1">
                    <span className="flex flex-wrap items-center gap-2 text-[11px] text-muted">
                      <StatusDot post={p} />
                      <span className={`rounded-pill px-2 py-0.5 ${TONE[bucketOf(p)]}`}>{s.label}</span>
                      <span>{s.forText}</span>
                      <span>{s.when || t("tiada slot", "no slot")}{s.ref ? ` · ${s.ref}` : ""}</span>
                      {s.late && <span className="flex items-center gap-1 text-danger"><AlertTriangle size={11} /> {t("slot sudah lepas", "slot passed")}</span>}
                      {s.purge !== null && <span className="flex items-center gap-1"><Timer size={11} /> {t("dipadam dalam {x}", "deleted in {x}", { x: fmtLeft(s.purge) })}</span>}
                      <span className={s.hard ? "text-danger" : "text-ok"}>{s.hard ? `■ ${t("{n} sekatan", "{n} blocking", { n: s.hard })}` : t("✓ semakan lulus", "✓ checks passed")}</span>
                    </span>
                    <span className="mt-1 line-clamp-2 [overflow-wrap:anywhere] font-display text-[16px] leading-snug">{s.hook}</span>
                    {s.preview && <span className="mt-1 line-clamp-2 [overflow-wrap:anywhere] text-sm text-muted">{s.preview}</span>}
                  </span>
                </button>
                {deleteButton(p, { icon: true })}
              </Card>
            );
          })}
        </div>
      )}
    </main>
  );
}
