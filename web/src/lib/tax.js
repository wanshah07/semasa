/* Cukai (Wan, 25 Dec 2026: "add tax segment, update tax clearance for enterprise and individual for 2027 from LHDN"). Rates,
   reliefs, dates and the estimate, with no reads and no React, so web/tax.test.mjs runs it under Node.

   One person, one return: a sole proprietor (enterprise) is not a separate taxpayer. Salary and the profit of every enterprise
   go on ONE Form B, taxed on one scale; that is why this page has one calculator and not one per business.

   EVERY FIGURE CARRIES HOW SURE IT IS, because hasil.gov.my could not be opened when this was written (25 Dec 2026):
   - "official": read in LHDN's own text through a search index of hasil.gov.my;
   - "reported": from the press or a tax site, not from LHDN;
   - "expected": not announced yet, worked out from the year before.
   A year's figures are corrected here, in one place, once LHDN publishes them. */

const r2 = (n) => Math.round((Number(n) || 0) * 100 + Number.EPSILON * 100) / 100;
const num = (v) => { const n = Number(v); return Number.isFinite(n) && n > 0 ? n : 0; };

export const CHECKED = "2026-12-25";
export const YEARS = [2026, 2027];

export const SOURCES = {
  rate: { label: "LHDN · Kadar Cukai (TT 2023 hingga 2025)", url: "https://www.hasil.gov.my/en/individu/kadar-cukai/", official: true },
  relief: { label: "LHDN · Pelepasan cukai TT 2025", url: "https://www.hasil.gov.my/wp-content/uploads/T2026_pelepasan-cukai-tt-2025.pdf", official: true },
  navigasi: { label: "LHDN · Navigasi HASiL 2026", url: "https://www.hasil.gov.my/wp-content/uploads/navigasi-hasil-2026.pdf", official: true },
  filing: { label: "LHDN · Program Memfail BN 2026", url: "https://www.hasil.gov.my/wp-content/uploads/program-memfail-bn-bagi-tahun-2026.pdf", official: true },
  cp500: { label: "LHDN · Bayaran Pendahuluan Anggaran Cukai (CP500)", url: "https://www.hasil.gov.my/en/individu/bayaran/bayaran-pendahuluan-anggaran-cukai/", official: true },
  penalty: { label: "LHDN · Kesalahan, Denda dan Penalti", url: "https://www.hasil.gov.my/en/perundangan/kesalahan-denda-dan-penalti/", official: true },
  duties: { label: "LHDN · Tanggungjawab Percukaian Individu (Perniagaan)", url: "https://www.hasil.gov.my/wp-content/uploads/T2025_tanggungjawab-percukaian-bagi-individu-perniagaan.pdf", official: true },
  spc: { label: "LHDN · GPHDN 2/2024, SPC individu", url: "https://www.hasil.gov.my/wp-content/uploads/20251101_garis-panduan-operasi-bil-2-tahun-2024-prosedur-permohonan-spc-individu.pdf", official: true },
  tcc: { label: "LHDN · GPHDN 1/2025, Sijil Pematuhan Cukai (TCC)", url: "https://www.hasil.gov.my/wp-content/uploads/garis-panduan-operasi-tcc-bil-1-2025.pdf", official: true },
  tccNews: { label: "LHDN · TCC, Dewan Siswa Mei 2026", url: "https://www.hasil.gov.my/wp-content/uploads/202605_dewan-siswa_sijil-pematuhan-cukai-tcc-menyemai-budaya-pematuhan-mengukuh-ekonomi-negara.pdf", official: true },
  einvoice: { label: "LHDN · Garis Masa Pelaksanaan e-Invois", url: "https://www.hasil.gov.my/en/e-invois/pelaksanaan-e-invois-di-malaysia/garis-masa-pelaksanaan-e-invois/", official: true },
  bill: { label: "RTM · Dewan Negara lulus 12 RUU (22 Dis 2026)", url: "https://berita.rtm.gov.my/nasional/senarai-berita-nasional/senarai-artikel/dewan-negara-lulus-12-ruu-sepanjang-persidangan-14-hari/", official: false },
  budget: { label: "Malay Mail · Belanjawan 2027, pelepasan RM12,000", url: "https://www.malaymail.com/news/malaysia/2026/10/09/budget-2027-individual-tax-relief-rises-to-rm12000-income-tax-percentage-lowered/238401", official: false },
  budgetDetail: { label: "MyTaxMate · Budget 2027 tax changes", url: "https://mytaxmate.my/guides/form-be/budget-2027-tax-changes", official: false },
  relief26: { label: "MyTaxMate · Senarai pelepasan cukai TT 2026", url: "https://mytaxmate.my/panduan/pelepasan/senarai-pelepasan-cukai", official: false },
};

