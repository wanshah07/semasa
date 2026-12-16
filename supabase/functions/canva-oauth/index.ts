// canva-oauth: connects Wan's Canva to Semasa ONCE, so the worker can fill his Brand Templates and export the pages
// (backend/semasa/canva_render.py; Wan, 16 Dec 2026: "Canva renders it").
//
//   GET ?key=<k>        starts the Canva sign-in (PKCE): a fresh verifier is kept in semasa_canva_oauth under a random state and
//                       the browser is sent to Canva. <k> is a ONE-TIME start key: its SHA-256 sits in semasa_canva_start
//                       (supabase/105), it is deleted the moment it is used and it is dead after 30 minutes. A session mints it
//                       with SQL and hands Wan the link in a private chat.
//   GET ?code=&state=   Canva's redirect back (state may be missing; see below): the code is exchanged for tokens and the refresh token is stored in
//                       semasa_canva_auth (supabase/104_canva_render.sql). Nothing is ever shown or logged of a token.
//
// Why not a key derived from the client secret, as the first version had: this repo is PUBLIC, so a GitHub Actions run summary is
// public too, and a key that never changes, printed there once, lets anyone connect THEIR Canva in place of Wan's for ever (and
// GitHub masked SUPABASE_URL in that summary, so the link was not even clickable). A one-time key never goes near a public page.
//
// Deployed --no-verify-jwt (Wan opens it in a browser with no Supabase login; the one-time key and the one-time state are the gate).
// Secrets: CANVA_CLIENT_ID and CANVA_CLIENT_SECRET (functions.yml sets them from the GitHub secrets of the same names).
// The redirect URL to register in Canva's developer portal is this function's own address:
//   https://<project>.supabase.co/functions/v1/canva-oauth
import { createClient } from "npm:@supabase/supabase-js@2";

const SCOPES = "design:content:read design:content:write design:meta:read asset:read asset:write brandtemplate:meta:read brandtemplate:content:read";
const STATE_MS = 15 * 60 * 1000;
const START_MS = 30 * 60 * 1000;

const hex = (buf: ArrayBuffer) => [...new Uint8Array(buf)].map((b) => b.toString(16).padStart(2, "0")).join("");
const b64url = (buf: ArrayBuffer | Uint8Array) =>
  btoa(String.fromCharCode(...new Uint8Array(buf instanceof Uint8Array ? buf : new Uint8Array(buf))))
    .replace(/\+/g, "-").replace(/\//g, "_").replace(/=+$/, "");

const sha256 = async (text: string) => hex(await crypto.subtle.digest("SHA-256", new TextEncoder().encode(text)));

// Supabase serves an edge function's HTML as text/plain on *.supabase.co (Wan saw the raw tags on 16 Dec 2026), so the page is
// plain text: one line in BM, one in English.
function page(text: string, status = 200): Response {
  return new Response(`Semasa · Canva\n\n${text.replace(" / ", "\n")}\n`, {
    status, headers: { "content-type": "text/plain; charset=utf-8" } });
}

Deno.serve(async (req) => {
  const id = Deno.env.get("CANVA_CLIENT_ID") ?? "", secret = Deno.env.get("CANVA_CLIENT_SECRET") ?? "";
  const base = Deno.env.get("SUPABASE_URL") ?? "";
  if (!id || !secret || !base) return page("CANVA_CLIENT_ID dan CANVA_CLIENT_SECRET belum ditetapkan. / Not set yet.", 500);
  const self = `${base}/functions/v1/canva-oauth`;
  const db = createClient(base, Deno.env.get("SUPABASE_SERVICE_ROLE_KEY") ?? "", { auth: { persistSession: false } });
  const url = new URL(req.url);
  const code = url.searchParams.get("code"), state = url.searchParams.get("state") ?? "";

  if (!code) {
    if (url.searchParams.get("error")) return page(`Canva: ${url.searchParams.get("error")}`, 400);
    const key = url.searchParams.get("key") ?? "";
    // one use only: the row is deleted by the same statement that finds it, so two clicks cannot both start a sign-in
    const { data: start } = key.length >= 32
      ? await db.from("semasa_canva_start").delete().eq("key_hash", await sha256(key)).select("created_at").maybeSingle()
      : { data: null };
    await db.from("semasa_canva_start").delete().lt("created_at", new Date(Date.now() - START_MS).toISOString());
    if (!start || Date.now() - Date.parse(start.created_at) > START_MS) {
      return page("Pautan tidak sah, sudah digunakan atau tamat tempoh. Minta pautan baharu. / Invalid, used or expired link: ask for a new one.", 403);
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

  // Canva came back with the code and NO state on 16 Dec 2026 (logged: "?code=..." alone), so a missing state falls back to the
  // newest sign-in still under way. That is safe because of PKCE: a code from anyone else's sign-in was made against THEIR
  // challenge, so our verifier cannot redeem it and Canva refuses the exchange. A sign-in only starts from a one-time key.
  const since = new Date(Date.now() - STATE_MS).toISOString();
  const { data } = state
    ? await db.from("semasa_canva_oauth").select("state,verifier,created_at").eq("state", state).maybeSingle()
    : await db.from("semasa_canva_oauth").select("state,verifier,created_at").gte("created_at", since)
        .order("created_at", { ascending: false }).limit(1).maybeSingle();
  if (data) await db.from("semasa_canva_oauth").delete().eq("state", data.state);
  if (!data || Date.now() - Date.parse(data.created_at) > STATE_MS) return page("Pautan sudah tamat. Mula semula. / Expired, start again.", 400);
  const r = await fetch("https://api.canva.com/rest/v1/oauth/token", {
    method: "POST",
    headers: { Authorization: `Basic ${btoa(`${id}:${secret}`)}`, "Content-Type": "application/x-www-form-urlencoded" },
    body: new URLSearchParams({ grant_type: "authorization_code", code, code_verifier: data.verifier, redirect_uri: self }),
  });
  // Canva's error body names the fault (invalid_grant, invalid_client …) and carries no token: show it, cut short
  if (!r.ok) return page(`Canva menolak (${r.status}): ${(await r.text()).slice(0, 200)} / Canva refused, start again.`, 502);
  const tok = await r.json();
  const now = new Date().toISOString();
  const { error } = await db.from("semasa_canva_auth").upsert({
    id: 1, refresh_token: tok.refresh_token, access_token: null, scope: tok.scope ?? null, connected_at: now, updated_at: now });
  if (error) return page(`Tidak dapat disimpan (${error.message}).`, 500);
  return page("Canva sudah disambungkan ke Semasa. Anda boleh tutup halaman ini. / Canva is connected to Semasa. You can close this page.");
});
