import { useMemo, useState } from "react";
import { ChevronDown, FileText, Mail, MessageCircle, Pencil, Plus, Search, TriangleAlert, Truck, Wallet } from "lucide-react";
import { TABLES, errText, supabase } from "../lib/SupabaseClient";
import { useLang } from "../lib/i18n";
import { useTable } from "../lib/hooks";
import { fmtDate, money } from "../lib/billing";
import { businessList } from "../lib/businesses";
import { phoneDigits } from "../lib/crm";
import { DOC_KINDS, DOC_STATUS, SUPPLIER_STATUS, blankDoc, blankSupplier, docRow, owed, supplierList, supplierRow, supplierSummary, tagsOf, validateDoc, validateSupplier } from "../lib/suppliers";
import BusinessSelect from "../components/BusinessSelect";
import Button from "../components/ui/Button";
import Card from "../components/ui/Card";
import { Input, Label, Modal, Select, TextArea } from "../components/ui/Field";

/* Pembekal (supabase/119): laboratories, OEM, packaging, trainers and the rest, with the quotations and invoices they sent. The rules and
   the sums are lib/suppliers.js; the payments themselves stay in Transaksi. */
const today = () => new Date(Date.now() + 8 * 3600_000).toISOString().slice(0, 10);
const STATUS_CLS = { open: "bg-warn/10 text-warn", accepted: "bg-ok/10 text-ok", paid: "bg-ok/10 text-ok", declined: "bg-surface-2 text-muted", void: "bg-surface-2 text-muted" };

