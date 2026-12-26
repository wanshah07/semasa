import { useEffect, useMemo, useState } from "react";
import { motion } from "framer-motion";
import { ArrowDownLeft, ArrowUpRight, Check, CircleHelp, Pencil, Plus, Scale, Trash2 } from "lucide-react";
import { fadeUp } from "../design/motion";
import { TABLES, errText, supabase } from "../lib/SupabaseClient";
import { useLang } from "../lib/i18n";
import { useTable } from "../lib/hooks";
import { fmtDate, money } from "../lib/billing";
import { PERSONAL, businessList } from "../lib/businesses";
import { RELIEFS } from "../lib/tax";
import { DIRECTIONS, DIRECTION_WORDS, TX_CATEGORIES, TX_CATEGORY_WORDS, blankTx, bookOf, feedLine, filterTx, txMYR, txRow, txSummary, validateTx } from "../lib/transactions";
import BusinessSelect from "../components/BusinessSelect";
import { useView } from "../components/ViewToggle";
import Button from "../components/ui/Button";
import Card from "../components/ui/Card";
import { Input, Label, Modal, Select, TextArea } from "../components/ui/Field";

/* Transaksi (Wan, 25 Dec 2026): every payment in and out, personal and of each business, in one list (supabase/113). A row the
   e-mail could not explain is marked "Semak" and stays out of every total until Wan presses the tick or edits it. */

