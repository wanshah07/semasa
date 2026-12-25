import { useEffect, useMemo, useState } from "react";
import { Bot, Loader2, Plus, Save, Send, X } from "lucide-react";
import { MAX_POINTS, addWords, leadConfig, removeWord, wordRows } from "../lib/leadWords";
import { timeAgo } from "../lib/format";
import { useLang } from "../lib/i18n";
import Button from "./ui/Button";
import Card from "./ui/Card";
import { Input, Label, TextArea } from "./ui/Field";

/* The lead finder's settings (Wan, 25 Dec 2026). Every 30 minutes backend/semasa/leads.py reads public posts on these words, keeps
   the people who need a service and sends each to Telegram with a reply to paste. Nobody's name or words are shown here: only
   what each word brought. */

const KEY = "lead_words";

export default function LeadFinder({ settings, save, onToast }) {
  const { t } = useLang();
  const value = settings?.[KEY];
  const state = settings?.leads;
  const cfg = useMemo(() => leadConfig(value), [value]);
  const rows = useMemo(() => wordRows(value, state), [value, state]);
  const [typed, setTyped] = useState("");
  const [points, setPoints] = useState(cfg.points);
  const [reply, setReply] = useState(cfg.reply);
  const [busy, setBusy] = useState("");
  useEffect(() => { setPoints(cfg.points); setReply(cfg.reply); }, [cfg.points, cfg.reply]);
  const dirty = points.trim() !== cfg.points || reply.trim() !== cfg.reply;
  const found = rows.reduce((n, r) => n + r.leads, 0);

  async function put(next, what, msg) {
    setBusy(what);
    try {
      await save(KEY, next);
      if (msg) onToast(msg, "ok");
      return true;
    } catch (e) {
      onToast(/not found/.test(e.message || "") ? t("Belum disediakan: jalankan supabase/111_lead_words.sql sekali.", "Not set up yet: run supabase/111_lead_words.sql once.") : (e.message || String(e)), "danger");
      return false;
    } finally { setBusy(""); }
  }
  async function add(e) {
    e.preventDefault();
    const got = addWords(value, state, typed);
    if (got.refused.length) onToast(t("Tak boleh dicari: {w}", "Cannot be searched: {w}", { w: got.refused.join(", ") }), "danger");
    if (!got.added.length) { if (!got.refused.length && typed.trim()) onToast(t("Kata itu sudah dicari.", "That word is already searched."), "info"); return; }
    if (await put(got.value, "add", t("Ditambah: {w}", "Added: {w}", { w: got.added.join(", ") }))) setTyped("");
  }

  const groups = [["own", t("Kata anda", "Your words")], ["first", t("Kata asal", "Starting words")], ["auto", t("Ditambah Semasa", "Added by Semasa")]];
  return (
    <div className="grid gap-4 lg:grid-cols-2" data-lead-finder>
      <Card className="p-4">
        <h2 className="text-sm font-semibold">{t("Apa yang dicari", "What is searched")}</h2>
        <p className={`mt-1 text-xs ${state?.error ? "text-warn" : "text-muted"}`} data-lead-state>
          {state?.error ? t("Larian terakhir tidak dapat membaca Threads. Semasa mencuba lagi setiap 30 minit.", "The last run could not read Threads. Semasa tries again every 30 minutes.")
            : state?.at ? t("Setiap 30 minit. Terakhir: {a}. {n} prospek daripada kata di bawah.", "Every 30 minutes. Last run: {a}. {n} leads from the words below.", { a: timeAgo(state.at), n: found })
              : t("Setiap 30 minit. Belum ada larian.", "Every 30 minutes. No run yet.")}</p>
        <form onSubmit={add} className="mt-3 flex gap-2">
          <Input value={typed} onChange={(e) => setTyped(e.target.value)} placeholder={t("contoh: lesen kafe, sabun sendiri", "e.g. lesen kafe, sabun sendiri")} aria-label={t("Kata carian baharu", "New search words")} data-lead-type />
          <Button type="submit" disabled={!typed.trim() || busy === "add"} data-lead-add>{busy === "add" ? <Loader2 size={14} className="animate-spin" /> : <Plus size={14} />} {t("Tambah", "Add")}</Button>
        </form>
        <p className="mt-1.5 text-[11px] text-muted">{t("Guna 1 hingga 3 patah kata. Threads tidak menjawab ayat panjang.", "Use 1 to 3 words. Threads does not answer long phrases.")}</p>
        {groups.map(([k, title]) => {
          const list = rows.filter((r) => r.from === k);
          return list.length ? (
            <div key={k} className="mt-4" data-lead-group={k}>
              <Label>{title}</Label>
              <ul className="flex flex-wrap gap-1.5">
                {list.map((r) => (
                  <li key={r.w} className={`inline-flex items-center gap-1 rounded-pill py-1 pl-3 pr-1 text-xs ${r.leads ? "bg-ok/10 text-ok" : "bg-surface-2"}`}
                    title={r.read ? t("{j} post dinilai, {n} prospek", "{j} posts judged, {n} leads", { j: r.judged, n: r.leads }) : t("belum dicari lagi", "not searched yet")}>
                    {r.w}{r.leads ? ` · ${r.leads}` : ""}
                    <button type="button" className="rounded-full p-1 text-muted hover:text-danger" disabled={Boolean(busy)} aria-label={t("Buang {w}", "Remove {w}", { w: r.w })} onClick={() => put(removeWord(value, r.w), "off")}><X size={12} /></button>
                  </li>
                ))}
              </ul>
            </div>
          ) : null;
        })}
        <label className="mt-4 flex items-start gap-2 text-xs"><input type="checkbox" className="mt-0.5" checked={cfg.auto} disabled={Boolean(busy)} data-lead-auto onChange={(e) => put({ ...cfg, auto: e.target.checked }, "auto")} />
          <span><Bot size={13} className="mr-1 inline" />{t("Biar Semasa tambah kata sendiri. Kata yang tidak membawa sesiapa selepas 60 post digugurkan.", "Let Semasa add words by itself. A word that brings nobody after 60 posts is dropped.")}</span></label>
      </Card>

      <Card className="p-4">
        <h2 className="text-sm font-semibold">{t("Poin anda", "Your points")}</h2>
        <div className="mt-3 space-y-4">
          <label className="block"><Label>{t("Siapa prospek, siapa bukan", "Who is a lead, who is not")}</Label>
            <TextArea rows={5} maxLength={MAX_POINTS} value={points} onChange={(e) => setPoints(e.target.value)} data-lead-points placeholder={t("contoh: Cari kilang dan kafe yang nak sijil halal. Abaikan orang yang cari runner PBT.", "e.g. Look for factories and cafes that want a halal certificate. Ignore people looking for a council runner.")} /></label>
          <label className="block"><Label>{t("Apa yang balasan patut sebut", "What the reply should mention")}</Label>
            <TextArea rows={4} maxLength={MAX_POINTS} value={reply} onChange={(e) => setReply(e.target.value)} data-lead-reply placeholder={t("contoh: Kami semak dokumen dulu sebelum mohon.", "e.g. We check the documents before the application.")} /></label>
        </div>
        <div className="mt-3 flex flex-wrap items-center gap-3">
          <Button disabled={!dirty || busy === "points"} data-lead-save onClick={() => put({ ...cfg, points: points.trim(), reply: reply.trim() }, "points", t("Disimpan. Dipakai mulai larian seterusnya.", "Saved. Used from the next run."))}>
            {busy === "points" ? <Loader2 size={14} className="animate-spin" /> : <Save size={14} />} {t("Simpan poin", "Save points")}</Button>
          <span className="text-[11px] text-muted">{t("Harga, janji lulus dan nombor telefon tetap ditolak daripada balasan.", "Prices, promises of approval and phone numbers are still kept out of replies.")}</span>
        </div>
        <p className="mt-4 flex items-start gap-1.5 border-t border-line pt-3 text-xs text-muted"><Send size={13} className="mt-0.5 shrink-0" />
          {t("Setiap prospek dihantar ke Telegram dengan cadangan balasan, 8 pagi hingga 11 malam. Taip /prospek di sana untuk yang masih menunggu.", "Each lead is sent to Telegram with a suggested reply, 8 am to 11 pm. Type /prospek there for the ones still waiting.")}</p>
      </Card>
    </div>
  );
}