/* The top of each band and its rate. TT 2026: LHDN's page shows 2023 to 2025; no change was announced for 2026 and PwC's 2026
   summary still carries it. TT 2027: the Finance Bill 2026, passed by both houses (30 Nov and 22 Dec 2026), not yet gazetted. */
const SCALE_2026 = [[5000, 0], [20000, 1], [35000, 3], [50000, 6], [70000, 11], [100000, 19], [400000, 25], [600000, 26], [2000000, 28], [Infinity, 30]];
const SCALE_2027 = [[5000, 0], [20000, 1], [35000, 3], [50000, 6], [70000, 11], [100000, 18], [150000, 24], [400000, 25], [600000, 26], [1000000, 28], [Infinity, 30]];

/* Reliefs: [code, BM, EN, limit TT 2026, limit TT 2027, fixed?]. A fixed one is given in full to whoever qualifies; the others are
   what was really spent, up to the limit. `auto` is everyone's. */
const R = (code, bm, en, y2026, y2027 = y2026, extra = {}) => ({ code, bm, en, limit: { 2026: y2026, 2027: y2027 }, ...extra });
export const RELIEFS = [
  R("self", "Individu dan saudara tanggungan", "Individual and dependent relatives", 9000, 12000, { auto: true }),
  R("spouse", "Pasangan tiada pendapatan", "Spouse with no income", 4000, 4000, { fixed: true }),
  R("children", "Anak (RM2,000 setiap anak bawah 18; RM8,000 di IPT)", "Children (RM2,000 each under 18; RM8,000 in higher education)", null),
  R("epf", "KWSP", "EPF", 4000),
  R("life", "Insurans nyawa / takaful keluarga", "Life insurance / family takaful", 3000),
  R("med_ins", "Insurans pendidikan dan perubatan", "Education and medical insurance", 4000),
  R("socso", "PERKESO dan SIP", "SOCSO and EIS", 350, 350),
  R("prs", "Skim Persaraan Swasta (PRS)", "Private Retirement Scheme (PRS)", 3000),
  R("medical", "Perubatan diri, pasangan, anak", "Medical: self, spouse, child", 10000),
  R("parents", "Perubatan dan jagaan ibu bapa, datuk nenek", "Medical and care: parents, grandparents", 8000),
  R("education", "Yuran pendidikan sendiri", "Own education fees", 7000),
  R("lifestyle", "Gaya hidup (buku, komputer, telefon, internet)", "Lifestyle (books, computer, phone, internet)", 2500),
  R("sports", "Sukan (peralatan, gim, yuran)", "Sports (equipment, gym, fees)", 1000),
  R("tourism", "Tiket masuk tempat pelancongan dalam negara", "Entry tickets to local attractions", 1000),
  R("childcare", "Taska / tadika / pusat jagaan berdaftar", "Registered childcare / kindergarten", 3000),
  R("sspn", "Simpanan bersih SSPN", "SSPN net savings", 8000),
  R("ev", "Pengecas EV, CCTV, mesin kompos", "EV charger, CCTV, compost machine", 2500),
  R("housing", "Faedah pinjaman rumah pertama (SPA 2025 hingga 2027)", "First home loan interest (SPA 2025 to 2027)", 7000),
];
export const reliefWord = (code, lang = "bm") => (code === "business" ? (lang === "en" ? "Business expense" : "Belanja perniagaan") : RELIEFS.find((r) => r.code === code)?.[lang === "en" ? "en" : "bm"] || "");

export const rulesFor = (year) => (year >= 2027
  ? { scale: SCALE_2027, basis: "reported", rebate: 400, rebateUpTo: 35000 }
  : { scale: SCALE_2026, basis: "official", rebate: 400, rebateUpTo: 35000 });

