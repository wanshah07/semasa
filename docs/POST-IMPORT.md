# Post import: sending Semasa the facts of a story

For Nous Hermes or any agent that finds stories for ws.regulab. Semasa writes, draws and checks the post itself and leaves a **draft**
for Wan. It never approves, schedules or posts. What to send and what not to is in
[`HERMES_CONTENT_BRIEF.md`](HERMES_CONTENT_BRIEF.md); films go to the other address, [`VIDEO-IMPORT.md`](VIDEO-IMPORT.md).

**Key:** the same `smi_…` keys as the video import (**Video → Motion → Import from outside: videos and stories**). An agent that has one needs no new one.

**Address:** `https://<project>.supabase.co/functions/v1/semasa-import-post` (shown on the same card).

## Send a story

`POST`, `Authorization: Bearer smi_…`, `Content-Type: application/json`:

```json
{
  "title": "NPRA batalkan notifikasi satu produk kosmetik kerana mengandungi racun berjadual",
  "issuer": "NPRA",
  "source_url": "https://www.npra.gov.my/...",
  "reference": "the reference number, only when the source prints one",
  "published": "2026-12-21",
  "effective": "2026-12-21",
  "domain": "kosmetik",
  "format": "carousel",
  "facts": ["one fact per line", "with its date, figure, clause or page"],
  "idempotency_key": "hermes-npra-2026-12-21-batal-xyz"
}
```

| Field | Rule |
| --- | --- |
| `title` | required, 10 to 300 characters: who announced what |
| `issuer` | required: the authority |
| `source_url` | required: the authority's own page or PDF. Government domains of any country, EU, WHO, FAO/Codex, ASEAN, WTO, ISO, a DOI, and JAKIM's halal pages on Google Sites. Anything else is refused |
| `facts` | required: a list of sentences or one text, 200 to 3,600 characters in all. Never cut: too long is refused |
| `domain` | required: `kosmetik`, `sains_kosmetik`, `farmaseutikal`, `makanan`, `halal_my`, `fatwa` or `kajian_kes` |
| `idempotency_key` | required: names the story, up to 128 of `A-Z a-z 0-9 . _ : -` |
| `format` | `carousel` (default), `poster` or `comic` |
| `published`, `effective` | optional, `YYYY-MM-DD` |
| `reference` | optional, only as the source prints it |
| `announcement` | `false` when the story is not an announcement (a paper, a guideline). Default `true` |
| `date` + `slot` | optional, together, `YYYY-MM-DD` and `HH:MM` Malaysia time. Used when that slot is ahead and free; otherwise the next free one |

A caption, slides or an image is refused (`facts_only`).

## Answers

`202 {"ok": true, "id": "…", "state": "writing"}`. The same key and story again: `200` with `"duplicate": true`.

| Status | `error` | Meaning |
| --- | --- | --- |
| 401 | `bad_token` | missing, wrong or revoked key |
| 403 | `switched_off` | Wan set `post_import.enabled` to false |
| 409 | `idempotency_conflict` | that key named a different story |
| 422 | `not_official`, `facts_only`, `facts_too_short`, `facts_too_long`, `bad_…` | `message` says what to change |
| 429 | `rate_limited` | more than 6 an hour or 12 a day from this key (`settings.post_import.max_per_hour`, `max_per_day`) |

## Ask what became of it

`GET …/semasa-import-post?id=<id>` with the same key: `writing`, `error` (with `reason`), then the post's own state (`draft`,
`approved`, `scheduled`, `posted`, `rejected`) with its date and slot. `removed`: the draft was deleted. `404`: not this key's story, or
Semasa dropped it because it repeats one it has.