export default function SuppliersTab({ user, onToast }) {
  const { t, lang } = useLang();
  const L = lang === "en" ? 1 : 0, day = today();
  const supT = useTable(TABLES.suppliers, { enabled: true, order: "name", ascending: true, limit: 2000 });
  const docT = useTable(TABLES.supplierDocs, { enabled: true, order: "doc_date", limit: 3000 });
  const bizT = useTable(TABLES.businesses, { enabled: true, order: "sort", ascending: true, limit: 50, realtime: false });
  const clientT = useTable(TABLES.clients, { enabled: true, order: "name", ascending: true, limit: 2000, realtime: false });
  const [f, setF] = useState({ q: "", book: "all", status: "", tag: "" });
  const [open, setOpen] = useState("");
  const [form, setForm] = useState(null);           // a supplier
  const [doc, setDoc] = useState(null);             // one of its papers
  const [busy, setBusy] = useState(false);
  const businesses = useMemo(() => businessList(bizT.rows), [bizT.rows]);
  const sum = useMemo(() => supplierSummary(supT.rows, docT.rows, day), [supT.rows, docT.rows, day]);
  const rows = useMemo(() => supplierList(supT.rows, docT.rows, f), [supT.rows, docT.rows, f]);
  const bizName = (id) => businesses.find((b) => b.id === id)?.name || id;
  const error = supT.error || docT.error;
  const missing = /semasa_supplier/.test(error || "");

  async function write(fn, done, close) {
    setBusy(true);
    try {
      const { error: e } = await fn();
      if (e) throw new Error(/semasa_suppliers_name_key/.test(e.message) ? t("Pembekal dengan nama ini sudah ada.", "A supplier with this name is already here.") : errText(e));
      close(); supT.reload(); docT.reload(); onToast(done, "ok");
    } catch (e) { onToast(e.message, "danger"); } finally { setBusy(false); }
  }
  const refuse = (bad) => onToast(t("Lengkapkan: {f}", "Fill in: {f}", { f: bad.join(", ") }), "danger");
  function saveSupplier(e) {
    e.preventDefault();
    const bad = validateSupplier(form, t);
    if (bad.length) return refuse(bad);
    const row = supplierRow(form), db = supabase.from(TABLES.suppliers);
    return write(() => (form.id ? db.update(row).eq("id", form.id) : db.insert({ ...row, created_by: user?.id || null })), t("Disimpan.", "Saved."), () => setForm(null));
  }
  function saveDoc(e) {
    e.preventDefault();
    const bad = validateDoc(doc, t);
    if (bad.length) return refuse(bad);
    const row = docRow(doc), db = supabase.from(TABLES.supplierDocs);
    return write(() => (doc.id ? db.update(row).eq("id", doc.id) : db.insert({ ...row, created_by: user?.id || null })), t("Disimpan.", "Saved."), () => setDoc(null));
  }
  const remove = (table, row, name, close) => {
    if (window.confirm(t("Padam {n}?", "Delete {n}?", { n: name }))) write(() => supabase.from(table).delete().eq("id", row.id), t("Dipadam.", "Deleted."), close);
  };

  const tiles = [
    { key: "all", label: t("Pembekal", "Suppliers"), value: sum.suppliers, hint: t("{n} sedang digunakan", "{n} in use", { n: sum.inUse }), icon: Truck },
    { key: "owe", label: t("Perlu dibayar", "To pay"), value: money(sum.owe, { currency: "RM" }), hint: sum.late ? t("{n} sudah lewat", "{n} overdue", { n: sum.late }) : t("{n} invois disahkan", "{n} confirmed invoices", { n: sum.oweCount }), icon: Wallet, danger: sum.late > 0 },
    { key: "check", label: t("Perlu disemak", "To check"), value: money(sum.check, { currency: "RM" }), hint: t("{n} invois belum sepadan dengan bank", "{n} invoices the bank does not match yet", { n: sum.checkCount }), icon: TriangleAlert },
    { key: "quotes", label: t("Sebut harga belum pilih", "Quotations not decided"), value: sum.quotes, hint: t("terima atau tolak", "accept or decline"), icon: FileText },
  ];
  return (
    <main className="mx-auto max-w-page px-4 pb-20 pt-10 sm:px-6" data-suppliers>
      <div className="mb-6 flex flex-wrap items-end justify-between gap-3">
        <div>
          <h1 className="font-display text-3xl">{t("Pembekal", "Suppliers")}</h1>
          <p className="mt-1 max-w-2xl text-sm text-muted">{t("Siapa anda beli, sebut harga dan invois mereka. Bayaran sebenar kekal di Transaksi, jadi tiada yang dikira dua kali.",
            "Who you buy from, with their quotations and invoices. The payments stay in Transactions, so nothing is counted twice.")}</p>
        </div>
        <Button onClick={() => setForm(blankSupplier())} data-add-supplier><Plus size={14} /> {t("Tambah pembekal", "Add a supplier")}</Button>
      </div>
      {error && <p className="mb-4 rounded-tile bg-warn/10 p-3 text-sm text-warn">{missing ? t("Jadual belum ada: jalankan supabase/119_suppliers.sql sekali.", "The table is not there yet: run supabase/119_suppliers.sql once.") : error}</p>}

      <div className="mb-6 grid grid-cols-2 gap-3 xl:grid-cols-4">
        {tiles.map((s) => (
          <Card key={s.key} className={`p-4 ${s.danger ? "border-danger/40" : ""}`} data-tile={s.key}>
            <div className="flex items-start justify-between gap-2"><span className="text-xs font-medium text-muted">{s.label}</span><s.icon size={16} className="shrink-0 text-muted" /></div>
            <p className={`mt-2 font-display text-xl tabular-nums sm:text-2xl ${s.danger ? "text-danger" : ""}`}>{s.value}</p>
            <p className="mt-0.5 text-xs text-muted">{s.hint}</p>
          </Card>
        ))}
      </div>

      <div className="mb-3 grid gap-2 sm:grid-cols-[minmax(0,1fr)_auto_auto_auto]">
        <label className="relative"><Search size={14} className="pointer-events-none absolute left-3 top-1/2 -translate-y-1/2 text-muted" />
          <Input className="pl-9" value={f.q} onChange={(e) => setF({ ...f, q: e.target.value })} placeholder={t("Cari nama, barang, nombor invois", "Search a name, an item, an invoice number")} aria-label={t("Cari pembekal", "Search suppliers")} /></label>
        <Select value={f.book} onChange={(v) => setF({ ...f, book: v })} options={[["all", t("Semua syarikat", "All businesses")], ...businesses.map((b) => [b.id, b.name])]} aria-label={t("Syarikat", "Business")} />
        <Select value={f.status} onChange={(v) => setF({ ...f, status: v })} options={[["", t("Semua status", "Any status")], ...Object.entries(SUPPLIER_STATUS).map(([k, w]) => [k, w[L]])]} aria-label={t("Status", "Status")} />
        <Select value={f.tag} onChange={(v) => setF({ ...f, tag: v })} options={[["", t("Semua tag", "Any tag")], ...tagsOf(supT.rows).map((x) => [x, x])]} aria-label={t("Tag", "Tag")} />
      </div>

      <Card className="p-2 sm:p-4">
        <ul>
          {rows.map((s) => {
            const on = open === s.id;
            return (
              <li key={s.id} className="border-t border-line/60 first:border-t-0" data-supplier={s.id}>
                <button type="button" className="flex w-full flex-wrap items-center gap-x-4 gap-y-1 rounded-tile px-2 py-3 text-left hover:bg-surface-2/60" aria-expanded={on} onClick={() => setOpen(on ? "" : s.id)}>
                  <span className="min-w-0 flex-1 basis-52">
                    <span className="block break-words text-sm font-medium">{s.name}</span>
                    <span className="block break-words text-xs text-muted">{[s.supplies, ...(s.books || []).map(bizName), s.status !== "active" ? SUPPLIER_STATUS[s.status][L] : ""].filter(Boolean).join(" · ")}</span>
                  </span>
                  <span className="text-xs tabular-nums sm:text-right">
                    {s.owe > 0 && <span className="block text-ink">{t("perlu dibayar {a}", "to pay {a}", { a: money(s.owe, { currency: "RM" }) })}</span>}
                    {s.check > 0 && <span className="block text-warn">{t("semak {a}", "check {a}", { a: money(s.check, { currency: "RM" }) })}</span>}
                    {s.docs.length > 0 && <span className="block text-muted">{t("{n} dokumen", "{n} papers", { n: s.docs.length })}</span>}
                  </span>
                  <ChevronDown size={16} className={`shrink-0 text-muted transition-transform ${on ? "rotate-180" : ""}`} />
                </button>
                {on && (
                  <div className="space-y-3 px-2 pb-4" data-supplier-open>
                    <div className="flex flex-wrap items-center gap-2 text-sm">
                      {s.contact && <span>{s.contact}</span>}
                      {s.phone && (phoneDigits(s.phone)
                        ? <a className="inline-flex items-center gap-1 text-muted hover:text-ink" href={`https://wa.me/${phoneDigits(s.phone)}`} target="_blank" rel="noreferrer"><MessageCircle size={13} /> {s.phone}</a>
                        : <span className="text-muted">{s.phone}</span>)}
                      {s.email && s.email.split(/[;,]\s*/).filter(Boolean).map((m) => <a key={m} className="inline-flex items-center gap-1 break-all text-muted hover:text-ink" href={`mailto:${m}`}><Mail size={13} /> {m}</a>)}
                      {s.url && <a className="break-all text-muted hover:text-ink" href={s.url} target="_blank" rel="noreferrer">{s.url.replace(/^https?:\/\//, "")}</a>}
                    </div>
                    {s.notes && <p className="whitespace-pre-line break-words text-xs text-muted">{s.notes}</p>}
                    {s.docs.length > 0 && (
                      <ul className="divide-y divide-line/60 rounded-tile border border-line/60">
                        {s.docs.map((d) => (
                          <li key={d.id} className="flex flex-wrap items-center gap-x-4 gap-y-1 px-3 py-2 text-sm" data-supplier-doc={d.id}>
                            <span className="min-w-0 flex-1 basis-52">
                              <span className="block break-words">{d.item || d.number}</span>
                              <span className="block break-words text-xs text-muted">{[DOC_KINDS[d.kind][L], d.number, d.doc_date ? fmtDate(d.doc_date) : "", d.business_id ? bizName(d.business_id) : "",
                                d.client_id ? clientT.rows.find((c) => c.id === d.client_id)?.name : ""].filter(Boolean).join(" · ")}</span>
                              {d.notes && <span className="block break-words text-xs text-muted">{d.notes}</span>}
                            </span>
                            <span className="text-right text-xs tabular-nums">
                              <span className="block text-sm">{d.amount == null ? t("tiada harga", "no price") : money(d.amount, { currency: d.currency === "MYR" ? "RM" : d.currency })}</span>
                              {owed(d) > 0 && <span className={`block ${d.needs_check ? "text-warn" : ""}`}>{t("baki {a}", "balance {a}", { a: money(owed(d)) })}</span>}
                            </span>
                            <span className={`rounded-pill px-2 py-0.5 text-[11px] ${STATUS_CLS[d.status]}`}>{d.needs_check && d.status === "open" ? t("Perlu disemak", "To check") : DOC_STATUS[d.kind][d.status][L]}</span>
                            <Button size="sm" variant="ghost" aria-label={t("Sunting {n}", "Edit {n}", { n: d.number || d.item })} onClick={() => setDoc({ ...blankDoc(s.id, day), ...d, amount: d.amount ?? "", paid: d.paid ?? "", doc_date: d.doc_date || "", due_date: d.due_date || "", client_id: d.client_id || "" })}><Pencil size={13} /></Button>
                          </li>
                        ))}
                      </ul>
                    )}
                    <div className="flex flex-wrap gap-2">
                      <Button size="sm" variant="ghost" onClick={() => setDoc({ ...blankDoc(s.id, day), business_id: s.books?.[0] || null })} data-add-doc><Plus size={13} /> {t("Invois atau sebut harga", "Invoice or quotation")}</Button>
                      <Button size="sm" variant="ghost" onClick={() => setForm({ ...blankSupplier(), ...s, tags: (s.tags || []).join(", ") })}><Pencil size={13} /> {t("Sunting pembekal", "Edit supplier")}</Button>
                    </div>
                  </div>
                )}
              </li>
            );
          })}
        </ul>
        {!rows.length && <p className="p-6 text-center text-sm text-muted">{supT.loading ? t("Membaca…", "Reading…") : supT.rows.length ? t("Tiada yang sepadan.", "Nothing matches.") : t("Belum ada pembekal. Tekan Tambah pembekal.", "No suppliers yet. Press Add a supplier.")}</p>}
      </Card>

      <Modal open={Boolean(form)} onClose={() => setForm(null)} title={form?.id ? t("Sunting pembekal", "Edit supplier") : t("Pembekal baharu", "New supplier")}>
        {form && <SupplierForm form={form} setForm={setForm} businesses={businesses} onSubmit={saveSupplier} busy={busy} t={t} L={L} onRemove={() => remove(TABLES.suppliers, form, form.name, () => { setForm(null); setOpen(""); })} />}
      </Modal>
      <Modal open={Boolean(doc)} onClose={() => setDoc(null)} title={doc?.id ? t("Sunting dokumen", "Edit paper") : t("Dokumen baharu", "New paper")}>
        {doc && <DocForm form={doc} setForm={setDoc} clients={clientT.rows} onSubmit={saveDoc} busy={busy} t={t} L={L} onRemove={() => remove(TABLES.supplierDocs, doc, doc.number || doc.item, () => setDoc(null))} />}
      </Modal>
    </main>
  );
}

const setter = (form, setForm) => (k) => (e) => setForm({ ...form, [k]: e?.target ? (e.target.type === "checkbox" ? e.target.checked : e.target.value) : e });

function SupplierForm({ form, setForm, businesses, onSubmit, onRemove, busy, t, L }) {
  const set = setter(form, setForm);
  const book = (id) => setForm({ ...form, books: form.books.includes(id) ? form.books.filter((x) => x !== id) : [...form.books, id] });
  return (
    <form className="grid gap-3 sm:grid-cols-2" onSubmit={onSubmit} data-supplier-form>
      <label className="sm:col-span-2"><Label>{t("Nama", "Name")}</Label><Input autoFocus maxLength={200} value={form.name} onChange={set("name")} /></label>
      <label className="sm:col-span-2"><Label>{t("Apa yang dibekalkan", "What they supply")}</Label><Input value={form.supplies} onChange={set("supplies")} placeholder={t("Contoh: ujian makmal", "e.g. laboratory tests")} /></label>
      <label><Label>{t("Orang untuk dihubungi", "Contact person")}</Label><Input value={form.contact} onChange={set("contact")} /></label>
      <label><Label>{t("Telefon", "Phone")}</Label><Input value={form.phone} onChange={set("phone")} inputMode="tel" /></label>
      <label><Label>{t("E-mel", "E-mail")}</Label><Input value={form.email} onChange={set("email")} /></label>
      <label><Label>{t("Laman web", "Website")}</Label><Input value={form.url} onChange={set("url")} placeholder="https://" /></label>
      <label><Label>{t("Status", "Status")}</Label><Select className="w-full" value={form.status} onChange={set("status")} options={Object.entries(SUPPLIER_STATUS).map(([k, w]) => [k, w[L]])} /></label>
      <label><Label hint={t("dipisah dengan koma", "separated by commas")}>{t("Tag", "Tags")}</Label><Input value={form.tags} onChange={set("tags")} placeholder={t("makmal, oem", "lab, oem")} /></label>
      <fieldset className="sm:col-span-2"><legend className="mb-1 text-xs font-medium text-muted">{t("Digunakan oleh", "Used by")}</legend>
        <div className="flex flex-wrap gap-3">{businesses.map((b) => <label key={b.id} className="flex items-center gap-2 text-sm"><input type="checkbox" checked={form.books.includes(b.id)} onChange={() => book(b.id)} /> {b.name}</label>)}</div></fieldset>
      <label className="sm:col-span-2"><Label>{t("Nota", "Notes")}</Label><TextArea rows={2} value={form.notes} onChange={set("notes")} /></label>
      <div className="flex justify-between gap-2 sm:col-span-2">
        {form.id ? <Button type="button" variant="danger" disabled={busy} onClick={onRemove}>{t("Padam", "Delete")}</Button> : <span />}
        <Button type="submit" disabled={busy}>{t("Simpan", "Save")}</Button>
      </div>
    </form>
  );
}

function DocForm({ form, setForm, clients, onSubmit, onRemove, busy, t, L }) {
  const set = setter(form, setForm), invoice = form.kind === "invoice";
  return (
    <form className="grid gap-3 sm:grid-cols-2" onSubmit={onSubmit} data-supplier-doc-form>
      <label><Label>{t("Jenis", "Kind")}</Label><Select className="w-full" value={form.kind} onChange={(v) => setForm({ ...form, kind: v, status: "open" })} options={Object.entries(DOC_KINDS).map(([k, w]) => [k, w[L]])} /></label>
      <label><Label>{t("Nombor", "Number")}</Label><Input value={form.number} onChange={set("number")} /></label>
      <label className="sm:col-span-2"><Label>{t("Perkara", "Item")}</Label><Input value={form.item} onChange={set("item")} /></label>
      <label><Label>{t("Tarikh dokumen", "Date on the paper")}</Label><Input type="date" value={form.doc_date} onChange={set("doc_date")} /></label>
      <label><Label>{invoice ? t("Bayar sebelum", "Pay by") : t("Sah sehingga", "Valid until")}</Label><Input type="date" value={form.due_date} onChange={set("due_date")} /></label>
      <label><Label>{t("Jumlah", "Amount")}</Label><Input type="number" min="0" step="0.01" value={form.amount} onChange={set("amount")} /></label>
      {invoice ? <label><Label>{t("Sudah dibayar", "Paid so far")}</Label><Input type="number" min="0" step="0.01" value={form.paid} onChange={set("paid")} /></label>
        : <label><Label>{t("Mata wang", "Currency")}</Label><Input maxLength={3} value={form.currency} onChange={set("currency")} /></label>}
      <label><Label>{t("Status", "Status")}</Label><Select className="w-full" value={form.status} onChange={set("status")} options={Object.entries(DOC_STATUS[form.kind]).map(([k, w]) => [k, w[L]])} /></label>
      <BusinessSelect value={form.business_id} onChange={(v) => setForm({ ...form, business_id: v })} />
      <label className="sm:col-span-2"><Label hint={t("jika dibeli untuk kerja klien", "if bought for a client's job")}>{t("Klien", "Client")}</Label><Select className="w-full" value={form.client_id} onChange={set("client_id")} options={[["", t("Tiada", "None")], ...clients.map((c) => [c.id, c.name])]} /></label>
      <label className="sm:col-span-2"><Label>{t("Nota", "Notes")}</Label><TextArea rows={2} value={form.notes} onChange={set("notes")} /></label>
      {invoice && <label className="flex items-center gap-2 text-sm sm:col-span-2"><input type="checkbox" checked={Boolean(form.needs_check)} onChange={set("needs_check")} /> {t("Baki belum pasti: tunjuk, jangan kira sebagai hutang", "The balance is not certain: show it, do not count it as owed")}</label>}
      <div className="flex justify-between gap-2 sm:col-span-2">
        {form.id ? <Button type="button" variant="danger" disabled={busy} onClick={onRemove}>{t("Padam", "Delete")}</Button> : <span />}
        <Button type="submit" disabled={busy}>{t("Simpan", "Save")}</Button>
      </div>
    </form>
  );
}
