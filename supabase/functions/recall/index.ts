// POST /recall — return the top-k most relevant memories for a query.
// Body: { query: string, limit?: number }. Auth: Authorization: Bearer <MEMORY_API_KEY>.
import { createClient } from "npm:@supabase/supabase-js@2";

const KEY = Deno.env.get("MEMORY_API_KEY") ?? "";

Deno.serve(async (req) => {
  const auth = req.headers.get("authorization") ?? "";
  if (!KEY || auth !== `Bearer ${KEY}`) {
    return json({ ok: false, error: "unauthorized" }, 401);
  }
  if (req.method !== "POST") {
    return json({ ok: false, error: "method_not_allowed" }, 405);
  }
  const body = await req.json().catch(() => null);
  const q = typeof body?.query === "string" ? body.query.trim() : "";
  if (!q) return json({ ok: false, error: "query required" }, 400);
  if (q.length > 500) return json({ ok: false, error: "query too long (max 500 chars)" }, 400);
  const lim = Number.isInteger(body.limit) && body.limit > 0 ? Math.min(body.limit, 20) : 5;

  const supabase = createClient(
    Deno.env.get("SUPABASE_URL")!,
    Deno.env.get("SUPABASE_SERVICE_ROLE_KEY")!,
  );

  const { data, error } = await supabase.rpc("recall_memories", { q, lim });

  if (error) return json({ ok: false, error: error.message }, 500);
  return json({ ok: true, count: (data ?? []).length, memories: data ?? [] });
});

function json(obj: unknown, status = 200) {
  return new Response(JSON.stringify(obj), {
    status,
    headers: { "content-type": "application/json" },
  });
}
