import { useEffect, useState } from "react";
import { Check, Loader2, RotateCcw, Send, Undo2, X } from "lucide-react";
import { useLang } from "../lib/i18n";
import { timeAgo } from "../lib/format";
import { TABLES, errText, supabase } from "../lib/SupabaseClient";
import Button from "./ui/Button";
import Card from "./ui/Card";
import { TextArea } from "./ui/Field";

/* Valorith's Instagram, from a saved Wangian design (Wan, 1 Dec 2026: "buatkan untuk wangian"; "Bahasa Malaysia santai"; "Wan pilih
   tarikh dan masa semasa Approve"). A row is born `writing` (the Job's "Hantar ke Valorith"), the worker writes the caption and it
   becomes a draft; Wan edits it, chooses the moment and Approves. The DATABASE stamps the approval and the page can never write
   scheduled, posted or failed: the publisher does (backend/semasa/valorith.py, supabase/100). Instagram only: TikTok takes a film. */

export const STATUS = {
  writing: ["Kapsyen ditulis", "Writing the caption"], draft: ["Draf", "Draft"], approved: ["Diluluskan, menunggu masa", "Approved, waiting for its time"],
  scheduled: ["Dihantar ke Zernio, menunggu pengesahan", "Handed to Zernio, waiting to be confirmed"], posted: ["Disiarkan", "Posted"],
  failed: ["Gagal", "Failed"], cancelled: ["Dibatalkan", "Cancelled"],
};

/** A local "YYYY-MM-DDTHH:mm" (what a datetime-local input holds) from an ISO moment, in the browser's own time zone. */
export function localInput(iso) {
  if (!iso) return "";
  const d = new Date(iso);
  if (Number.isNaN(d.getTime())) return "";
  const p = (n) => String(n).padStart(2, "0");
  return `${d.getFullYear()}-${p(d.getMonth() + 1)}-${p(d.getDate())}T${p(d.getHours())}:${p(d.getMinutes())}`;
}

/** The ISO moment a datetime-local value stands for, or "" when it is empty or not a date. */
export function isoFromInput(v) {
  const d = new Date(v);
  return v && !Number.isNaN(d.getTime()) ? d.toISOString() : "";
}

/** One row of "Hantar ke Valorith" for a design: false when the design already has a live row (never two for one picture). */
export async function sendToValorith({ user, fragranceId, jobId, url, alt }) {
  const { data: live } = await supabase.from(TABLES.valorithPosts).select("id,status").eq("picture_url", url)
    .in("status", ["writing", "draft", "approved", "scheduled", "posted"]);
  if ((live || []).length) return { exists: true };
  const { error } = await supabase.from(TABLES.valorithPosts).insert({
    fragrance_id: fragranceId || null, job_id: jobId || null, picture_url: url, alt: alt || "", status: "writing", created_by: user.id });
  return error ? { error: errText(error) } : { ok: true };
}

export default function ValorithPosts({ onToast, refreshKey = 0 }) {
  const { t, lang } = useLang();
  const L = (pair) => (lang === "en" ? pair[1] : pair[0]);
  const [rows, setRows] = useState(null);
  const [error, setError] = useState("");

  async function load() {
    const { data, error: e } = await supabase.from(TABLES.valorithPosts).select("*").order("created_at", { ascending: false }).limit(30);
    if (e) {
      setError(/semasa_valorith_posts/.test(errText(e))
        ? t("Valorith belum disediakan: jalankan supabase/100_valorith_posts.sql sekali.", "Valorith is not set up yet: run supabase/100_valorith_posts.sql once.")
        : errText(e));
      setRows([]);
    } else { setError(""); setRows(data || []); }
  }
  useEffect(() => { load(); }, [refreshKey]); // eslint-disable-line react-hooks/exhaustive-deps
  // while something is being written, waiting for its moment or being confirmed, look again every 15 seconds
  const busyRows = (rows || []).some((r) => ["writing", "approved", "scheduled"].includes(r.status));
  useEffect(() => {
    if (!busyRows) return undefined;
    const id = setInterval(load, 15000);
    return () => clearInterval(id);
  }, [busyRows]); // eslint-disable-line react-hooks/exhaustive-deps

  if (rows === null || (!rows.length && !error)) return null;
  return (
    <Card className="min-w-0 p-4" data-valorith-posts>
      <h2 className="text-lg">{t("Post Valorith (Instagram)", "Valorith posts (Instagram)")}</h2>
      <p className="mt-1 text-[12px] text-muted">{t("Kapsyen ditulis dalam Bahasa Malaysia santai, hanya daripada nota dan dakwaan yang anda senaraikan. Anda semak, pilih masa dan luluskan: tiada apa dihantar tanpa Approve anda.",
        "Captions are written in casual Bahasa Malaysia, only from the notes and claims you listed. You read it, choose the time and approve: nothing is sent without your Approve.")}</p>
      {error && <p className="mt-3 rounded-tile bg-danger/10 p-3 text-sm text-danger">{error}</p>}
      <ul className="mt-3 space-y-3">
        {rows.map((r) => <Row key={r.id} r={r} L={L} onChanged={load} onToast={onToast} />)}
      </ul>
    </Card>
  );
}

