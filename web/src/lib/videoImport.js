/* Import video on the page (Wan, 17 Nov 2026): the endpoint an outside agent sends a finished MP4 to, the keys that agent uses, and
   the list of what came in. The Edge Function is supabase/functions/semasa-import-video, the tables and the two key functions are
   supabase/087_video_import.sql, the worker is backend/semasa/video_import.py. This file is only what the card needs to show it:
   plain functions, so videoImport.test.mjs runs them in Node. Nothing here decides anything the function or the worker does not
   check again, and nothing says an import was approved: it is a DRAFT until Wan's own Approve click. */

export const FUNCTION_NAME = "semasa-import-video";
export const POST_FUNCTION = "semasa-import-post";                  // the facts of a story, written and drawn here (docs/POST-IMPORT.md)
export const TOKEN_COLUMNS = "id,label,created_at,last_used_at,revoked_at";           // never the hash: the page cannot read it
export const IMPORT_COLUMNS = "id,status,source,token_label,error,note,post_id,created_at,updated_at";

/** The address the agent posts to, from the project's address. */
export const endpointUrl = (base) => `${String(base || "").replace(/\/+$/, "")}/functions/v1/${FUNCTION_NAME}`;

/** The address a story's facts are posted to, and the one message Wan pastes into the agent so it uses it. No key is in it. */
export const postEndpointUrl = (base) => `${String(base || "").replace(/\/+$/, "")}/functions/v1/${POST_FUNCTION}`;
const DOCS = "https://raw.githubusercontent.com/wanshah07/semasa/main/docs/";
export function agentMessage(base) {
  return [
    "New standing instruction for ws.regulab posts. It replaces the content brief you had.",
    `1. Read ${DOCS}HERMES_CONTENT_BRIEF.md and ${DOCS}POST-IMPORT.md in full and save the block in the brief as your standing instruction.`,
    "2. From now on you do not write or draw ws.regulab carousels, posters, cards or comics, and you do not post them yourself. Send the facts and the authority's own page; Semasa writes, draws and posts them after I approve.",
    `3. The address is ${postEndpointUrl(base)} with the smi_ key you already use for videos. Never print the key.`,
    "4. Find every scheduled job or skill of yours that posts ws.regulab pictures directly, list them to me, and wait for my yes before you change or stop any of them.",
    "5. Send one real story as a test and tell me its title, source_url and id.",
    "Films stay as they are.",
  ].join("\n");
}

/** A ready curl example for an MP4 on disk. With no token (it is shown once, then gone) the placeholder is <token>. */
export function curlExample(base, token) {
  return [`curl -X POST "${endpointUrl(base)}" \\`,
    `  -H "Authorization: Bearer ${token || "<token>"}" \\`,
    `  -F "file=@film.mp4;type=video/mp4" \\`,
    `  -F "title=Notifikasi kosmetik" \\`,
    `  -F "caption=Satu ayat tentang apa yang filem ini jelaskan." \\`,
    `  -F "source=hermes" \\`,
    `  -F "idempotency_key=hermes-2026-11-18-01"`].join("\n");
}

/** The keys, newest first, each marked active or revoked. */
export function tokenRows(rows) {
  return [...(rows || [])].sort((a, b) => String(b.created_at).localeCompare(String(a.created_at)))
    .map((r) => ({ ...r, active: !r.revoked_at }));
}

/** An import's state in words, BM first then English, and a tone. A finished import is a draft waiting for Wan; it is never said
    to be approved. */
export function importStatus(row) {
  const note = row?.note ? ` (${row.note})` : "";
  switch (row?.status) {
    case "done":
      return { tone: "ok", words: [`Draf post sudah dibuat, menunggu Lulus anda${note}`, `A draft post was made and waits for your Approve${note}`] };
    case "error":
      return { tone: "danger", words: [`Ditolak: ${row.error || "sebab tidak diketahui"}`, `Refused: ${row.error || "no reason given"}`] };
    case "working":
      return { tone: "muted", words: ["Sedang disemak", "Being checked"] };
    default:
      return { tone: "muted", words: ["Diterima, menunggu semakan (dalam beberapa minit)", "Received, waiting to be checked (within minutes)"] };
  }
}
