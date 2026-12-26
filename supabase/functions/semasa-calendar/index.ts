// semasa-calendar: the planner for a phone calendar and for the Telegram morning report (Wan, 26 Dec 2026).
//
//   GET  /semasa-calendar/<token>.ics   the private calendar link (iPhone, Google Calendar, Outlook). The token is made on the Perancang
//                                       page and kept in semasa_planner `feed`; turning the link off there deletes it. What the phone
//                                       sees has no amount, no client and no project name (./planner.js feedTitle), because whoever
//                                       holds the link can read it.
//   POST /semasa-calendar               the morning report's lines, for backend/semasa/telegram_talk.py. Its key is semasa_planner
//                                       `digest`, made by the database (supabase/114_planner.sql), sent in x-semasa-planner.
//
// Deployed --no-verify-jwt: neither caller has a Supabase login, and each has its own key. It only reads.
import { createClient } from "npm:@supabase/supabase-js@2";
import { DEFAULT_FEED, KINDS, addDays, collect, digestLines, toIcs, undated } from "./planner.js";
import { cashLine } from "./cashflow.js";

const headers = { "cache-control": "private, max-age=900", "x-robots-tag": "noindex" };
const no = (status = 404) => new Response("not found", { status, headers: { "content-type": "text/plain" } });
/** Equal in the same time whatever differs. */
function same(a: string, b: string) {
  if (!a || !b || a.length !== b.length) return false;
  let d = 0;
  for (let i = 0; i < a.length; i++) d |= a.charCodeAt(i) ^ b.charCodeAt(i);
  return d === 0;
}

async function events(db: any, today: string, from: string, to: string, withPosts: boolean) {
  const all = await Promise.all([
    db.from("semasa_plans").select("*").limit(2000),
    withPosts ? db.from("semasa_posts").select("id,stream,status,date,slot,hook").gte("date", from).lte("date", to).in("status", ["approved", "scheduled", "posted"]).limit(1000) : { data: [] },
    db.from("semasa_subscriptions").select("*").eq("status", "active").limit(500),
    db.from("semasa_billing_docs").select("id,kind,status,number,due_date,total,currency,client,payment,business_id").in("status", ["issued", "sent", "viewed"]).limit(1000),
    db.from("semasa_projects").select("id,name,status,end_date").not("end_date", "is", null).limit(500),
    db.from("semasa_crm_contacts").select("id,name,company,next_action,next_action_at").not("next_action_at", "is", null).limit(1000),
    db.from("semasa_tax_years").select("year,data"),
    db.from("semasa_renewals").select("id,title,kind,expires_on,cost,business_id,client_id,subscription_id,needs_check,status").eq("status", "active").limit(1000),
  ]);
  const bad = all.find((r: any) => r.error);
  if (bad) throw new Error(String((bad as any).error.message).slice(0, 160));
  const [plans, posts, subs, docs, projects, contacts, taxYears, renewals] = all.map((r: any) => r.data || []);
  return { plans, subs, docs, renewals, list: collect({ from, to, today, plans, posts, subs, docs, projects, contacts, taxYears, renewals }) };
}

Deno.serve(async (req) => {
  const url = Deno.env.get("SUPABASE_URL") || "", key = Deno.env.get("SUPABASE_SERVICE_ROLE_KEY") || "";
  if (!url || !key) return no(500);
  const db = createClient(url, key, { auth: { persistSession: false } });
  const today = new Date(Date.now() + 8 * 3600_000).toISOString().slice(0, 10);
  const row = async (k: string) => (await db.from("semasa_planner").select("value").eq("key", k).maybeSingle()).data?.value || {};
  try {
    if (req.method === "POST") {
      if (!same(req.headers.get("x-semasa-planner") || "", String((await row("digest")).key || ""))) return no(401);
      const body = await req.json().catch(() => ({}));
      const { plans, list, subs, docs, renewals } = await events(db, today, addDays(today, -90), addDays(today, 7), false);
      const lang = body?.lang === "en" ? "en" : "bm";
      const lines = digestLines({ events: list, tasks: undated(plans), today, lang });
      const cash = await row("cash");
      if (cash.balance != null && cash.balance !== "") {
        const { data: txs, error } = await db.from("semasa_transactions").select("tx_date,direction,amount,amount_myr,currency,category,needs_check,subscription_id").gte("tx_date", addDays(today, -130)).limit(5000);
        const line = error ? "" : cashLine({ today, cash, subs, docs, renewals, txs: txs || [], lang });
        if (line) lines.push(...(lines.length ? [""] : []), line);
      }
      return new Response(JSON.stringify({ lines }), { headers: { "content-type": "application/json" } });
    }
    if (req.method !== "GET" && req.method !== "HEAD") return no(405);
    const token = (/\/([a-f0-9]{48})(?:\.ics)?$/.exec(new URL(req.url).pathname) || [])[1] || "";
    if (!token) return no();
    const feed = await row("feed");
    if (!same(token, String(feed.token || ""))) return no();
    const kinds = (Array.isArray(feed.kinds) ? feed.kinds : DEFAULT_FEED).filter((k: string) => k in KINDS);
    const { list } = await events(db, today, addDays(today, -31), addDays(today, 400), kinds.includes("post"));
    return new Response(toIcs(list, { kinds, lang: feed.lang === "en" ? "en" : "bm", site: String(feed.site || "") }), {
      headers: { ...headers, "content-type": "text/calendar; charset=utf-8", "content-disposition": 'inline; filename="semasa.ics"' },
    });
  } catch (e) {
    console.error("semasa-calendar", String((e as Error)?.message || e).slice(0, 200));     // never the token, never a row
    return no(500);
  }
});
