/* Pembaharuan (Wan, 26 Dec 2026: the renewals tracker; supabase/116): what runs out, and when. Pure but for renewTied, which writes.
   The date after a renewal is worked out the same way in backend/semasa/renewals.py next_expiry: change both. */
import { addMonths, daysBetween } from "../../../supabase/functions/semasa-calendar/planner.js";

export const RENEWAL_KINDS = {
  vehicle: ["Kenderaan", "Vehicle"], insurance: ["Insurans / takaful", "Insurance / takaful"], licence: ["Keahlian / lesen", "Membership / licence"], business: ["Perniagaan (SSM)", "Business (SSM)"],
  domain: ["Domain / hosting", "Domain / hosting"], certificate: ["Sijil / notifikasi", "Certificate / notification"], document: ["Dokumen diri", "Personal document"], other: ["Lain", "Other"],
};
export const CYCLES_M = { 12: ["Setiap tahun", "Every year"], 24: ["Setiap 2 tahun", "Every 2 years"], 36: ["Setiap 3 tahun", "Every 3 years"], 60: ["Setiap 5 tahun", "Every 5 years"], 6: ["Setiap 6 bulan", "Every 6 months"], 0: ["Tidak diperbaharui", "Not renewed"] };
export const blankRenewal = () => ({ title: "", kind: "other", expires_on: "", cycle_months: 12, remind: "60, 30, 7", cost: "", business_id: null, client_id: "", subscription_id: "", needs_check: false, reference: "", url: "", notes: "", status: "active" });
export const daysTo = (r, today) => daysBetween(today, String(r.expires_on).slice(0, 10));
/** "60, 30,7" → [60, 30, 7]; nothing usable = the usual three. */
export function remindDays(text) {
  const n = [...new Set(String(text ?? "").split(/[^\d]+/).filter(Boolean).map(Number).filter((x) => x > 0 && x <= 400))].sort((a, b) => b - a).slice(0, 6);
  return n.length ? n : [60, 30, 7];
}
export function validateRenewal(f, t = (bm) => bm) {
  const bad = [];
  if (!String(f.title || "").trim()) bad.push(t("nama", "a name"));
  if (!/^\d{4}-\d{2}-\d{2}$/.test(f.expires_on || "")) bad.push(t("tarikh tamat", "the expiry date"));
  if (f.url && !/^https?:\/\//i.test(f.url)) bad.push(t("pautan bermula https://", "a link starting with https://"));
  return bad;
}
/** The row as the database takes it. A changed date starts its reminders again. */
export const renewalRow = (f, was = null) => ({
  title: String(f.title).trim().slice(0, 200), kind: f.kind in RENEWAL_KINDS ? f.kind : "other", expires_on: f.expires_on, cycle_months: Number(f.cycle_months) || 0, remind_days: remindDays(f.remind),
  cost: f.cost === "" || f.cost == null ? null : Math.max(0, Number(f.cost) || 0), business_id: f.business_id || null, client_id: f.client_id || null, subscription_id: f.subscription_id || null,
  needs_check: Boolean(f.needs_check), reference: String(f.reference || "").trim(), url: String(f.url || "").trim(), notes: String(f.notes || "").trim(), status: f.status === "ended" ? "ended" : "active",
  ...(was && String(was.expires_on).slice(0, 10) === f.expires_on ? {} : { told: [] }),
});
/** The date after this one is renewed, counted from the date on the paper; null when it only ends. */
export function nextExpiry(r, today) {
  const step = Number(r.cycle_months) || 0, was = String(r.expires_on).slice(0, 10);
  if (step <= 0) return null;
  for (let n = 1; n < 400; n++) { const d = addMonths(was, step * n); if (d > today) return d; }
  return null;
}
export function renewedPatch(r, today) {
  const to = nextExpiry(r, today);
  return { ...(to ? { expires_on: to } : { status: "ended" }), told: [], history: [...(r.history || []), { on: today, from: String(r.expires_on).slice(0, 10), to }].slice(-30) };
}
/** The list in the order it needs doing: [{ key, rows }] with empty groups left out. */
export function renewalGroups(rows, today) {
  const g = { late: [], d30: [], d60: [], later: [] };
  for (const r of [...(rows || [])].filter((x) => x.status !== "ended").sort((a, b) => String(a.expires_on).localeCompare(String(b.expires_on)))) {
    const n = daysTo(r, today);
    g[n < 0 ? "late" : n <= 30 ? "d30" : n <= 60 ? "d60" : "later"].push(r);
  }
  return Object.entries(g).filter(([, v]) => v.length).map(([key, list]) => ({ key, rows: list }));
}
/** A bill ticked as paid on the Subscriptions page renews what is tied to it (telegram and the nightly reader do the same). */
export async function renewTied(db, table, subId, today) {
  const { data, error } = await db.from(table).select("*").eq("subscription_id", subId).eq("status", "active");
  if (error) throw error;
  for (const r of data || []) if (daysTo(r, today) <= 120) { const { error: e } = await db.from(table).update(renewedPatch(r, today)).eq("id", r.id); if (e) throw e; }
}