/** Tax on a chargeable income by the resident scale of that year of assessment. */
export function taxOn(chargeable, year) {
  let left = num(chargeable), from = 0, tax = 0;
  for (const [top, rate] of rulesFor(year).scale) {
    const slice = Math.min(left, top - from);
    if (slice <= 0) break;
    tax += (slice * rate) / 100;
    left -= slice; from = top;
  }
  return r2(tax);
}

/** What may be claimed: the amounts typed (or found in the transactions), each held to its limit; everyone's own relief is added. */
export function reliefLines(year, typed = {}, found = {}) {
  return RELIEFS.map((r) => {
    const limit = r.limit[year >= 2027 ? 2027 : 2026];
    const own = typed[r.code];
    const has = own !== undefined && own !== null && own !== "";
    const asked = r.auto ? limit : num(has ? own : found[r.code]);
    return { ...r, cap: limit, asked: r2(asked), found: r2(found[r.code] || 0), typed: has, claim: r2(limit == null ? asked : Math.min(asked, limit)), over: limit != null && asked > limit };
  });
}

/** The estimate for one year. `business` = profit of all the enterprises together (may be a loss, which is set against other
    income of the same year). PCB and CP500 are money already with LHDN; zakat is taken off the tax itself. */
export function estimateTax({ year, salary = 0, other = 0, business = 0, typed = {}, found = {}, zakat = 0, pcb = 0, cp500 = 0 }) {
  const rules = rulesFor(year);
  const reliefs = reliefLines(year, typed, found);
  const relief = r2(reliefs.reduce((s, x) => s + x.claim, 0));
  const work = (income) => {
    const chargeable = r2(Math.max(0, income - relief));
    const gross = taxOn(chargeable, year);
    const rebate = Math.min(gross, chargeable > 0 && chargeable <= rules.rebateUpTo ? rules.rebate : 0);
    const afterZakat = r2(Math.max(0, gross - rebate - num(zakat)));
    return { chargeable, gross, rebate, tax: afterZakat };
  };
  const income = r2(Math.max(0, num(salary) + num(other) + (Number(business) || 0)));
  const all = work(income);
  const without = work(num(salary) + num(other));
  const paid = r2(num(pcb) + num(cp500));
  return { income, relief, reliefs, ...all, paid, balance: r2(all.tax - paid), fromBusiness: r2(all.tax - without.tax), basis: rules.basis };
}

/** The dates for a year of assessment. Every 2027 date is EXPECTED: LHDN published the 2026 programme on 30 Dec 2025, so the
    2027 one should appear about the end of December 2026. */
export function deadlines(ya) {
  const y = ya + 1;
  const d = (date, bm, en, status, source, who = "both") => ({ date, bm, en, status, source, who });
  return [
    d(`${ya}-12-31`, `Hari akhir belanja yang boleh dituntut untuk TT ${ya}`, `Last day to spend on what can be claimed for YA ${ya}`, "official", "navigasi"),
    d(`${y}-03-01`, "e-Filing dibuka di MyTax", "e-Filing opens on MyTax", "expected", "filing"),
    d(`${y}-04-30`, "Borang BE (gaji sahaja) dan bayar baki", "Form BE (salary only) and pay the balance", "expected", "filing", "individual"),
    d(`${y}-05-15`, "Borang e-BE: tempoh tambahan e-Filing", "Form e-BE: extra e-Filing time", "expected", "filing", "individual"),
    d(`${y}-06-30`, "Borang B (ada perniagaan) dan bayar baki", "Form B (with a business) and pay the balance", "expected", "filing", "enterprise"),
    d(`${y}-07-15`, "Borang e-B: tempoh tambahan e-Filing", "Form e-B: extra e-Filing time", "expected", "filing", "enterprise"),
  ];
}
/** CP500: six instalments for business income, every two months from March of the year of assessment. */
export function cp500Dates(ya) {
  return [`${ya}-03-01`, `${ya}-05-01`, `${ya}-07-01`, `${ya}-09-01`, `${ya}-11-01`, `${ya + 1}-01-01`];
}
/** The next date that has not gone by; with a business it is Form B's, never Form BE's. */
export function nextDeadline(ya, today, hasBusiness = true) {
  return deadlines(ya).find((x) => x.date >= today && (hasBusiness ? x.who !== "individual" : x.who !== "enterprise")) || null;
}

