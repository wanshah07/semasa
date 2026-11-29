// POST /remember — store one memory chunk. Auth: Authorization: Bearer <MEMORY_API_KEY>.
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
  if (!body || typeof body.content !== "string" || !body.content.trim()) {
    return json({ ok: false, error: "content required" }, 400);
  }
  if (body.content.length > 8000) {
    return json({ ok: false, error: "content too long (max 8000 chars)" }, 400);
  }

  const supabase = createClient(
    Deno.env.get("SUPABASE_URL")!,
    Deno.env.get("SUPABASE_SERVICE_ROLE_KEY")!,
  );

  const { data, error } = await supabase
    .from("memories")
    .insert({
      content: body.content.trim(),
      topic: body.topic ?? null,
      source: body.source ?? null,
      tags: Array.isArray(body.tags) ? body.tags : [],
      confidence: body.confidence === "confirmed" ? "confirmed" : "unverified",
      metadata: body.metadata ?? {},
    })
    .select("id")
    .single();

  if (error) return json({ ok: false, error: error.message }, 500);
  return json({ ok: true, id: data.id }, 201);
});

function json(obj: unknown, status = 200) {
  return new Response(JSON.stringify(obj), {
    status,
    headers: { "content-type": "application/json" },
  });
}
