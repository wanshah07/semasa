/* One client for the whole page. The anon key is public by design; Row Level Security
   (supabase/002_rls.sql) is what protects the data, not secrecy of this key. */
import { createClient } from "@supabase/supabase-js";
import { tr } from "./i18n";
import { isOutage } from "./upstream";

const url = import.meta.env.VITE_SUPABASE_URL;
const anon = import.meta.env.VITE_SUPABASE_ANON_KEY;

export const configured = Boolean(url && anon);

export const supabase = configured
  ? createClient(url, anon, {
      auth: { persistSession: true, autoRefreshToken: true, detectSessionInUrl: true },
      realtime: { params: { eventsPerSecond: 5 } },
    })
  : null;

export const TABLES = {
  trends: "isu_semasa_trends", media: "media_generations", runs: "scrape_runs",
  ideas: "semasa_ideas", posts: "semasa_posts", prompts: "semasa_prompts",
  settings: "semasa_settings", publishLog: "semasa_publish_log", faqs: "semasa_faqs", log: "semasa_log",
  postPullbacks: "semasa_post_pullbacks", postRedraws: "semasa_post_redraws", watch: "semasa_watch", fragrances: "semasa_fragrances", valorithPosts: "semasa_valorith_posts", canvas: "semasa_canvas", aiConfig: "semasa_ai_config",
  // Bil (supabase/028_billing.sql)
  clients: "semasa_clients", projects: "semasa_projects", billingDocs: "semasa_billing_docs", billingEvents: "semasa_billing_events",
  billingOutbox: "semasa_billing_outbox", billingCounters: "semasa_billing_counters",
  subscriptions: "semasa_subscriptions",                      // Langganan (supabase/030_subscriptions.sql)
  transactions: "semasa_transactions",                        // Transaksi (supabase/113_tax_and_transactions.sql)
  taxYears: "semasa_tax_years",                               // Cukai, one row a year of assessment (113)
  renewals: "semasa_renewals",                                // Pembaharuan: road tax, licences, SSM, domains (116)
  suppliers: "semasa_suppliers", supplierDocs: "semasa_supplier_docs",   // Pembekal: who Wan buys from, their quotations and invoices (119)
  plans: "semasa_plans", planner: "semasa_planner",           // Perancang: Wan's own plans and tasks; his goals, budget and phone link (114)
  receipts: "semasa_receipts",                                // Resit (supabase/033_receipts.sql)
  businesses: "semasa_businesses",                            // Syarikat: WS REGULAB, VALORITH, … (supabase/066_businesses.sql)
  brainInbox: "semasa_brain_inbox", brainEntries: "semasa_brain_entries",   // Otak AI (supabase/036_brain.sql)
  brainDocs: "semasa_brain_docs", docTemplates: "semasa_doc_templates",                            // documents drafted from the brain and the FAQ (supabase/037_brain_docs.sql)
  brainAsks: "semasa_brain_asks",                                                               // Tanya Otak: questions answered from the brain, cited (supabase/078_brain_ask.sql)
  postMetrics: "semasa_post_metrics",                         // Prestasi (supabase/034_post_metrics.sql)
  repos: "semasa_repos", apiStatus: "semasa_api_status", apiUsage: "semasa_api_usage",   // Repo + API (supabase/035_repos_api.sql)
  aiProviders: "semasa_ai_providers",                         // extra AI providers Wan adds on the API tab (supabase/074_ai_providers.sql)
  repoLibrary: "semasa_repo_library",                         // Pustaka repo (supabase/042_repo_library.sql)
  techItems: "semasa_tech_items",                             // Senarai teknologi: tambahan Wan (supabase/068_tech_items.sql)
  motions: "semasa_motions",                                  // Motion (supabase/043_motion.sql)
  hookStyles: "semasa_hook_styles",                           // Gaya hook daripada tangkapan skrin (supabase/060_hook_styles.sql)
  writingStyles: "semasa_writing_styles",                     // Gaya penulisan daripada post viral (supabase/067_hook_bank_writing_styles.sql)
  antislopLog: "semasa_antislop_log",                         // Anti slop in levels (supabase/052_antislop_levels.sql)
  // CRM (supabase/031_crm.sql)
  crmContacts: "semasa_crm_contacts", crmCampaigns: "semasa_crm_campaigns", crmOutbox: "semasa_crm_outbox", crmActivities: "semasa_crm_activities",
};
export const TABLES_UPLOADERS = "semasa_uploaders";
// Namespaced so Semasa can share a Supabase project with another app (supabase/003_storage.sql).
export const BUCKETS = { reference: "semasa-reference", generated: "semasa-generated" };

/** Surface a PostgREST/Storage error as one readable line. */
export function errText(error) {
  if (!error) return "";
  const text = [error.message, error.details, error.hint].filter(Boolean).join(". ");
  // an upstream outage (Cloudflare/Supabase 5xx) comes back as a whole HTML error page: say it in one line, never print the page
  if (isOutage(error)) {
    return tr("Pelayan Supabase tidak menjawab seketika (ralat 5xx). Cuba lagi sebentar; fail anda tidak hilang.",
      "Supabase did not answer for a moment (a 5xx error). Try again shortly; your file is not lost.");
  }
  // the database's own refusals (supabase/017_review_fixes.sql) are written in English: say them in the page's language
  if (/belongs to an approved post/.test(text)) {
    return tr("Gambar ini milik post yang sudah diluluskan: kembalikan post itu ke draf dahulu, kemudian ubah atau padam gambar.",
      "This picture belongs to an approved post: put that post back to draft first, then change or delete the picture.");
  }
  // supabase/026: a browser write that would put two posts on one slot, or approve the same words twice
  const taken = /semasa: slot taken: (\S+) (\d\d:\d\d) is already held by "([^"]*)"/.exec(text);
  if (taken) {
    return tr(`Slot ${taken[1]} ${taken[2]} sudah dipegang oleh "${taken[3]}". Pindahkan salah satu post dahulu.`,
      `The slot ${taken[1]} ${taken[2]} is already held by "${taken[3]}". Move one of the two posts first.`);
  }
  const dup = /semasa: duplicate post: "([^"]*)" \(([^)]*)\) already carries these words/.exec(text);
  if (dup) {
    return tr(`Perkataan yang sama sudah ada pada "${dup[1]}" (${dup[2]}). Ubah ayatnya atau tolak salah satu post.`,
      `"${dup[1]}" (${dup[2]}) already carries these words. Change the wording or reject one of the two posts.`);
  }
  return text;
}