/* The two papers people call "tax clearance". They are different things and neither is applied for every year. */
export const CLEARANCE = [
  { id: "tcc", who: "enterprise", bm: "Sijil Pematuhan Cukai (TCC)", en: "Tax Compliance Certificate (TCC)", sources: ["tcc", "tccNews"],
    whatBm: "Bukti cukai enterprise bersih. Wajib untuk tender dan perolehan kerajaan.", whatEn: "Proof the enterprise's tax is in order. Required for government tenders and procurement.",
    stepsBm: ["Hantar Borang B setiap tahun dalam tempohnya", "Tiada tunggakan cukai (ansuran yang diluluskan dikira)", "Semak status di MyTax: jika Patuh, sijil boleh terus dicetak, tidak perlu mohon", "Sah hingga 31 Disember tahun semasa: cetak semula untuk 2027"],
    stepsEn: ["File Form B every year on time", "No tax arrears (an approved instalment plan counts)", "Check the status on MyTax: if Patuh, print it at once, no application", "Valid to 31 December of the current year: print it again for 2027"] },
  { id: "spc", who: "individual", bm: "Surat Penyelesaian Cukai (SPC)", en: "Tax clearance letter (SPC)", sources: ["spc"],
    whatBm: "Hanya bila berhenti kerja, bersara, meninggal dunia atau keluar Malaysia lebih 3 bulan. Majikan yang mohon, bukan pekerja.", whatEn: "Only when leaving a job, retiring, on death, or leaving Malaysia for more than 3 months. The employer applies, not the employee.",
    stepsBm: ["Majikan swasta: CP22A · kerajaan: CP22B · keluar Malaysia: CP21", "Dihantar melalui e-SPC di MyTax, sekurang-kurangnya 30 hari sebelum berhenti atau berlepas", "CP22A tidak perlu jika gaji sudah kena PCB, atau berhenti tetapi terus bekerja di Malaysia; CP21 tetap perlu", "Majikan tahan bayaran akhir sehingga SPC keluar atau 90 hari"],
    stepsEn: ["Private employer: CP22A · government: CP22B · leaving Malaysia: CP21", "Sent through e-SPC on MyTax, at least 30 days before leaving the job or the country", "CP22A is not needed when PCB is already deducted, or the person moves to another job in Malaysia; CP21 still is", "The employer holds the final pay until the SPC is out, or 90 days"] },
];

/* What has to be on hand before filing. `who` says for whose side. */
export const PAPERS = [
  { id: "ea", who: "individual", bm: "Borang EA daripada majikan", en: "Form EA from the employer" },
  { id: "tin", who: "both", bm: "Log masuk MyTax dan nombor TIN", en: "MyTax login and TIN" },
  { id: "bank", who: "both", bm: "Penyata bank 12 bulan (perniagaan dan peribadi)", en: "12 months of bank statements (business and personal)" },
  { id: "pnl", who: "enterprise", bm: "Akaun untung rugi dan kunci kira-kira setiap enterprise", en: "Profit and loss, and balance sheet, for each enterprise" },
  { id: "invoices", who: "enterprise", bm: "Semua invois yang dikeluarkan", en: "Every invoice issued" },
  { id: "expenses", who: "enterprise", bm: "Resit belanja perniagaan", en: "Business expense receipts" },
  { id: "platform", who: "enterprise", bm: "Penyata settlement TikTok Shop / Shopee (jualan kasar dan fi)", en: "TikTok Shop / Shopee settlement reports (gross sales and fees)" },
  { id: "assets", who: "enterprise", bm: "Senarai aset untuk elaun modal", en: "Asset list for capital allowance" },
  { id: "relief", who: "individual", bm: "Resit pelepasan (insurans, perubatan, gaya hidup, SSPN)", en: "Relief receipts (insurance, medical, lifestyle, SSPN)" },
  { id: "zakat", who: "both", bm: "Resit zakat", en: "Zakat receipts" },
  { id: "cp500", who: "enterprise", bm: "Notis CP500 dan resit bayaran", en: "CP500 notice and payment receipts" },
];
