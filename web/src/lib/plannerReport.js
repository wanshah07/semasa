/* Perancang, the reports (Wan, 26 Dec 2026): one report is { title, sub, sections: [{ title, head, rows, total, note }] }, drawn the same way
   on paper (the browser's print dialog, whose "Save as PDF" makes the file) and in Excel. A number in a row stays a number, so Excel
   can add it up. Built from the page's own figures; nothing is sent anywhere. web/plannerMoney.test.mjs reads it. */
import { fmtDate } from "./billing.js";
import { DIRECTION_WORDS, TX_CATEGORY_WORDS, filterTx, txMYR } from "./transactions.js";
import { budgetMonth, budgetYear, reliefLeft } from "./plannerMoney.js";
import { KINDS, collect } from "./planner.js";

export const REPORTS = {
  money: ["Ringkasan kewangan", "Financial summary"], relief: ["Pelepasan cukai", "Tax reliefs"], tx: ["Senarai transaksi", "Transaction list"], plan: ["Kalendar dan tarikh", "Calendar and dates"],
};
const MONTHS = { bm: ["Januari", "Februari", "Mac", "April", "Mei", "Jun", "Julai", "Ogos", "September", "Oktober", "November", "Disember"], en: ["January", "February", "March", "April", "May", "June", "July", "August", "September", "October", "November", "December"] };
export const monthName = (month, lang = "bm") => `${MONTHS[lang === "en" ? "en" : "bm"][Number(month.slice(5, 7)) - 1]} ${month.slice(0, 4)}`;

