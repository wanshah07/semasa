// semasa-import-post: the way an outside agent (Nous Hermes) gives Semasa a story to post (Wan, 22 Dec 2026: "can you make hermes
// post same like semasa?"). It writes ONE semasa_ideas row, `new`, and stops. The idea worker then writes it, Canva draws it in the
// house format, the compliance check runs and the draft goes to Telegram, exactly as for Semasa's own ideas. Nothing here writes a
// post, approves, schedules or sends (docs/POST-IMPORT.md).
//
// Who may call it: deployed --no-verify-jwt, like semasa-import-video, and with the SAME keys: a bearer token Wan made on the page
// (supabase/087_video_import.sql), of which only the sha256 is kept. The token is never logged, stored or echoed.
//
//   POST  JSON {title, issuer, facts, source_url, domain, idempotency_key, ...}  -> 202 {ok, id, state:"writing"}
//         the same idempotency_key again -> 200 with the first one ({duplicate:true}); with a different story -> 409
//   GET   ?id=<id>  -> what became of a story this key sent
import { createClient } from "npm:@supabase/supabase-js@2";
import { cors, fail, looksLikeToken, sha256Hex, tokenDecision, tokenFrom, tooBigByHeader } from "../semasa-import-video/logic.js";
import { MAX_BODY, fingerprintOf, idFrom, ideaRow, limits, parsePost, rateOf, stateOf } from "./logic.js";

const headers = { ...cors, "access-control-allow-methods": "POST, GET, OPTIONS", "content-type": "application/json" };
const send = (body: unknown, status = 200) => new Response(JSON.stringify(body), { status, headers });
const refuse = (f: { status: number; code: string; message: string }) => send({ ok: false, error: f.code, message: f.message }, f.status);

Deno.serve(async (req) => {
  if (req.method === "OPTIONS") return new Response("ok", { headers });
  if (req.method !== "POST" && req.method !== "GET") return refuse(fail(405, "method", "POST a story, or GET ?id= to ask about one."));
  const url = Deno.env.get("SUPABASE_URL") || "", service = Deno.env.get("SUPABASE_SERVICE_ROLE_KEY") || "";
  if (!url || !service) return refuse(fail(500, "not_configured", "The function is missing SUPABASE_URL / SUPABASE_SERVICE_ROLE_KEY."));
  const admin = createClient(url, service, { auth: { persistSession: false, autoRefreshToken: false } });

  const token = tokenFrom(req.headers);
  if (!looksLikeToken(token)) return refuse(fail(401, "bad_token", "The token is missing, wrong or revoked."));
  const hash = await sha256Hex(token);
  const found = await admin.from("semasa_import_tokens").select("id,label,token_hash,revoked_at").eq("token_hash", hash).limit(2);
  if (found.error) return refuse(fail(500, "token_table", "The keys could not be read. Try again."));
  const who = tokenDecision(hash, found.data);
  if (!who.ok) return refuse(who);
  const tok = who.row;

  // an idea this key sent, or null: another key's story (or Wan's own idea) is never described to it
  const mine = async (id: string) => {
    const r = await admin.from("semasa_ideas").select("id,status,error,brief").eq("id", id).maybeSingle();
    return r.data && r.data.brief?.import?.token_id === tok.id ? r.data : null;
  };
  // deno-lint-ignore no-explicit-any
  const describe = async (idea: any) => {
    const post = idea.brief?.post_id ? (await admin.from("semasa_posts").select("id,status,date,slot").eq("id", idea.brief.post_id).maybeSingle()).data : null;
    return { ok: true, id: idea.id, ...stateOf(idea, post) };
  };

  if (req.method === "GET") {
    const id = new URL(req.url).searchParams.get("id") || "";
    const idea = /^[0-9a-f-]{36}$/.test(id) ? await mine(id) : null;
    return idea ? send(await describe(idea)) : refuse(fail(404, "not_found", "No story of yours has this id. Semasa drops a story that repeats one it already has, or does not fit."));
  }

  if (tooBigByHeader(req.headers.get("content-length"), MAX_BODY)) return refuse(fail(413, "too_big", "The request is too large. Send facts, not files."));
  let body: unknown = null;
  try {
    const text = await req.text();
    if (text.length > MAX_BODY) return refuse(fail(413, "too_big", "The request is too large. Send facts, not files."));
    body = JSON.parse(text);
  } catch { return refuse(fail(400, "bad_json", "Send JSON.")); }
  const parsed = parsePost(body);
  if (!parsed.ok) return refuse(parsed);
  const post = parsed.post;
  const id = idFrom(await sha256Hex(`${tok.id}|${post.key}`));
  const fingerprint = await sha256Hex(fingerprintOf(post));

  // deno-lint-ignore no-explicit-any
  const again = async (first: any) => first.brief.import.fingerprint === fingerprint
    ? send({ ...(await describe(first)), duplicate: true })
    : refuse(fail(409, "idempotency_conflict", "This idempotency_key was already used for a different story. Use a new key."));
  const first = await mine(id);
  if (first) return await again(first);

  const lim = limits((await admin.from("semasa_settings").select("value").eq("key", "post_import").maybeSingle()).data?.value);
  if (!lim.on) return refuse(fail(403, "switched_off", "Wan has switched post imports off."));
  const recent = await admin.from("semasa_ideas").select("created_at").eq("brief->import->>token_id", tok.id)
    .gte("created_at", new Date(Date.now() - 86_400_000).toISOString()).limit(lim.day + 1);
  if (recent.error) return refuse(fail(500, "read", "The stories sent today could not be counted. Try again."));
  const rate = rateOf(recent.data, lim);
  if (!rate.ok) return refuse(rate);

  const made = await admin.from("semasa_ideas").insert(ideaRow(id, post, tok, fingerprint));
  if (made.error) {
    const raced = String(made.error.code) === "23505" ? await mine(id) : null;       // the same story landed a moment earlier
    return raced ? await again(raced) : refuse(fail(500, "write", "The story could not be recorded. Try again with the same idempotency_key."));
  }
  await admin.from("semasa_import_tokens").update({ last_used_at: new Date().toISOString() }).eq("id", tok.id).then(() => {}, () => {});
  return send({ ok: true, id, state: "writing" }, 202);
});
