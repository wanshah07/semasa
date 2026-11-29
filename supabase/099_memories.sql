-- Shared AI memory backend (knowledge-hub v1)
-- A cross-AI long-term memory store, SEPARATE from semasa's own brain (070_ai_memory,
-- 078_brain_ask). Keyword/full-text recall — matches semasa's proven keyword approach,
-- no embeddings (semantic/pgvector is a later v2).
--
-- Access: PRIVATE. The edge functions (remember/recall) run with the service_role key
-- (bypasses RLS) and gate every call behind a MEMORY_API_KEY bearer token. No anon access.

create extension if not exists pg_trgm;

create table if not exists public.memories (
  id          uuid        primary key default gen_random_uuid(),
  content     text        not null check (length(trim(content)) > 0),
  topic       text,
  source      text,
  tags        text[]      not null default '{}',
  confidence  text        not null default 'unverified'
              check (confidence in ('confirmed', 'unverified')),
  metadata    jsonb       not null default '{}'::jsonb,
  created_at  timestamptz not null default now(),
  updated_at  timestamptz not null default now()
);

create index if not exists memories_content_trgm_idx on public.memories using gin (content gin_trgm_ops);
create index if not exists memories_topic_trgm_idx  on public.memories using gin (coalesce(topic,'') gin_trgm_ops);
create index if not exists memories_topic_idx       on public.memories (topic);
create index if not exists memories_created_idx     on public.memories (created_at desc);

alter table public.memories enable row level security;

create or replace function public.recall_memories(q text, lim int default 5)
returns table (
  id uuid, content text, topic text, source text, tags text[],
  confidence text, metadata jsonb, updated_at timestamptz
)
language sql
stable
as $$
  select m.id, m.content, m.topic, m.source, m.tags, m.confidence, m.metadata, m.updated_at
  from public.memories m
  where to_tsvector('simple', m.content || ' ' || coalesce(m.topic,'') || ' ' || coalesce(m.source,''))
          @@ plainto_tsquery('simple', q)
     or m.content ilike '%' || q || '%'
     or coalesce(m.topic,'') ilike '%' || q || '%'
  order by m.updated_at desc
  limit lim;
$$;