const today = () => new Date(Date.now() + 8 * 3600_000).toISOString().slice(0, 10);   // Malaysia's calendar day
const MONTHS = { bm: ["Jan", "Feb", "Mac", "Apr", "Mei", "Jun", "Jul", "Ogo", "Sep", "Okt", "Nov", "Dis"], en: ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"] };
const PAGE = 100;

export default function TransactionsTab({ user, onToast }) {
  const { t, lang } = useLang();
  const L = lang === "en" ? 1 : 0;
  const w = (map, k) => (map[k] || [k, k])[L];
  const txT = useTable(TABLES.transactions, { enabled: true, order: "tx_date", limit: 3000 });
  const bizT = useTable(TABLES.businesses, { enabled: true, order: "sort", ascending: true, limit: 50, realtime: false });
  const businesses = useMemo(() => businessList(bizT.rows), [bizT.rows]);
  const [book, setBook] = useView("tx.book", "all");
  const [year, setYear] = useState(today().slice(0, 4));
  const [month, setMonth] = useState("");
  const [direction, setDirection] = useState("");
  const [check, setCheck] = useState(false);
  const [q, setQ] = useState("");
  const [show, setShow] = useState(PAGE);
  const [editing, setEditing] = useState(null);
  const [busy, setBusy] = useState("");
  const [feed, setFeed] = useState(null);                       // when the nightly reader last ran (backend/semasa/money_feed.py)
  useEffect(() => { supabase.from(TABLES.settings).select("value").eq("key", "transactions_state").maybeSingle().then(({ data }) => setFeed(data?.value || null)); }, []);
  const read = feedLine(feed, lang);
  const missing = /semasa_transactions/.test(txT.error || "");

  const years = useMemo(() => [...new Set([today().slice(0, 4), ...txT.rows.map((x) => String(x.tx_date).slice(0, 4))])].sort().reverse(), [txT.rows]);
  const pick = book === "all" || book === PERSONAL || businesses.some((b) => b.id === book) ? book : "all";
  const inBook = useMemo(() => filterTx(txT.rows, { year, month, book: pick, q }), [txT.rows, year, month, pick, q]);
  const rows = useMemo(() => filterTx(inBook, { direction, check }), [inBook, direction, check]);
  const sum = useMemo(() => txSummary(inBook), [inBook]);
  const bookName = (x) => (x.business_id ? businesses.find((b) => b.id === x.business_id)?.name || x.business_id : t("Peribadi", "Personal"));

  async function run(key, fn, ok) {
    setBusy(key);
    try { const { error } = await fn(); if (error) throw new Error(errText(error)); txT.reload(); onToast(ok, "ok"); return true; }
    catch (e) { onToast(e.message, "danger"); return false; } finally { setBusy(""); }
  }
  async function save(form) {
    const bad = validateTx(form);
    if (bad.length) return onToast(t("Lengkapkan: {f}", "Fill in: {f}", { f: bad.join(", ") }), "danger");
    const row = txRow(form);
    const done = await run("save", () => (form.id ? supabase.from(TABLES.transactions).update(row).eq("id", form.id)
      : supabase.from(TABLES.transactions).insert({ ...row, source: "manual", created_by: user?.id || null })), t("Disimpan.", "Saved."));
    if (done) setEditing(null);
  }
  const confirmRow = (x) => run(x.id, () => supabase.from(TABLES.transactions).update({ needs_check: false }).eq("id", x.id), t("Disahkan; kini dikira dalam jumlah.", "Confirmed; now counted in the totals."));
  function remove(x) {
    if (window.confirm(t("Padam {n}?", "Delete {n}?", { n: `${x.merchant} · ${money(x.amount, { currency: x.currency })}` }))) run(x.id, () => supabase.from(TABLES.transactions).delete().eq("id", x.id), t("Dipadam.", "Deleted."));
  }
  const edit = (x) => setEditing({ ...blankTx(today()), ...x, amount: String(x.amount), amount_myr: x.amount_myr ?? "" });

  const tiles = [
    { label: t("Wang masuk", "Money in"), value: money(sum.in, { currency: "MYR" }), icon: ArrowDownLeft, hint: t("yang sudah disahkan", "confirmed only") },
    { label: t("Wang keluar", "Money out"), value: money(sum.out, { currency: "MYR" }), icon: ArrowUpRight, hint: sum.foreign ? t("{n} bayaran asing tanpa nilai RM tidak dikira", "{n} foreign payments with no RM figure left out", { n: sum.foreign }) : t("yang sudah disahkan", "confirmed only") },
    { label: t("Bersih", "Net"), value: money(sum.net, { currency: "MYR" }), icon: Scale, hint: t("{n} transaksi", "{n} transactions", { n: sum.count }), tone: sum.net < 0 ? "danger" : "" },
    { label: t("Perlu disemak", "To check"), value: String(sum.check), icon: CircleHelp, tone: sum.check ? "warn" : "",
      hint: t("masuk {a} · keluar {b}, belum dikira", "in {a} · out {b}, not counted yet", { a: money(sum.checkIn, { currency: "MYR" }), b: money(sum.checkOut, { currency: "MYR" }) }) },
  ];
  const chip = (on) => `rounded-pill px-3 py-1 text-xs font-medium ${on ? "bg-ink text-bg" : "bg-surface-2 text-muted hover:text-ink"}`;

  return (
    <main className="mx-auto max-w-page px-4 pb-20 pt-10 sm:px-6" data-transactions>
      <motion.div variants={fadeUp} initial="hidden" animate="show" className="mb-6 flex flex-wrap items-end justify-between gap-3">
        <div>
          <h1 className="font-display text-3xl">{t("Transaksi", "Transactions")}</h1>
          <p className="mt-1 max-w-2xl text-sm text-muted">{t("Semua wang masuk dan keluar, peribadi dan setiap perniagaan. Yang bertanda Semak belum masuk jumlah sehingga anda sahkan.",
            "All money in and out, personal and each business. Rows marked Check stay out of the totals until you confirm them.")}</p>
          {read && <p className={`mt-1 text-xs ${read.bad ? "text-warn" : "text-muted"}`} data-feed>{read.text}</p>}
        </div>
        <Button onClick={() => setEditing(blankTx(today()))}><Plus size={14} /> {t("Tambah", "Add")}</Button>
      </motion.div>

      {missing && <p className="mb-4 rounded-tile bg-warn/10 p-3 text-sm text-warn">{t("Jadual belum ada: jalankan supabase/113_tax_and_transactions.sql sekali.", "The table is not there yet: run supabase/113_tax_and_transactions.sql once.")}</p>}
      {txT.error && !missing && <p className="mb-4 rounded-tile bg-danger/10 p-3 text-sm text-danger">{txT.error}</p>}

      <div role="tablist" aria-label={t("Buku siapa", "Whose books")} className="mb-4 flex flex-wrap gap-1.5" data-book-picker>
        {[["all", t("Semua", "All")], [PERSONAL, t("Peribadi", "Personal")], ...businesses.map((b) => [b.id, b.name])].map(([id, label]) => (
          <button key={id} type="button" role="tab" aria-selected={id === pick} onClick={() => { setBook(id); setShow(PAGE); }} data-book={id} className={chip(id === pick)}>{label}</button>
        ))}
      </div>

      <div className="mb-6 grid gap-3 sm:grid-cols-2 xl:grid-cols-4">
        {tiles.map((s) => (
          <Card key={s.label} className={`p-4 ${s.tone === "warn" ? "border-warn/40" : ""}`}>
            <div className="flex items-center justify-between"><span className="text-xs font-medium text-muted">{s.label}</span><s.icon size={16} className="text-muted" /></div>
            <p className={`mt-2 font-display text-2xl tabular-nums ${s.tone === "danger" ? "text-danger" : ""}`}>{s.value}</p>
            <p className="mt-0.5 text-xs text-muted">{s.hint}</p>
          </Card>
        ))}
      </div>

      <div className="mb-3 flex flex-wrap items-center gap-2">
        <Select aria-label={t("Tahun", "Year")} value={year} onChange={setYear} options={[["", t("Semua tahun", "All years")], ...years.map((y) => [y, y])]} />
        <Select aria-label={t("Bulan", "Month")} value={month} onChange={setMonth} options={[["", t("Semua bulan", "All months")], ...MONTHS[L ? "en" : "bm"].map((m, i) => [String(i + 1).padStart(2, "0"), m])]} />
        <Select aria-label={t("Arah", "Direction")} value={direction} onChange={setDirection} options={[["", t("Masuk dan keluar", "In and out")], ...DIRECTIONS.map((d) => [d, w(DIRECTION_WORDS, d)])]} />
        <button type="button" aria-pressed={check} onClick={() => setCheck((v) => !v)} className={chip(check)} data-check-only>{t("Perlu disemak sahaja", "To check only")}</button>
        <Input className="min-w-[180px] flex-1" value={q} onChange={(e) => setQ(e.target.value)} placeholder={t("Cari nama, rujukan, jumlah", "Search name, reference, amount")} aria-label={t("Cari transaksi", "Search transactions")} />
      </div>

      <Card className="divide-y divide-line/70">
        {rows.slice(0, show).map((x) => {
          const rm = txMYR(x);
          return (
            <div key={x.id} className="flex flex-wrap items-start gap-x-4 gap-y-1 px-4 py-3 text-sm" data-tx={x.id}>
              <span className="w-20 shrink-0 tabular-nums text-muted">{fmtDate(x.tx_date)}</span>
              <div className="min-w-0 flex-1 basis-48">
                <p className="break-words font-medium">{x.merchant}</p>
                {x.description && <p className="break-words text-xs text-muted">{x.description}</p>}
                <p className="mt-1 flex flex-wrap items-center gap-1.5 text-xs text-muted">
                  <span className="rounded-pill bg-surface-2 px-2 py-0.5">{bookName(x)}</span>
                  <span className="rounded-pill bg-surface-2 px-2 py-0.5">{w(TX_CATEGORY_WORDS, x.category)}</span>
                  {x.needs_check && <span className="rounded-pill bg-warn/10 px-2 py-0.5 text-warn">{t("Semak", "Check")}</span>}
                  {x.method && <span>{x.method}{x.account_last4 ? ` ···${x.account_last4}` : ""}</span>}
                </p>
                {x.notes && <p className="mt-1 break-words text-xs text-muted">{x.notes}</p>}
              </div>
              <div className="ml-auto text-right tabular-nums">
                <p className={`font-medium ${x.direction === "in" ? "text-ok" : ""}`}>{x.direction === "in" ? "+" : x.direction === "out" ? "−" : ""}{money(x.amount, { currency: x.currency })}</p>
                {String(x.currency).toUpperCase() !== "MYR" && <p className="text-xs text-muted">{rm == null ? t("RM tidak diketahui", "RM not known") : `≈ ${money(rm, { currency: "MYR" })}`}</p>}
                <div className="mt-1 flex justify-end gap-1">
                  {x.needs_check && <Button size="sm" variant="ghost" disabled={busy === x.id} onClick={() => confirmRow(x)} title={t("Sahkan", "Confirm")} aria-label={t("Sahkan", "Confirm")}><Check size={13} /></Button>}
                  <Button size="sm" variant="ghost" onClick={() => edit(x)} title={t("Sunting", "Edit")} aria-label={t("Sunting", "Edit")}><Pencil size={13} /></Button>
                  <Button size="sm" variant="ghost" disabled={busy === x.id} onClick={() => remove(x)} title={t("Padam", "Delete")} aria-label={t("Padam", "Delete")}><Trash2 size={13} /></Button>
                </div>
              </div>
            </div>
          );
        })}
        {!rows.length && !txT.loading && <p className="px-4 py-8 text-center text-sm text-muted">{t("Tiada transaksi untuk pilihan ini.", "No transactions for this choice.")}</p>}
      </Card>
      {rows.length > show && <div className="mt-4 text-center"><Button variant="ghost" onClick={() => setShow((n) => n + PAGE)}>{t("Tunjuk {n} lagi", "Show {n} more", { n: Math.min(PAGE, rows.length - show) })}</Button></div>}

      <Modal open={Boolean(editing)} onClose={() => setEditing(null)} title={editing?.id ? t("Sunting transaksi", "Edit transaction") : t("Transaksi baharu", "New transaction")}>
        {editing && <TxForm form={editing} setForm={setEditing} onSave={() => save(editing)} busy={busy === "save"} t={t} w={w} L={L} />}
      </Modal>
    </main>
  );
}

function TxForm({ form, setForm, onSave, busy, t, w, L }) {
  const set = (k) => (e) => setForm({ ...form, [k]: e?.target ? (e.target.type === "checkbox" ? e.target.checked : e.target.value) : e });
  return (
    <form className="grid gap-3 sm:grid-cols-2" onSubmit={(e) => { e.preventDefault(); onSave(); }}>
      <label><Label>{t("Tarikh", "Date")}</Label><Input type="date" value={form.tx_date} onChange={set("tx_date")} /></label>
      <label><Label>{t("Arah", "Direction")}</Label><Select className="w-full" value={form.direction} onChange={set("direction")} options={DIRECTIONS.map((d) => [d, w(DIRECTION_WORDS, d)])} /></label>
      <label className="sm:col-span-2"><Label>{t("Kedai / pembayar", "Shop / payer")}</Label><Input value={form.merchant} onChange={set("merchant")} /></label>
      <label><Label>{t("Jumlah", "Amount")}</Label><Input type="number" step="0.01" min="0" value={form.amount} onChange={set("amount")} /></label>
      <label><Label>{t("Mata wang", "Currency")}</Label><Input value={form.currency} onChange={set("currency")} maxLength={3} /></label>
      <label><Label>{t("Nilai RM (bayaran asing)", "RM charged (foreign payment)")}</Label><Input type="number" step="0.01" min="0" value={form.amount_myr} onChange={set("amount_myr")} /></label>
      <label><Label>{t("Kategori", "Category")}</Label><Select className="w-full" value={form.category} onChange={set("category")} options={TX_CATEGORIES.map((c) => [c, w(TX_CATEGORY_WORDS, c)])} /></label>
      <BusinessSelect value={form.business_id} onChange={(v) => setForm({ ...form, business_id: v })} />
      {bookOf(form) === PERSONAL && form.direction === "out" && (
        <label><Label>{t("Pelepasan cukai", "Tax relief")}</Label><Select className="w-full" value={form.relief} onChange={set("relief")} options={[["", t("Tiada", "None")], ...RELIEFS.filter((r) => !r.auto && !r.fixed).map((r) => [r.code, L ? r.en : r.bm])]} /></label>
      )}
      <label><Label>{t("Cara bayar", "Payment method")}</Label><Input value={form.method} onChange={set("method")} /></label>
      <label><Label>{t("4 angka akhir akaun", "Last 4 digits of the account")}</Label><Input value={form.account_last4} onChange={set("account_last4")} maxLength={4} inputMode="numeric" /></label>
      <label className="sm:col-span-2"><Label>{t("Rujukan", "Reference")}</Label><Input value={form.reference} onChange={set("reference")} /></label>
      <label className="sm:col-span-2"><Label>{t("Keterangan", "Description")}</Label><Input value={form.description} onChange={set("description")} /></label>
      <label className="sm:col-span-2"><Label>{t("Nota", "Notes")}</Label><TextArea rows={2} value={form.notes} onChange={set("notes")} /></label>
      <label className="flex items-center gap-2 text-sm sm:col-span-2"><input type="checkbox" checked={Boolean(form.needs_check)} onChange={set("needs_check")} /> {t("Masih perlu disemak (jangan kira lagi)", "Still to check (do not count yet)")}</label>
      <div className="flex justify-end sm:col-span-2"><Button type="submit" disabled={busy}>{t("Simpan", "Save")}</Button></div>
    </form>
  );
}
