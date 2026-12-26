import { useMemo, useState } from "react";
import { Check, ExternalLink, Pencil, Plus } from "lucide-react";
import { useLang } from "../../lib/i18n";
import { fmtDate } from "../../lib/billing";
import { PERSONAL } from "../../lib/businesses";
import { CYCLES_M, RENEWAL_KINDS, blankRenewal, daysTo, nextExpiry, renewalGroups, renewalRow, renewedPatch, validateRenewal } from "../../lib/renewals";
import BusinessSelect from "../BusinessSelect";
import Button from "../ui/Button";
import Card from "../ui/Card";
import { Input, Label, Modal, Select, TextArea } from "../ui/Field";
import { rm } from "./bits";

/** What runs out: road tax, insurance, licences, SSM, domains, and a client's notifications. */
export default function PlannerRenewals({ rows, loading, error, today, businesses, clients, subs, busy, save, remove, onToast }) {
  const { t, lang } = useLang();
  const L = lang === "en" ? 1 : 0;
  const [form, setForm] = useState(null);
  const groups = useMemo(() => renewalGroups(rows, today), [rows, today]);
  const heads = { late: t("Sudah tamat", "Expired"), d30: t("Dalam 30 hari", "Within 30 days"), d60: t("Dalam 60 hari", "Within 60 days"), later: t("Kemudian", "Later") };
  const owner = (r) => (r.client_id ? clients.find((c) => c.id === r.client_id)?.company || clients.find((c) => c.id === r.client_id)?.name || t("Klien", "Client") : r.business_id ? businesses.find((b) => b.id === r.business_id)?.name || r.business_id : t("Peribadi", "Personal"));
  const edit = (r) => setForm({ ...blankRenewal(), ...r, expires_on: String(r.expires_on).slice(0, 10), remind: (r.remind_days || []).join(", "), cost: r.cost ?? "", client_id: r.client_id || "", subscription_id: r.subscription_id || "" });
  async function submit(e) {
    e.preventDefault();
    const bad = validateRenewal(form, t);
    if (bad.length) return onToast(t("Lengkapkan: {f}", "Fill in: {f}", { f: bad.join(", ") }), "danger");
    if (await save(form.id, renewalRow(form, form.id ? rows.find((r) => r.id === form.id) : null), t("Disimpan.", "Saved."))) setForm(null);
  }
  const renewed = (r) => {
    const to = nextExpiry(r, today);
    if (window.confirm(to ? t("{n} sudah diperbaharui? Tarikh tamat baharu: {d}.", "{n} is renewed? The new expiry date: {d}.", { n: r.title, d: fmtDate(to) }) : t("Tandakan {n} sebagai tamat?", "Mark {n} as ended?", { n: r.title })))
      save(r.id, renewedPatch(r, today), to ? t("Diperbaharui hingga {d}.", "Renewed to {d}.", { d: fmtDate(to) }) : t("Ditanda tamat.", "Marked ended."));
  };
  const set = (k) => (e) => setForm({ ...form, [k]: e?.target ? (e.target.type === "checkbox" ? e.target.checked : e.target.value) : e });
  const left = (n) => (n < 0 ? t("tamat {n} hari lalu", "expired {n} days ago", { n: -n }) : n === 0 ? t("tamat hari ini", "ends today") : t("{n} hari lagi", "{n} days left", { n }));
  return (
    <div className="space-y-4" data-planner-renewals>
      <div className="flex flex-wrap items-center justify-between gap-2">
        <p className="max-w-2xl text-sm text-muted">{t("Telegram mengingatkan 60, 30 dan 7 hari sebelum tarikh tamat. Yang terikat dengan bil di Langganan bergerak sendiri apabila bil dibayar.", "Telegram reminds you 60, 30 and 7 days before the date. One tied to a bill in Subscriptions moves on by itself when the bill is paid.")}</p>
        <Button onClick={() => setForm(blankRenewal())} data-add-renewal><Plus size={14} /> {t("Tambah pembaharuan", "Add a renewal")}</Button>
      </div>
      {error && <p className="rounded-tile bg-warn/10 p-3 text-sm text-warn">{/semasa_renewals/.test(error) ? t("Jadual belum ada: jalankan supabase/116_renewals_cash.sql sekali.", "The table is not there yet: run supabase/116_renewals_cash.sql once.") : error}</p>}
      {groups.map((g) => (
        <Card key={g.key} className={`p-2 sm:p-4 ${g.key === "late" ? "border-danger/40" : ""}`} data-renewals={g.key}>
          <h2 className="px-2 pb-1 font-display text-lg">{heads[g.key]} <span className="text-sm text-muted">({g.rows.length})</span></h2>
          <ul>
            {g.rows.map((r) => {
              const n = daysTo(r, today);
              return (
                <li key={r.id} className="flex flex-wrap items-center gap-x-4 gap-y-2 border-t border-line/60 px-2 py-3" data-renewal={r.id}>
                  <div className="min-w-0 flex-1 basis-56">
                    <p className="break-words text-sm font-medium">{r.title}{r.url && <a href={r.url} target="_blank" rel="noreferrer" className="ml-1.5 inline-flex align-middle text-muted hover:text-ink" aria-label={t("Buka laman", "Open the site")}><ExternalLink size={13} /></a>}</p>
                    <p className="text-xs text-muted">{[(RENEWAL_KINDS[r.kind] || RENEWAL_KINDS.other)[L], owner(r), r.reference].filter(Boolean).join(" · ")}</p>
                    {r.notes && <p className="mt-0.5 break-words text-xs text-muted">{r.notes}</p>}
                  </div>
                  <div className="text-sm tabular-nums sm:w-40 sm:text-right">
                    <p>{fmtDate(r.expires_on)}</p>
                    <p className={`text-xs ${n < 0 ? "text-danger" : n <= 30 ? "text-warn" : "text-muted"}`}>{left(n)}</p>
                  </div>
                  <span className="text-xs tabular-nums text-muted sm:w-24 sm:text-right">{r.cost != null ? rm(r.cost) : ""}{r.needs_check && <span className="block text-warn">{t("semak tarikh", "check the date")}</span>}</span>
                  <div className="flex gap-1">
                    <Button size="sm" variant="ghost" disabled={busy} onClick={() => renewed(r)}><Check size={13} /> {t("Diperbaharui", "Renewed")}</Button>
                    <Button size="sm" variant="ghost" onClick={() => edit(r)} aria-label={t("Sunting {n}", "Edit {n}", { n: r.title })}><Pencil size={13} /></Button>
                  </div>
                </li>
              );
            })}
          </ul>
        </Card>
      ))}
      {!groups.length && !error && <Card className="p-6 text-sm text-muted">{loading ? t("Membaca…", "Reading…") : t("Belum ada apa-apa. Tambah cukai jalan, SSM, lesen atau notifikasi klien.", "Nothing here yet. Add road tax, SSM, a licence or a client's notification.")}</Card>}

      <Modal open={Boolean(form)} onClose={() => setForm(null)} title={form?.id ? t("Sunting pembaharuan", "Edit renewal") : t("Pembaharuan baharu", "New renewal")}>
        {form && (
          <form className="grid gap-3 sm:grid-cols-2" onSubmit={submit} data-renewal-form>
            <label className="sm:col-span-2"><Label>{t("Apa", "What")}</Label><Input autoFocus maxLength={200} value={form.title} onChange={set("title")} placeholder={t("Contoh: Cukai jalan kereta", "e.g. Car road tax")} /></label>
            <label><Label>{t("Tarikh tamat", "Expiry date")}</Label><Input type="date" value={form.expires_on} onChange={set("expires_on")} /></label>
            <label><Label>{t("Jenis", "Kind")}</Label><Select className="w-full" value={form.kind} onChange={set("kind")} options={Object.entries(RENEWAL_KINDS).map(([k, w]) => [k, w[L]])} /></label>
            <label><Label>{t("Diperbaharui", "Renewed")}</Label><Select className="w-full" value={String(form.cycle_months)} onChange={set("cycle_months")} options={[12, 24, 36, 60, 6, 0].map((k) => [String(k), CYCLES_M[k][L]])} /></label>
            <label><Label hint={t("hari sebelum tamat", "days before it ends")}>{t("Ingatkan", "Remind")}</Label><Input value={form.remind} onChange={set("remind")} placeholder="60, 30, 7" /></label>
            <label><Label hint={t("jika tahu", "if known")}>{t("Kos (RM)", "Cost (RM)")}</Label><Input type="number" min="0" step="0.01" value={form.cost} onChange={set("cost")} /></label>
            <BusinessSelect value={form.business_id} onChange={(v) => setForm({ ...form, business_id: v === PERSONAL ? null : v })} />
            <label><Label hint={t("jika anda pantau untuk klien", "if you watch it for a client")}>{t("Klien", "Client")}</Label><Select className="w-full" value={form.client_id} onChange={set("client_id")} options={[["", t("Tiada", "None")], ...clients.map((c) => [c.id, c.company || c.name])]} /></label>
            <label><Label hint={t("supaya kos tidak dikira dua kali", "so its cost is not counted twice")}>{t("Bil di Langganan", "Bill in Subscriptions")}</Label><Select className="w-full" value={form.subscription_id} onChange={set("subscription_id")} options={[["", t("Tiada", "None")], ...subs.filter((s) => s.status !== "ended").map((s) => [s.id, `${s.vendor}: ${s.name}`])]} /></label>
            <label><Label>{t("Rujukan", "Reference")}</Label><Input value={form.reference} onChange={set("reference")} /></label>
            <label><Label>{t("Pautan untuk memperbaharui", "Link to renew")}</Label><Input value={form.url} onChange={set("url")} placeholder="https://" /></label>
            <label className="sm:col-span-2"><Label>{t("Nota", "Notes")}</Label><TextArea rows={2} value={form.notes} onChange={set("notes")} /></label>
            <label className="flex items-center gap-2 text-sm sm:col-span-2"><input type="checkbox" checked={Boolean(form.needs_check)} onChange={set("needs_check")} /> {t("Tarikh ini belum disahkan", "This date is not confirmed yet")}</label>
            <div className="flex justify-between gap-2 sm:col-span-2">
              {form.id ? <Button type="button" variant="danger" disabled={busy} onClick={async () => { if (await remove(form)) setForm(null); }}>{t("Padam", "Delete")}</Button> : <span />}
              <Button type="submit" disabled={busy}>{t("Simpan", "Save")}</Button>
            </div>
          </form>
        )}
      </Modal>
    </div>
  );
}
