import { useMemo, useState } from "react";
import { AlertTriangle, CalendarX, Ellipsis, MoveRight } from "lucide-react";
import { TABLES, errText, supabase } from "../lib/SupabaseClient";
import { releaseSlots } from "../lib/releaseSlots";
import { useLang } from "../lib/i18n";
import { clashes, clearPlan, failedChannels, isPastDue, moveCheck, myt, nextFreeSlot, offRota, refOf, takenSet, trialOf } from "../lib/slots";
import { domainName } from "../lib/domainWords";
import { fmtDate } from "../lib/billing";
import { withDecision } from "../lib/workflow";
import ScheduleMap from "./ScheduleMap";
import Button from "./ui/Button";
import { Modal } from "./ui/Field";
import { DropdownMenu, DropdownMenuContent, DropdownMenuItem, DropdownMenuTrigger } from "@/components/ui/ai-04-utils/dropdown-menu";

/* The Schedule tab: what is wrong first (posts past their slot, two on one slot), then the week (ScheduleMap). An empty slot is a click
   away from an idea written FOR it. Posts whose slot went by are moved in one go, each to the next free position its rota allows,
   re-reading the database first so two tabs never book the same slot. */
export default function ScheduleView({ posts, brand, onOpen, onNewIdea, onToast, onChanged, lockStream = "" }) {
  const { t, lang } = useLang();
  // lockStream: the page shows one stream only (the LinkedIn segment, or Bank post for ws.regulab)
  const streams = useMemo(() => (lockStream ? [lockStream] : ["regulab", "linkedin"]), [lockStream]);
  const [busy, setBusy] = useState(false);
  const [clearing, setClearing] = useState("");          // the stream whose booked slots are about to be cleared, while it is asked
  const mine = posts.filter((p) => streams.includes(p.stream || "regulab"));
  const late = mine.filter((p) => isPastDue(p));
  const off = streams.includes("regulab") ? offRota(posts, brand) : [];
  const clash = clashes(mine).filter((c) => c.date >= myt().date);
  const name = (p) => refOf(p, brand) || p.id.slice(0, 6);
  const plans = useMemo(() => Object.fromEntries(streams.map((s) => [s, clearPlan(posts, s)])), [posts, streams]);

  // Clear every booked slot of a stream (Wan, 26 Oct 2026: "make sure ada button untuk clear semua book slot"): lib/releaseSlots.js. It is
  // in the "…" menu and asks with the numbers in front of you, so nobody clicks it by accident (24 Dec 2026)
  async function clearAll(stream) {
    setBusy(true);
    const { error, freed, stuck } = await releaseSlots(stream);
    setBusy(false); setClearing("");
    if (error) return onToast(errText(error), "danger");
    onToast(t("{f} slot dilepaskan{s}.", "{f} slot(s) released{s}.", { f: freed, s: stuck ? t("; {n} tidak dapat dilepaskan", "; {n} could not be released", { n: stuck }) : "" }), stuck ? "warn" : "ok");
    onChanged();
  }

  async function bumpAll() {
    if (!late.length) return;
    setBusy(true);
    const { data, error } = await supabase.from(TABLES.posts).select("id,stream,status,date,slot").in("stream", streams).neq("status", "rejected");
    if (error) { setBusy(false); return onToast(errText(error), "danger"); }
    const takenBy = Object.fromEntries(streams.map((s) => [s, takenSet(data || [], s)]));
    let moved = 0, stuck = 0;
    for (const p of [...late].sort((a, b) => `${a.date}${a.slot}`.localeCompare(`${b.date}${b.slot}`))) {
      const stream = p.stream || "regulab", taken = takenBy[stream];
      const pos = nextFreeSlot({ posts: [], taken, brand, stream, domain: p.domain });
      if (!pos) { stuck++; continue; }
      const patch = { date: pos.date, slot: pos.slot, ...("decisions" in p ? { decisions: withDecision(p, "moved", `from ${p.date} ${p.slot}: the slot had passed`) } : {}) };
      // only while it is still the post it was: a post approved, sent or edited meanwhile is left alone
      const res = await supabase.from(TABLES.posts).update(patch).eq("id", p.id).eq("date", p.date).eq("slot", p.slot)
        .in("status", ["draft", "approved"]).select("id");
      if (res.error || !(res.data || []).length) { stuck++; continue; }
      taken.add(`${pos.date} ${pos.slot}`);
      moved++;
    }
    setBusy(false);
    onToast(t("{m} post dipindah ke slot kosong seterusnya{s}.", "{m} post(s) moved to the next free slot{s}.",
      { m: moved, s: stuck ? t("; {n} tidak dapat dipindah", "; {n} could not be moved", { n: stuck }) : "" }), stuck ? "warn" : "ok");
    onChanged();
  }

  // Drag and drop on the map (Wan, 3 Oct 2026). The slot is asked of the DATABASE first, not of the list on screen, which
  // can be a poll behind, so two tabs cannot book one slot; the write itself is also pinned to the post's old position and
  // status, and the database refuses a clash or a duplicate on its own (supabase/026) if this check is ever beaten.
  async function movePost(p, date, slot) {
    const ps = p.stream || "regulab";
    const { data: live, error } = await supabase.from(TABLES.posts).select("id,stream,status,date,slot,hook")
      .eq("stream", ps).neq("status", "rejected").eq("date", date);
    if (error) return onToast(errText(error), "danger");
    const chk = moveCheck({ post: p, date, slot, posts: live || [], brand });
    if (!chk.ok) {
      const by = (chk.by || []).map((x) => x.hook || String(x.id).slice(0, 8)).join(" · ");
      const why = {
        status: t("Post ini sudah dijadualkan atau diterbitkan: Buffer memegang masanya, jadi ia tidak boleh dipindah di sini.", "This post is already scheduled or posted: Buffer holds its time, so it cannot be moved here."),
        published: t("Sebahagian post ini sudah diserahkan kepada Buffer atau LinkedIn pada slot ini: Buffer memegang masanya, jadi ia tidak boleh dipindah di sini.",
          "Part of this post is already handed to Buffer or LinkedIn for this slot: Buffer holds its time, so it cannot be moved here."),
        same: t("Post ini memang di slot itu.", "This post is already on that slot."),
        slot: t("{s} bukan salah satu slot lorong ini.", "{s} is not one of this lane's slots.", { s: slot }),
        day: t("Lorong ini tidak menerbitkan pada {d}.", "This lane does not post on {d}.", { d: date }),
        past: t("Slot itu sudah lepas atau terlalu hampir: penerbit tidak akan menghantarnya.", "That slot has passed or is too close: the publisher would never send it."),
        run: t("Slot itu terlalu awal: penerbit hanya menyerahkan post pada 06:20, 11:20 dan 19:20, dan lariannya yang seterusnya ialah {r}. Pilih slot selepas itu.",
          "That slot is too early: the publisher hands posts over only at 06:20, 11:20 and 19:20, and its next run is {r}. Pick a slot after that.", { r: chk.run }),
        taken: t("Slot {d} {s} sudah dipegang oleh: {h}. Satu slot, satu post.", "The slot {d} {s} is already held by: {h}. One post to a slot.", { d: date, s: slot, h: by }),
      }[chk.why];
      return onToast(why, "warn");
    }
    const patch = { date, slot, ...("decisions" in p ? { decisions: withDecision(p, "moved", `from ${p.date} ${p.slot}: dragged on the schedule map`) } : {}) };
    // a half-sent post whose failed channels go again (moveCheck `resend`) may be scheduled: it moves as the status it has
    const res = await supabase.from(TABLES.posts).update(patch).eq("id", p.id).eq("date", p.date).eq("slot", p.slot)
      .in("status", chk.resend ? ["draft", "approved", "scheduled"] : ["draft", "approved"]).select("id,status");
    if (res.error) {
      return onToast(chk.resend && /sudah diserahkan|row-level security/.test(errText(res.error))
        ? t("Pangkalan data menolak pemindahan ini: jalankan supabase/084_resend_failed_channels.sql sekali di SQL editor.",
          "The database refused this move: run supabase/084_resend_failed_channels.sql once in the SQL editor.")
        : errText(res.error), "danger");
    }
    if (!(res.data || []).length) {
      onChanged();
      return onToast(t("Post ini berubah semasa anda menyeretnya (diluluskan, dihantar atau dipindah di tempat lain). Tiada apa-apa dipindah.", "This post changed while you were dragging it (approved, sent or moved elsewhere). Nothing was moved."), "warn");
    }
    const back = p.status === "approved" && res.data[0].status === "draft";
    if (chk.resend && !back) {
      onChanged();
      return onToast(p.status === "draft"
        ? t("Dipindah ke {d} {s}. Luluskan post ini: kemudian hanya saluran yang gagal ({c}) dihantar.", "Moved to {d} {s}. Approve this post: then only the failed channels ({c}) are sent.", { d: date, s: slot, c: failedChannels(p).join(", ") })
        : t("Dipindah ke {d} {s}. Penerbit menghantar saluran yang gagal sahaja ({c}) pada slot itu.", "Moved to {d} {s}. The publisher sends only the failed channels ({c}) at that slot.", { d: date, s: slot, c: failedChannels(p).join(", ") }), "ok");
    }
    onToast(back
      ? t("Dipindah ke {d} {s}. Post ini kembali ke draf kerana masanya berubah: luluskan semula.", "Moved to {d} {s}. It went back to draft because its time changed: approve it again.", { d: date, s: slot })
      : chk.note === "rota"
        ? t("Dipindah ke {d} {s}. Nota: domain {m} tiada pada rota hari itu.", "Moved to {d} {s}. Note: {m} is not on the rota that day.", { d: date, s: slot, m: p.domain })
        : t("Dipindah ke {d} {s}.", "Moved to {d} {s}.", { d: date, s: slot }), back || chk.note ? "warn" : "ok");
    onChanged();
  }

  const menu = (
    <DropdownMenu>
      <DropdownMenuTrigger className="grid h-11 w-11 shrink-0 place-items-center rounded-full border border-line bg-surface text-ink hover:bg-surface-2 lg:h-10 lg:w-10" aria-label={t("Lagi", "More")} data-schedule-menu>
        <Ellipsis size={16} aria-hidden="true" /></DropdownMenuTrigger>
      <DropdownMenuContent align="end" className="rounded-tile border-line bg-surface p-1.5 text-ink">
        {streams.map((s) => (
          <DropdownMenuItem key={s} disabled={busy || !plans[s].release.length} onSelect={() => setClearing(s)} data-clear-slots={s}
            className="min-h-[40px] cursor-pointer gap-2 rounded-lg px-3 text-danger focus:bg-danger/10 focus:text-danger">
            <CalendarX size={15} aria-hidden="true" /> {t("Kosongkan semua slot ditempah ({n})", "Clear all booked slots ({n})", { n: plans[s].release.length })}{streams.length > 1 ? ` · ${s === "linkedin" ? "LinkedIn" : "ws.regulab"}` : ""}
          </DropdownMenuItem>
        ))}
      </DropdownMenuContent>
    </DropdownMenu>
  );
  const plan = clearing ? plans[clearing] : null;

  return (
    <div className="mt-4 space-y-3">
      {late.length > 0 && (
        <div className="flex flex-wrap items-center gap-2 rounded-tile border border-danger/40 bg-danger/5 p-3 text-[13px]">
          <AlertTriangle size={15} className="shrink-0 text-danger" aria-hidden="true" />
          <span className="min-w-0 flex-1 basis-60">{t("{n} post sudah lepas slotnya: {l}. Post diluluskan dipindah sendiri ke slot kosong seterusnya pada larian penerbit berikutnya, draf apabila diluluskan.",
            "{n} post(s) are past their slot: {l}. An approved one moves to the next free slot by itself at the publisher's next run, a draft when it is approved.",
            { n: late.length, l: late.map(name).join(", ") })}</span>
          <Button size="sm" variant="soft" disabled={busy} onClick={bumpAll}><MoveRight size={12} /> {t("Pindah semua ke slot kosong", "Bump all to free slots")}</Button>
        </div>
      )}
      {clash.length > 0 && (
        <p className="rounded-tile border border-warn/40 bg-warn/10 p-3 text-[13px]">{t("Dua post pada satu slot: ", "Two posts on one slot: ")}
          {clash.map((c) => `${fmtDate(c.date).slice(0, 5)} ${c.slot} (${c.posts.map(name).join(" + ")})`).join(" · ")}</p>
      )}

      {streams.map((s) => [s, trialOf(brand, s)]).filter(([, x]) => x && x.to >= myt().date).map(([s, x]) => (
        <p key={s} className="rounded-tile border border-line bg-surface-2 p-3 text-[13px]" data-trial={s}>
          {t("Percubaan {l}: {n} post sehari ({s}), {a} hingga {b}. Slot lain sengaja dikosongkan.", "{l} trial: {n} posts a day ({s}), {a} to {b}. The other slots are empty on purpose.",
            { l: s === "linkedin" ? "LinkedIn" : "ws.regulab", n: x.slots.length, s: x.slots.join(" · "), a: fmtDate(x.from), b: fmtDate(x.to) })}</p>
      ))}

      <ScheduleMap posts={posts} brand={brand} onOpen={onOpen} onNewIdea={onNewIdea} onMove={movePost} only={lockStream} menu={menu} />

      {off.length > 0 && (
        <details className="text-[13px] text-muted">
          <summary className="flex min-h-[44px] w-fit cursor-pointer items-center underline-offset-2 hover:underline lg:min-h-[32px]">
            {t("{n} post di luar rota (nota, bukan sekatan)", ["{n} post off the rota (a note, not a block)", "{n} posts off the rota (a note, not a block)"], { n: off.length })}</summary>
          {off.map((p) => <button key={p.id} type="button" className="mr-3 inline-flex min-h-[44px] items-center underline lg:min-h-[24px]" onClick={() => onOpen(p.id)}>{name(p)} · {domainName(p.domain, lang)}</button>)}
        </details>
      )}

      <Modal open={!!plan} onClose={() => setClearing("")} title={t("Kosongkan semua slot ditempah?", "Clear all booked slots?")}>
        {plan && <>
          <ul className="list-disc space-y-1.5 pl-5 text-sm">
            <li>{t("{n} draf hilang tarikh dan slotnya.", ["{n} draft loses its date and slot.", "{n} drafts lose their date and slot."], { n: plan.drafts })}</li>
            <li>{t("{n} post diluluskan kembali ke draf dan perlu diluluskan semula.", ["{n} approved post goes back to draft and needs approving again.", "{n} approved posts go back to draft and need approving again."], { n: plan.approved })}</li>
            <li>{t("{n} post yang sudah dijadualkan atau disiarkan tidak disentuh.", ["{n} post already scheduled or sent is not touched.", "{n} posts already scheduled or sent are not touched."], { n: plan.locked })}</li>
          </ul>
          <p className="mt-3 text-sm text-muted">{t("Ini tidak boleh dibuat asal: setiap post perlu diberi slot semula.", "This cannot be undone: every post has to be given a slot again.")}</p>
          <div className="mt-5 flex flex-wrap justify-end gap-2">
            <Button variant="ghost" className="min-h-[44px]" onClick={() => setClearing("")}>{t("Batal", "Cancel")}</Button>
            <Button variant="danger" className="min-h-[44px]" disabled={busy} onClick={() => clearAll(clearing)} data-clear-confirm>
              <CalendarX size={15} aria-hidden="true" /> {t("Kosongkan {n} slot", ["Clear {n} slot", "Clear {n} slots"], { n: plan.release.length })}</Button>
          </div>
        </>}
      </Modal>
    </div>
  );
}