/** `period` is "2027-01" or "2027". `data` is what the page holds: { today, book, bookName, budget, txs, receipts, subs, docs, … }. */
export function buildReport({ kind, period, lang = "bm", data }) {
  const L = lang === "en" ? 1 : 0, t = (bm, en) => (L ? en : bm);
  const cat = (c) => (TX_CATEGORY_WORDS[c] || [c, c])[L];
  const whole = period.length === 4;
  const when = whole ? t(`Tahun ${period}`, `Year ${period}`) : monthName(period, lang);
  const base = { title: REPORTS[kind][L], sub: [data.bookName, when].filter(Boolean).join(" · "), sections: [] };
  if (kind === "money") {
    const months = whole ? budgetYear({ year: period, ...data }) : [];
    const month = whole ? null : budgetMonth({ month: period, ...data });
    const sum = (k) => months.reduce((n, m) => n + m[k], 0);
    const T = whole ? Object.fromEntries(["income", "spent", "budget", "planned", "check", "checkIn", "foreign"].map((k) => [k, sum(k)])) : month.totals;
    base.sections.push({ title: t("Wang masuk dan keluar", "Money in and out"), head: [t("Perkara", "Item"), "RM"], rows: [[t("Wang masuk", "Money in"), T.income], [t("Wang keluar", "Money out"), -T.spent]], total: [t("Baki", "Left over"), T.income - T.spent],
      note: T.check || T.checkIn || T.foreign ? t(`Belum dikira: masuk RM${T.checkIn.toFixed(2)} dan keluar RM${T.check.toFixed(2)} yang belum disemak${T.foreign ? `, dan ${T.foreign} bayaran mata wang asing tanpa nilai RM` : ""}.`, `Not counted: RM${T.checkIn.toFixed(2)} in and RM${T.check.toFixed(2)} out still to be checked${T.foreign ? `, and ${T.foreign} foreign payments with no RM figure` : ""}.`) : "" });
    const parts = whole ? months.map((m) => budgetMonth({ month: m.month, ...data })) : [month];
    const rows = parts[0].rows.map((r, i) => { const all = parts.map((p) => p.rows[i]); const b = all.reduce((n, x) => n + (x.budget || 0), 0), s = all.reduce((n, x) => n + x.spent, 0); return [cat(r.code), b, s, b ? b - s : null]; }).filter((r) => r[1] || r[2]);
    base.sections.push({ title: t("Bajet lawan belanja", "Budget against spending"), head: [t("Kategori", "Category"), t("Bajet", "Budget"), t("Belanja", "Spent"), t("Baki", "Left")], rows, total: [t("Jumlah", "Total"), T.budget, T.spent, T.budget ? T.budget - T.spent : null] });
    if (whole) base.sections.push({ title: t("Bulan demi bulan", "Month by month"), head: [t("Bulan", "Month"), t("Masuk", "In"), t("Bajet", "Budget"), t("Belanja", "Spent"), t("Baki", "Left over")], rows: months.map((m) => [monthName(m.month, lang), m.income, m.budget, m.spent, m.net]), total: [t("Jumlah", "Total"), T.income, T.budget, T.spent, T.income - T.spent] });
  }
  if (kind === "relief") {
    const year = Number(period.slice(0, 4));
    const rows = reliefLeft({ year, stored: data.stored?.[year] || {}, ...data });
    base.sub = t(`Tahun taksiran ${year}`, `Year of assessment ${year}`);
    base.sections.push({ title: t("Had, sudah dituntut dan baki", "Limit, claimed and left"), head: [t("Pelepasan", "Relief"), t("Had", "Limit"), t("Direkod", "Recorded"), t("Baki", "Left")], rows: rows.map((r) => [L ? r.en : r.bm, r.cap, r.used, r.left]),
      note: t("Had ialah maksimum yang dibenarkan LHDN. Tuntut hanya belanja sebenar yang memenuhi syarat dan ada resit. Bukan pemfailan.", "The limit is the most LHDN allows. Claim only what was really spent, meets the conditions and has a receipt. Not a filing.") });
  }
  if (kind === "tx") {
    const rows = filterTx(data.txs, { year: period.slice(0, 4), month: whole ? "" : period.slice(5), book: data.book }).reverse();
    base.sections.push({ title: t(`${rows.length} transaksi`, `${rows.length} transactions`), head: [t("Tarikh", "Date"), t("Pihak", "Party"), t("Kategori", "Category"), t("Arah", "Direction"), "RM", t("Semak", "Check")],
      rows: rows.map((x) => [fmtDate(x.tx_date), x.merchant, cat(x.category), (DIRECTION_WORDS[x.direction] || [x.direction, x.direction])[L], txMYR(x), x.needs_check ? t("belum", "not yet") : ""]) });
  }
  if (kind === "plan") {
    const from = whole ? `${period}-01-01` : `${period}-01`, to = whole ? `${period}-12-31` : `${period}-31`;
    const rows = collect({ ...data, from, to, posts: [] }).filter((e) => e.date >= from);
    base.sub = when;
    base.sections.push({ title: t("Tarikh", "Dates"), head: [t("Tarikh", "Date"), t("Masa", "Time"), t("Jenis", "Kind"), t("Perkara", "What"), "RM"],
      rows: rows.map((e) => [e.end ? `${fmtDate(e.date)} - ${fmtDate(e.end)}` : fmtDate(e.date), e.time, KINDS[e.kind][L], [L ? e.en : e.bm, e.who].filter(Boolean).join(" · "), e.currency === "MYR" ? e.amount : null]) });
  }
  return base;
}

