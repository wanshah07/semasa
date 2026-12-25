import { useEffect, useMemo, useState } from "react";
import { motion } from "framer-motion";
import { CalendarClock, Calculator, ExternalLink, PiggyBank, Wallet } from "lucide-react";
import { fadeUp } from "../design/motion";
import { TABLES, errText, supabase } from "../lib/SupabaseClient";
import { useLang } from "../lib/i18n";
import { useTable } from "../lib/hooks";
import { daysBetween, fmtDate, money } from "../lib/billing";
import { amountMYR } from "../lib/receipts";
import { businessList } from "../lib/businesses";
import { taxBooks } from "../lib/transactions";
import { CHECKED, CLEARANCE, PAPERS, SOURCES, YEARS, cp500Dates, deadlines, estimateTax, nextDeadline } from "../lib/tax";
import Button from "../components/ui/Button";
import Card from "../components/ui/Card";
import { Input, Label, Segmented } from "../components/ui/Field";

/* Cukai (Wan, 25 Dec 2026): the year's tax for one person with a salary and one or more enterprises. The rules and the arithmetic
   are lib/tax.js; the business figures come from invoices, receipts and confirmed transactions (lib/transactions.js taxBooks).
   Only what Wan types is kept (semasa_tax_years, one row a year). It is an estimate to plan with: nothing is filed from here. */

const today = () => new Date(Date.now() + 8 * 3600_000).toISOString().slice(0, 10);
const FIELDS = [
  ["salary", "Gaji setahun (kasar, borang EA)", "Salary for the year (gross, Form EA)"],
  ["other", "Pendapatan lain (sewa, royalti)", "Other income (rent, royalty)"],
  ["adjust", "Pelarasan untung perniagaan (+/−)", "Business profit adjustment (+/−)"],
  ["pcb", "PCB sudah dipotong", "PCB already deducted"],
  ["cp500", "CP500 sudah dibayar", "CP500 already paid"],
  ["zakat", "Zakat dibayar", "Zakat paid"],
];

