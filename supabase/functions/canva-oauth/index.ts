// canva-oauth: connects Wan's Canva to Semasa ONCE, so the worker can fill his Brand Templates and export the pages
// (backend/semasa/canva_render.py; Wan, 16 Dec 2026: "Canva renders it").
//
//   GET ?key=<k>        starts the Canva sign-in (PKCE): a fresh verifier is kept in semasa_canva_oauth under a random state and
//                       the browser is sent to Canva. <k> is HMAC-SHA256(CANVA_CLIENT_SECRET, "semasa-canva-connect") in hex, so
//                       only someone who holds the client secret can start it; the "Canva connect" workflow prints the link.
//   GET ?code=&state=   Canva's redirect back: the code is exchanged for tokens and the refresh token is stored in
//                       semasa_canva_auth (supabase/104_canva_render.sql). Nothing is ever shown or logged of a token.
//
// Deployed --no-verify-jwt (Wan opens it in a browser with no Supabase login; the key and the one-time state are the gate).
// Secrets: CANVA_CLIENT_ID and CANVA_CLIENT_SECRET (functions.yml sets them from the GitHub secrets of the same names).
// The redirect URL to register in Canva's developer portal is this function's own address:
//   https://<project>.supabase.co/functions/v1/canva-oauth
import { createClient } from "npm:@supabase/supabase-js@2";

const SCOPES = "design:content:read design:content:write design:meta:read asset:read asset:write brandtemplate:meta:read brandtemplate:content:read";
const STATE_MS = 15 * 60 * 1000;

const hex = (buf: ArrayBuffer) => [...new Uint8Array(buf)].map((b) => b.toString(16).padStart(2, "0")).join("");
const b64url = (buf: ArrayBuffer | Uint8Array) =>
  btoa(String.fromCharCode(...new Uint8Array(buf instanceof Uint8Array ? buf : new Uint8Array(buf))))
    .replace(/\+/g, "-").replace(/\//g, "_").replace(/=+$/, "");

async function hmac(secret: string, msg: string): Promise<string> {
  const key = await crypto.subtle.importKey("raw", new TextEncoder().encode(secret), { name: "HMAC", hash: "SHA-256" }, false, ["sign"]);
  return hex(await crypto.subtle.sign("HMAC", key, new TextEncoder().encode(msg)));
}

function page(text: string, status = 200): Response {
  const html = `<!doctype html><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">` +
    `<title>Semasa · Canva</title><body style="font:18px/1.5 system-ui;margin:40px auto;max-width:560px;padding:0 16px">` +
    `<h1 style="font-size:22px">Semasa · Canva</h1><p>${text}</p></body>`;
  return new Response(html, { status, headers: { "content-type": "text/html; charset=utf-8" } });
}

Deno.serve(async (req) => {
  const id = Deno.env.get("CANVA_CLIENT_ID") ?? "", secret = Deno.env.get("CANVA_CLIENT_SECRET") ?? "";
  const base = Deno.env.get("SUPABASE_URL") ?? "";
  if (!id || !secret || !base) return page("CANVA_CLIENT_ID / CANVA_CLIENT_SECRET belum ditetapkan. / Not set yet.", 500);
  const self = `${base}/functions/v1/canva-oauth`;
  const db = createClient(base, Deno.env.get("SUPABASE_SERVICE_ROLE_KEY") ?? "", { auth: { persistSession: false } });
  const url = new URL(req.url);
  const code = url.searchParams.get("code"), state = url.searchParams.get("state") ?? "";

  if (!code) {
    if (url.searchParams.get("error")) return page(`Canva: ${url.searchParams.get("error")}`, 400);
    if ((url.searchParams.get("key") ?? "") !== await hmac(secret, "semasa-canva-connect")) {
      return page("Pautan tidak sah. Guna pautan daripada workflow “Canva connect”. / Invalid link.", 403);
    }
    const verifier = b64url(crypto.getRandomValues(new Uint8Array(64)));
    const challenge = b64url(await crypto.subtle.digest("SHA-256", new TextEncoder().encode(verifier)));
    const st = b64url(crypto.getRandomValues(new Uint8Array(24)));
    await db.from("semasa_canva_oauth").delete().lt("created_at", new Date(Date.now() - STATE_MS).toISOString());
    const { error } = await db.from("semasa_canva_oauth").insert({ state: st, verifier });
    if (error) return page(`Semasa tidak dapat bermula (${error.message}). Jalankan supabase/104_canva_render.sql dahulu.`, 500);
    const go = new URL("https://www.canva.com/api/oauth/authorize");
    for (const [k, v] of Object.entries({ code_challenge: challenge, code_challenge_method: "s256", scope: SCOPES,
      response_type: "code", client_id: id, state: st, redirect_uri: self })) go.searchParams.set(k, v);
    return Response.redirect(go.toString(), 302);
  }

  const { data } = await db.from("semasa_canva_oauth").select("verifier,created_at").eq("state", state).maybeSingle();
  await db.from("semasa_canva_oauth").delete().eq("state", state);
  if (!data || Date.now() - Date.parse(data.created_at) > STATE_MS) return page("Pautan sudah tamat. Mula semula. / Expired, start again.", 400);
  const r = await fetch("https://api.canva.com/rest/v1/oauth/token", {
    method: "POST",
    headers: { Authorization: `Basic ${btoa(`${id}:${secret}`)}`, "Content-Type": "application/x-www-form-urlencoded" },
    body: new URLSearchParams({ grant_type: "authorization_code", code, code_verifier: data.verifier, redirect_uri: self }),
  });
  if (!r.ok) return page(`Canva menolak (${r.status}). / Canva refused.`, 502);
  const tok = await r.json();
  const now = new Date().toISOString();
  const { error } = await db.from("semasa_canva_auth").upsert({
    id: 1, refresh_token: tok.refresh_token, access_token: null, scope: tok.scope ?? null, connected_at: now, updated_at: now });
  if (error) return page(`Tidak dapat disimpan (${error.message}).`, 500);
  return page("Canva sudah disambungkan ke Semasa. Anda boleh tutup halaman ini. / Canva is connected to Semasa. You can close this page.");
});