const esc = (s) => String(s ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
const two = (n) => Number(n).toLocaleString("en-MY", { minimumFractionDigits: 2, maximumFractionDigits: 2 });
const cell = (v) => (v == null ? "" : typeof v === "number" ? (v < 0 ? `(${two(-v)})` : two(v)) : esc(v));

export function reportHtml(r, { lang = "bm", stamp = "", landscape = false } = {}) {
  const row = (cells, tag = "td") => `<tr>${cells.map((v) => `<${tag}${typeof v === "number" ? ' class="n"' : ""}>${cell(v)}</${tag}>`).join("")}</tr>`;
  const body = r.sections.map((s) => {
    const num = s.head.map((_, i) => [...s.rows, s.total || []].some((x) => typeof x[i] === "number"));
    return `<section><h2>${esc(s.title)}</h2><table><thead><tr>${s.head.map((h, i) => `<th${num[i] ? ' class="n"' : ""}>${esc(h)}</th>`).join("")}</tr></thead><tbody>${s.rows.map((x) => row(x)).join("") || `<tr><td colspan="${s.head.length}">${lang === "en" ? "Nothing recorded." : "Tiada rekod."}</td></tr>`}</tbody>${s.total ? `<tfoot>${row(s.total)}</tfoot>` : ""}</table>${s.note ? `<p class="note">${esc(s.note)}</p>` : ""}</section>`;
  }).join("");
  return `<!doctype html><html lang="${lang === "en" ? "en" : "ms"}"><head><meta charset="utf-8"><title>${esc(r.title)} ${esc(r.sub)}</title>
<link rel="preconnect" href="https://fonts.googleapis.com"><link href="https://fonts.googleapis.com/css2?family=Lora:wght@700&family=Open+Sans:wght@400;600;700&display=swap" rel="stylesheet">
<style>
@page { size: A4 ${landscape ? "landscape" : "portrait"}; margin: 16mm 14mm; }
body { font: 9.5pt/1.45 "Open Sans", system-ui, sans-serif; color: #12201c; margin: 0; }
header { background: #0b4a3a; color: #fff; padding: 12pt 14pt; -webkit-print-color-adjust: exact; print-color-adjust: exact; }
h1 { font: 700 19pt/1.2 Lora, Georgia, serif; margin: 0; } header p { margin: 3pt 0 0; font-size: 9pt; }
h2 { font: 700 12pt Lora, Georgia, serif; color: #0b4a3a; margin: 14pt 0 5pt; break-after: avoid; }
table { width: 100%; border-collapse: collapse; } thead { display: table-header-group; } tr { break-inside: avoid; }
th { text-align: left; font-weight: 600; font-size: 8.5pt; border-bottom: 1.2pt solid #0b4a3a; padding: 4pt 5pt; } td { border-bottom: .5pt solid #d7e0dc; padding: 4pt 5pt; vertical-align: top; }
.n { text-align: right; font-variant-numeric: tabular-nums; white-space: nowrap; } tfoot td { font-weight: 700; border-top: 1.2pt solid #0b4a3a; border-bottom: 0; }
.note { color: #55635e; font-size: 8.5pt; margin: 5pt 0 0; }
</style></head><body><header><h1>${esc(r.title)}</h1><p>${esc(r.sub)}${stamp ? ` · ${esc(stamp)}` : ""}</p></header>${body}</body></html>`;
}

/** One sheet a section. */
export function reportSheets(r) {
  const used = new Set();
  return r.sections.map((s) => {
    let sheet = s.title.replace(/[[\]*?/\\:]/g, " ").slice(0, 28);
    while (used.has(sheet)) sheet = `${sheet}'`; used.add(sheet);
    const line = (cells, bold) => s.head.map((_, i) => { const v = cells[i]; return v == null || v === "" ? null : typeof v === "number" ? { type: Number, value: Math.round(v * 100) / 100, format: "#,##0.00", ...(bold ? { fontWeight: "bold" } : {}) } : { type: String, value: String(v), wrap: true, ...(bold ? { fontWeight: "bold" } : {}) }; });
    return { sheet, columns: s.head.map((_, i) => ({ width: i === 0 ? 30 : 18 })),
      data: [[{ type: String, value: `${r.title} · ${r.sub}`, fontWeight: "bold" }], line(s.head, true), ...s.rows.map((x) => line(x)), ...(s.total ? [line(s.total, true)] : []), ...(s.note ? [[{ type: String, value: s.note }]] : [])] };
  });
}
export const reportFile = (r, ext) => `Semasa ${r.title} ${r.sub}`.replace(/[^\p{L}\p{N} .-]+/gu, " ").replace(/\s+/g, " ").trim() + `.${ext}`;

/* ---- browser side (not run by the test) ---- */
export async function saveExcel(r) {
  const { default: writeExcelFile } = await import("write-excel-file/browser");
  const blob = await writeExcelFile(reportSheets(r)).toBlob();
  const url = URL.createObjectURL(blob), a = document.createElement("a");
  a.href = url; a.download = reportFile(r, "xlsx"); document.body.appendChild(a); a.click(); a.remove();
  setTimeout(() => URL.revokeObjectURL(url), 30_000);
}
