/* LHDN's dates, once: the tax page (web/src/lib/tax.js), the planner and the phone calendar (./planner.js) all read these. Plain
   functions, no imports. The sources of each date are in web/src/lib/tax.js SOURCES. */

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