export default function TaxTab({ onToast }) {
  const { t, lang } = useLang();
  const en = lang === "en";
  const word = (x) => (en ? x.en : x.bm);
  const rm = (n) => money(n, { currency: "MYR" });
  const day = today();
  const [year, setYear] = useState(Number(day.slice(0, 4)) >= 2027 && day > "2027-07-15" ? 2027 : 2026);
  const yearsT = useTable(TABLES.taxYears, { enabled: true, order: "year", limit: 20, realtime: false });
  const docsT = useTable(TABLES.billingDocs, { enabled: true, limit: 3000, realtime: false });
  const rcptT = useTable(TABLES.receipts, { enabled: true, order: "doc_date", limit: 3000, realtime: false });
  const txT = useTable(TABLES.transactions, { enabled: true, order: "tx_date", limit: 3000, realtime: false });
  const bizT = useTable(TABLES.businesses, { enabled: true, order: "sort", ascending: true, limit: 50, realtime: false });
  const stored = useMemo(() => yearsT.rows.find((r) => Number(r.year) === year)?.data || {}, [yearsT.rows, year]);
  const [form, setForm] = useState({});
  const [dirty, setDirty] = useState(false);
  const [busy, setBusy] = useState(false);
  useEffect(() => { if (!dirty) setForm(stored); }, [stored]); // eslint-disable-line react-hooks/exhaustive-deps
  const missing = /semasa_t(ax_years|ransactions)/.test(`${yearsT.error || ""}${txT.error || ""}`);

  const books = useMemo(() => taxBooks({ year, docs: docsT.rows, txs: txT.rows, receipts: rcptT.rows, businesses: businessList(bizT.rows), receiptMYR: amountMYR }), [year, docsT.rows, txT.rows, rcptT.rows, bizT.rows]);
  const zakat = form.zakat === undefined || form.zakat === "" ? books.zakat : form.zakat;
  const est = useMemo(() => estimateTax({ year, salary: form.salary, other: form.other, business: books.profit + (Number(form.adjust) || 0), typed: form.reliefs || {}, found: books.found, zakat, pcb: form.pcb, cp500: form.cp500 }), [year, form, books, zakat]);
  const next = nextDeadline(year, day);
  const put = (k, v) => { setDirty(true); setForm((f) => ({ ...f, [k]: v })); };
  const putRelief = (code, v) => { const reliefs = { ...(form.reliefs || {}) }; if (v === "") delete reliefs[code]; else reliefs[code] = v; put("reliefs", reliefs); };

  async function save(data, quiet = false) {
    setBusy(true);
    try {
      const { error } = await supabase.from(TABLES.taxYears).upsert({ year, data });
      if (error) throw new Error(errText(error));
      setDirty(false); yearsT.reload();
      if (!quiet) onToast(t("Disimpan.", "Saved."), "ok");
    } catch (e) { onToast(e.message, "danger"); } finally { setBusy(false); }
  }
  const tick = (id) => { const data = { ...form, papers: { ...(form.papers || {}), [id]: !form.papers?.[id] } }; setForm(data); save(data, true); };
  const ready = PAPERS.filter((p) => form.papers?.[p.id]).length;
  const STATUS = { official: ["bg-ok/10 text-ok", t("LHDN", "LHDN")], reported: ["bg-surface-2 text-muted", t("Laporan media", "Press report")], expected: ["bg-warn/10 text-warn", t("Jangkaan", "Expected")] };
  const Tag = ({ s }) => <span className={`shrink-0 rounded-pill px-2 py-0.5 text-[11px] ${STATUS[s][0]}`}>{STATUS[s][1]}</span>;
  const Src = ({ id }) => <a className="inline-flex items-center gap-1 underline underline-offset-2 hover:text-ink" href={SOURCES[id].url} target="_blank" rel="noreferrer">{SOURCES[id].label} <ExternalLink size={11} /></a>;

  const tiles = [
    { label: t("Tarikh seterusnya", "Next date"), value: next ? fmtDate(next.date) : t("Selesai", "Done"), icon: CalendarClock, hint: next ? `${word(next)} · ${t("{n} hari lagi", "{n} days left", { n: daysBetween(day, next.date) })}` : "" },
    { label: t("Anggaran cukai", "Estimated tax"), value: rm(est.tax), icon: Calculator, hint: t("atas pendapatan bercukai {a}", "on chargeable income of {a}", { a: rm(est.chargeable) }) },
    { label: est.balance < 0 ? t("Anggaran bayaran balik", "Estimated refund") : t("Baki perlu dibayar", "Balance to pay"), value: rm(Math.abs(est.balance)), icon: Wallet, hint: t("selepas {a} yang sudah dibayar", "after {a} already paid", { a: rm(est.paid) }) },
    { label: t("Cukai kerana perniagaan", "Tax caused by the business"), value: rm(est.fromBusiness), icon: PiggyBank, hint: t("jumlah yang elok diasingkan", "worth keeping aside") },
  ];

  return (
    <main className="mx-auto max-w-page px-4 pb-20 pt-10 sm:px-6" data-tax>
      <motion.div variants={fadeUp} initial="hidden" animate="show" className="mb-6 flex flex-wrap items-end justify-between gap-3">
        <div>
          <h1 className="font-display text-3xl">{t("Cukai", "Tax")}</h1>
          <p className="mt-1 max-w-2xl text-sm text-muted">{t("Enterprise bukan pembayar cukai berasingan: gaji dan untung semua enterprise masuk dalam satu Borang B. Ini anggaran untuk merancang, bukan pemfailan.",
            "An enterprise is not a separate taxpayer: salary and the profit of every enterprise go on one Form B. This is an estimate to plan with, not a filing.")}</p>
        </div>
        <Segmented value={String(year)} onChange={(v) => { setDirty(false); setYear(Number(v)); setForm(yearsT.rows.find((r) => Number(r.year) === Number(v))?.data || {}); }}
          options={YEARS.map((y) => [String(y), t("TT {y} (fail {n})", "YA {y} (file {n})", { y, n: y + 1 })])} />
      </motion.div>

      {missing && <p className="mb-4 rounded-tile bg-warn/10 p-3 text-sm text-warn">{t("Jadual belum ada: jalankan supabase/113_tax_and_transactions.sql sekali. Kiraan masih boleh dicuba, tetapi tidak disimpan.", "The tables are not there yet: run supabase/113_tax_and_transactions.sql once. The estimate still works but is not saved.")}</p>}

      <div className="mb-6 grid gap-3 sm:grid-cols-2 xl:grid-cols-4">
        {tiles.map((s) => (
          <Card key={s.label} className="p-4">
            <div className="flex items-center justify-between"><span className="text-xs font-medium text-muted">{s.label}</span><s.icon size={16} className="text-muted" /></div>
            <p className="mt-2 font-display text-2xl tabular-nums">{s.value}</p>
            <p className="mt-0.5 text-xs text-muted">{s.hint}</p>
          </Card>
        ))}
      </div>

      {books.unchecked > 0 && <p className="mb-6 rounded-tile bg-warn/10 p-3 text-sm text-warn" data-tax-unchecked>{t("{n} transaksi perniagaan belum disemak (wang masuk {a}) dan belum dikira di sini. ", "{n} business transactions are not checked yet (money in {a}) and are not counted here. ", { n: books.unchecked, a: rm(books.uncheckedIn) })}<a className="underline" href="#transaksi">{t("Semak di Transaksi", "Check them in Transactions")}</a></p>}

      <div className="grid gap-6 lg:grid-cols-2">
        <Card className="p-5">
          <h2 className="font-display text-xl">{t("Pendapatan", "Income")}</h2>
          <div className="mt-3 space-y-2">
            {books.businesses.map((b) => (
              <div key={b.id} className="rounded-tile bg-surface-2/60 p-3 text-sm" data-tax-business={b.id}>
                <div className="flex justify-between gap-3 font-medium"><span>{b.name}</span><span className="tabular-nums">{rm(b.profit)}</span></div>
                <p className="mt-0.5 text-xs text-muted">{t("Invois {a} · jualan lain {b} · belanja {c}", "Invoices {a} · other sales {b} · expenses {c}", { a: rm(b.invoiced), b: rm(b.sales), c: rm(b.expenses) })}</p>
              </div>
            ))}
          </div>
          <form className="mt-4 grid gap-3 sm:grid-cols-2" onSubmit={(e) => { e.preventDefault(); save(form); }}>
            {FIELDS.map(([k, bm, e2]) => (
              <label key={k}><Label>{en ? e2 : bm}</Label><Input type="number" step="0.01" value={form[k] ?? ""} placeholder={k === "zakat" && books.zakat ? String(books.zakat) : "0"} onChange={(e) => put(k, e.target.value)} data-tax-field={k} /></label>
            ))}
            <p className="text-xs text-muted sm:col-span-2">{t("Invois dikira pada tahun ia dikeluarkan, walaupun belum dibayar. Guna pelarasan untuk elaun modal, belanja tanpa resit di Semasa atau bahagian peribadi.",
              "An invoice counts in the year it is issued, even if unpaid. Use the adjustment for capital allowance, expenses not in Semasa, or a private share.")}</p>
            <div className="flex justify-end sm:col-span-2"><Button type="submit" disabled={busy || !dirty}>{t("Simpan", "Save")}</Button></div>
          </form>
        </Card>

        <Card className="p-5">
          <h2 className="font-display text-xl">{t("Pengiraan", "Working")}</h2>
          <dl className="mt-3 divide-y divide-line/70 text-sm" data-tax-working>
            {[[t("Jumlah pendapatan", "Total income"), est.income], [t("Tolak pelepasan", "Less reliefs"), -est.relief], [t("Pendapatan bercukai", "Chargeable income"), est.chargeable],
              [t("Cukai ikut kadar", "Tax by the scale"), est.gross], [t("Tolak rebat (bercukai RM35,000 ke bawah)", "Less rebate (chargeable RM35,000 or less)"), -est.rebate],
              [t("Tolak zakat", "Less zakat"), -Math.min(Number(zakat) || 0, est.gross - est.rebate)], [t("Cukai kena bayar", "Tax payable"), est.tax], [t("Tolak PCB dan CP500", "Less PCB and CP500"), -est.paid]].map(([k, v]) => (
              <div key={k} className="flex justify-between gap-4 py-2"><dt className="text-muted">{k}</dt><dd className="tabular-nums">{v < 0 ? "−" : ""}{rm(Math.abs(v))}</dd></div>
            ))}
            <div className="flex justify-between gap-4 py-2 font-medium"><dt>{est.balance < 0 ? t("Bayaran balik", "Refund") : t("Baki", "Balance")}</dt><dd className="tabular-nums">{rm(Math.abs(est.balance))}</dd></div>
          </dl>
          <p className="mt-3 text-xs text-muted">{year >= 2027
            ? t("Kadar TT 2027 daripada Rang Undang-Undang Kewangan 2026: lulus Dewan Rakyat 30 Nov dan Dewan Negara 22 Dis 2026, warta belum disahkan.", "YA 2027 rates from the Finance Bill 2026: passed by the Dewan Rakyat on 30 Nov and the Dewan Negara by 22 Dec 2026; gazette not confirmed.")
            : t("Kadar LHDN bagi TT 2023 hingga 2025; tiada perubahan diumumkan untuk TT 2026.", "LHDN's scale for YA 2023 to 2025; no change was announced for YA 2026.")} {year >= 2027 ? <><Src id="bill" /> · <Src id="budgetDetail" /></> : <Src id="rate" />}</p>
        </Card>
      </div>

      <Card className="mt-6 p-5">
        <h2 className="font-display text-xl">{t("Pelepasan", "Reliefs")}</h2>
        <p className="mt-1 text-sm text-muted">{t("Kosong = guna jumlah yang ditanda dalam Transaksi. Lebih had tidak dikira.", "Blank = use what is tagged in Transactions. Anything over the limit is not counted.")}</p>
        <div className="mt-4 grid gap-x-6 gap-y-3 md:grid-cols-2">
          {est.reliefs.map((r) => (
            <div key={r.code} className="flex items-center gap-3 text-sm" data-relief={r.code}>
              <div className="min-w-0 flex-1"><p>{en ? r.en : r.bm}</p><p className={`text-xs ${r.over ? "text-warn" : "text-muted"}`}>{r.cap == null ? t("ikut bilangan anak", "by number of children") : t("had {a}", "limit {a}", { a: rm(r.cap) })}{r.over ? ` · ${t("dikira {a} sahaja", "only {a} counted", { a: rm(r.claim) })}` : ""}{r.found > 0 ? ` · ${t("dalam Transaksi {a}", "in Transactions {a}", { a: rm(r.found) })}` : ""}</p></div>
              {r.auto ? <span className="tabular-nums">{rm(r.claim)}</span>
                : r.fixed ? <input type="checkbox" className="h-5 w-5" aria-label={en ? r.en : r.bm} checked={Number(form.reliefs?.[r.code]) > 0} onChange={(e) => putRelief(r.code, e.target.checked ? r.cap : "")} />
                : <div className="w-32 shrink-0"><Input type="number" min="0" step="0.01" aria-label={en ? r.en : r.bm} value={form.reliefs?.[r.code] ?? ""} placeholder={String(r.found || 0)} onChange={(e) => putRelief(r.code, e.target.value)} /></div>}
            </div>
          ))}
        </div>
        <div className="mt-4 flex flex-wrap items-center justify-between gap-3">
          <p className="text-xs text-muted">{year >= 2027 ? <><Src id="budget" /> · <Src id="budgetDetail" /></> : <><Src id="relief" /> · <Src id="relief26" /></>}</p>
          <Button disabled={busy || !dirty} onClick={() => save(form)}>{t("Simpan", "Save")}</Button>
        </div>
      </Card>

      <div className="mt-6 grid gap-6 lg:grid-cols-2">
        <Card className="p-5">
          <h2 className="font-display text-xl">{t("Tarikh", "Dates")}</h2>
          <ul className="mt-3 divide-y divide-line/70 text-sm" data-tax-dates>
            {deadlines(year).map((x) => (
              <li key={x.date} className={`flex items-center gap-3 py-2 ${x.date < day ? "opacity-50" : ""}`}><span className="w-20 shrink-0 tabular-nums">{fmtDate(x.date)}</span><span className="min-w-0 flex-1">{word(x)}</span><Tag s={x.status} /></li>
            ))}
          </ul>
          <p className="mt-3 text-sm"><span className="font-medium">CP500</span> <span className="text-muted">{t("(jika LHDN hantar notis): {d}. Pindaan CP502 sebelum 30 Jun, kedua sebelum 31 Okt.", "(if LHDN sends the notice): {d}. Revise with CP502 by 30 June, again by 31 October.", { d: cp500Dates(year).map(fmtDate).join(" · ") })}</span></p>
          <p className="mt-2 text-sm text-muted">{t("Lewat bayar: tambahan 10% atas baki. Lewat hantar borang: 15% hingga 45% ikut tempoh lewat. Simpan rekod 7 tahun.", "Paying late adds 10% to the balance. Filing late: 15% to 45% by how late. Keep records for 7 years.")}</p>
          <p className="mt-2 text-sm text-muted">{t("e-Invois: jualan setahun bawah RM3 juta dikecualikan (sejak 1 Sep 2026).", "e-Invoice: annual sales below RM3 million are exempt (since 1 Sep 2026).")}</p>
          <p className="mt-3 flex flex-wrap gap-x-2 gap-y-1 text-xs text-muted"><Src id="filing" /><Src id="cp500" /><Src id="penalty" /><Src id="duties" /><Src id="einvoice" /></p>
        </Card>

        <Card className="p-5">
          <h2 className="font-display text-xl">{t("Dokumen sebelum fail", "Papers before filing")} <span className="text-sm text-muted">{ready}/{PAPERS.length}</span></h2>
          <ul className="mt-3 space-y-1.5 text-sm" data-tax-papers>
            {PAPERS.map((p) => (
              <li key={p.id}><label className="flex cursor-pointer items-start gap-3 rounded-tile px-2 py-1.5 hover:bg-surface-2/60"><input type="checkbox" className="mt-0.5 h-4 w-4" checked={Boolean(form.papers?.[p.id])} disabled={busy} onChange={() => tick(p.id)} /><span className={form.papers?.[p.id] ? "text-muted line-through" : ""}>{word(p)}</span></label></li>
            ))}
          </ul>
        </Card>
      </div>

      <h2 className="mb-3 mt-8 font-display text-xl">{t("Tax clearance: dua surat yang berbeza", "Tax clearance: two different papers")}</h2>
      <div className="grid gap-6 lg:grid-cols-2">
        {CLEARANCE.map((c) => (
          <Card key={c.id} className="p-5" data-clearance={c.id}>
            <p className="text-xs font-medium text-muted">{c.who === "enterprise" ? "Enterprise" : t("Individu bekerja", "Employed individual")}</p>
            <h3 className="mt-1 text-lg font-medium">{word(c)}</h3>
            <p className="mt-1 text-sm">{en ? c.whatEn : c.whatBm}</p>
            <ul className="mt-3 list-disc space-y-1 pl-5 text-sm text-muted">{(en ? c.stepsEn : c.stepsBm).map((x) => <li key={x}>{x}</li>)}</ul>
            <p className="mt-3 flex flex-wrap gap-2 text-xs text-muted">{c.sources.map((id) => <Src key={id} id={id} />)}</p>
          </Card>
        ))}
      </div>
      <p className="mt-3 text-sm text-muted">{t("Tutup enterprise: maklumkan LHDN secara bertulis dan hantar Borang B terakhir.", "Closing an enterprise: tell LHDN in writing and file the last Form B.")} <Src id="navigasi" /></p>
      <p className="mt-6 text-xs text-muted">{t("Fakta disemak {d}. Tarikh 2027 bertanda Jangkaan mengikut program 2026; sahkan bila LHDN keluarkan Program Memfail 2027.", "Facts checked {d}. 2027 dates marked Expected follow the 2026 programme; confirm when LHDN issues the 2027 one.", { d: fmtDate(CHECKED) })}</p>
    </main>
  );
}