function Row({ r, L, onChanged, onToast }) {
  const { t } = useLang();
  const editable = r.status === "draft";
  const [caption, setCaption] = useState(r.caption || "");
  const [due, setDue] = useState(localInput(r.due_at));
  const [busy, setBusy] = useState(false);
  useEffect(() => { setCaption(r.caption || ""); setDue(localInput(r.due_at)); }, [r.caption, r.due_at, r.status]);

  async function patch(values, done) {
    setBusy(true);
    const { error } = await supabase.from(TABLES.valorithPosts).update(values).eq("id", r.id);
    setBusy(false);
    if (error) return onToast(errText(error), "danger");
    if (done) onToast(done, "ok");
    onChanged();
  }
  const dueIso = isoFromInput(due);
  const past = dueIso && new Date(dueIso).getTime() < Date.now();
  const ready = caption.trim().length > 0 && dueIso;
  return (
    <li className="flex min-w-0 flex-col gap-3 rounded-tile border border-line p-3 sm:flex-row" data-valorith-row={r.status}>
      <a href={r.picture_url} target="_blank" rel="noopener noreferrer" className="shrink-0">
        <img src={r.picture_url} alt={r.alt || ""} loading="lazy" className="h-32 w-32 rounded-tile bg-surface-2 object-contain" />
      </a>
      <div className="min-w-0 flex-1 space-y-2 text-[12px]">
        <p className="flex flex-wrap items-center gap-2">
          <b className={r.status === "failed" ? "text-danger" : r.status === "posted" ? "text-ok" : ""}>{L(STATUS[r.status] || [r.status, r.status])}</b>
          {r.status === "writing" && <Loader2 size={12} className="animate-spin text-muted" />}
          <span className="text-muted">{timeAgo(r.created_at)}</span>
        </p>
        {r.error && <p className="rounded-tile bg-danger/5 p-2 text-danger [overflow-wrap:anywhere]">{r.error}</p>}
        {(editable || r.status === "approved") && (
          <>
            <TextArea rows={7} value={caption} disabled={!editable || busy} onChange={(e) => setCaption(e.target.value)}
              onBlur={() => { if (editable && caption !== (r.caption || "")) patch({ caption }); }} aria-label={t("Kapsyen", "Caption")} />
            <label className="flex flex-wrap items-center gap-2">
              <span className="text-muted">{t("Hantar pada", "Send at")}</span>
              <input type="datetime-local" value={due} disabled={!editable || busy} onChange={(e) => setDue(e.target.value)}
                className="rounded-pill border border-line bg-bg px-3 py-1.5 text-sm outline-none focus:border-accent" />
              {past && editable && <span className="text-warn">{t("Masa ini sudah lepas: dihantar pada larian seterusnya.", "That time has passed: it goes out on the next run.")}</span>}
            </label>
          </>
        )}
        {(r.status === "posted" || r.status === "scheduled") && <p className="whitespace-pre-wrap [overflow-wrap:anywhere]">{r.caption}</p>}
        {r.status === "approved" && <p className="text-muted">{t("Dihantar pada", "Goes out at")} {new Date(r.due_at).toLocaleString()}</p>}
        <div className="flex flex-wrap gap-2">
          {editable && (
            <>
              <Button size="sm" disabled={busy || !ready} title={!ready ? t("Perlu kapsyen dan masa", "Needs a caption and a time") : ""}
                onClick={() => patch({ caption, due_at: dueIso, status: "approved" }, t("Diluluskan. Dihantar pada masa itu.", "Approved. It goes out at that time."))}>
                <Check size={12} /> {t("Luluskan", "Approve")}</Button>
              <Button size="sm" variant="soft" disabled={busy} onClick={() => patch({ status: "writing" }, t("Kapsyen ditulis semula.", "The caption is written again."))}>
                <RotateCcw size={12} /> {t("Tulis semula", "Write again")}</Button>
            </>
          )}
          {r.status === "approved" && (
            <Button size="sm" variant="soft" disabled={busy} onClick={() => patch({ status: "draft" }, t("Ditarik balik ke draf.", "Taken back to a draft."))}>
              <Undo2 size={12} /> {t("Tarik balik", "Take back")}</Button>
          )}
          {r.status === "failed" && (
            <Button size="sm" variant="soft" disabled={busy} onClick={() => patch({ status: "draft" }, t("Kembali ke draf: semak dahulu di Instagram sebelum hantar semula.", "Back to a draft: check Instagram first before sending again."))}>
              <Send size={12} /> {t("Cuba lagi (semak Instagram dahulu)", "Try again (check Instagram first)")}</Button>
          )}
          {["draft", "failed", "approved"].includes(r.status) && (
            <Button size="sm" variant="ghost" disabled={busy} onClick={() => patch({ status: "cancelled" }, t("Dibatalkan.", "Cancelled."))}>
              <X size={12} /> {t("Batal", "Cancel")}</Button>
          )}
        </div>
      </div>
    </li>
  );
}
