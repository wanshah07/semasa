/* The search box (Wan, 24 Dec 2026: "Build the search box"): one box that finds any page, post or idea. Plain functions over the lists
   the page already holds: nothing is fetched and nothing leaves the browser (web/quickSearch.test.mjs). */
import { langOf, platformsOf, textOf } from "./compliance.js";
import { DOMAIN_WORDS } from "./domainWords.js";

/** Lower case, accents off, everything that is not a letter or a digit is a space: "Bil & Resit" and "bil resit" are one search. */
export const fold = (s) => String(s ?? "").normalize("NFD").replace(/\p{M}/gu, "").toLowerCase().replace(/[^\p{L}\p{N}]+/gu, " ").trim();

/* Words Wan may type for a page that are not in its name, in either language. A page id that is not here is found by its name alone. */
export const PAGE_WORDS = {
  papan: "home utama dashboard hari ini today", perancang: "planner kalendar calendar jadual bulan tahun tugasan task todo matlamat goal bajet budget pelepasan relief laporan report pdf excel sandaran backup pembaharuan renewal tamat tempoh ssm roadtax lesen insurans domain ramalan tunai cash forecast baki", chat: "ai claude chatgpt tanya", memori: "arahan ingatan prompt", otak: "nota pengetahuan knowledge",
  isu: "berita news regulatori npra halal reddit youtube threads facebook instagram onedrive myra penerbitan pubmed", idea: "idea ws.regulab", post: "draf draft lulus approve siaran ws.regulab",
  hooks: "cangkuk ayat pembuka", gaya: "suara voice tone", "li-idea": "linkedin", "li-post": "linkedin draf draft", "li-sumber": "linkedin website laman",
  pakar: "expert ai halal", prestasi: "analitik analytics reach insight statistik", media: "gambar picture image imej", "media-lib": "gambar picture image galeri",
  video: "film filem motion reel", "video-lib": "film filem reel", "motion-skills": "gaya filem film", design: "kad card carousel karusel komik comic reka bentuk", "design-lib": "kad card carousel karusel komik comic",
  wangian: "perfume minyak wangi valorith", "bil-valorith": "invois invoice", wang: "money untung rugi profit income", bil: "invois invoice sebut harga quotation resit receipt bayaran payment",
  pembekal: "supplier vendor makmal lab oem invois invoice sebut harga quotation hutang bayar",
  crm: "klien client pelanggan customer emel email", syarikat: "company", tech: "kesihatan health status", office: "github", repo: "github", api: "kunci key token", stack: "teknologi",
  kredit: "baki balance openai kie", resit: "receipt belanja expense beli", transaksi: "transaction duit masuk keluar bank belanja peribadi", cukai: "tax lhdn borang b be pcb cp500 pelepasan tcc spc tax clearance", langganan: "subscription bayar bulanan renewal", faq: "soalan jawapan question", log: "aktiviti activity sejarah history",
  dokumen: "panduan guide manual", tetapan: "setting slot rota jadual telegram jenama brand",
};

const POST_WORDS = { draft: "draf draft", approved: "diluluskan approved", scheduled: "dijadualkan scheduled", posted: "siar keluar posted", rejected: "ditolak rejected" };
const IDEA_WORDS = { new: "menunggu waiting", working: "ditulis writing", drafted: "draf siap drafted", error: "gagal failed", rejected: "ditolak rejected" };
const POST_ORDER = { draft: 0, approved: 1, scheduled: 1, posted: 2, rejected: 3 };
const IDEA_ORDER = { error: 0, new: 1, working: 1, drafted: 2, rejected: 3 };

const domainWords = (id) => (DOMAIN_WORDS[id] ? DOMAIN_WORDS[id].join(" ") : id || "");
const streamWords = (s) => (s === "linkedin" ? "linkedin" : "ws.regulab regulab");
/** "2026-12-27" is also found as 27/12 and 27 12 2026. */
const dateWords = (d) => (d ? `${d} ${d.slice(8)} ${d.slice(5, 7)} ${d.slice(0, 4)}` : "");

const item = (kind, id, title, words, body, order, row) => ({ kind, id, title, row, order, T: ` ${fold(title)} `, W: ` ${fold(words)} `, B: ` ${fold(body)} ` });

/* a page that answers the same words as the main one comes after it: "invois" is Bil & Resit before the Valorith copy */
const SECOND = new Set(["bil-valorith", "li-post", "li-idea"]);
export const pageItem = (p, both = "") => item("page", p.id, p.label, `${both} ${PAGE_WORDS[p.id] || ""} ${p.words || ""}`, "", SECOND.has(p.id) ? 1 : 0, p);
export function postItem(p) {
  const words = textOf(p, platformsOf(p)[0], langOf(p)) || "";
  return item("post", p.id, p.hook || words.split("\n")[0] || "", `${streamWords(p.stream)} ${POST_WORDS[p.status] || p.status} ${domainWords(p.domain)} ${dateWords(p.date)} ${p.slot || ""} ${String(p.id).slice(0, 8)}`,
    `${words} ${p.citation || ""}`, POST_ORDER[p.status] ?? 4, p);
}
export const ideaItem = (r) => item("idea", r.id, r.source_title || "", `${streamWords(r.stream)} ${IDEA_WORDS[r.status] || r.status} ${domainWords(r.domain)} ${r.source_name || ""}`,
  `${r.note || ""} ${r.source_url || ""}`, IDEA_ORDER[r.status] ?? 4, r);

/** How well one item answers the words typed; 0 when any word is missing. A word that starts a word of the title counts most. */
export function score(it, words) {
  let sum = 0;
  for (const w of words) {
    const s = it.T.startsWith(` ${w}`) ? 40 : it.T.includes(` ${w}`) ? 28 : it.W.includes(` ${w}`) ? 14 : it.T.includes(w) ? 10 : it.B.includes(` ${w}`) ? 5 : 0;
    if (!s) return 0;
    sum += s;
  }
  return sum;
}

export const MAX = { page: 6, post: 8, idea: 6 };
/* how far a row is from now: a slot counts from its own hour in Malaysia, an idea from when it was made */
const away = (i, now) => {
  const at = i.kind === "post" ? (i.row.date ? Date.parse(`${i.row.date}T${i.row.slot || "12:00"}:00+08:00`) : NaN) : i.kind === "idea" ? Date.parse(i.row.created_at || "") : now;
  return Number.isFinite(at) ? Math.abs(at - now) : Number.MAX_SAFE_INTEGER;
};
/** The results for what was typed: [{ kind, items, total }], the kind with the best answer first, empty groups left out. Posts and ideas
    wait for a second letter: one letter matches hundreds of them. Equal answers keep the work first (a draft before a posted one), then
    the slot nearest to now. */
export function search(items, query, { max = MAX, now = Date.now() } = {}) {
  const words = fold(query).split(" ").filter(Boolean);
  if (!words.length) return [];
  const short = words.join("").length < 2;
  return ["page", "post", "idea"].flatMap((kind) => {
    if (short && kind !== "page") return [];
    const hits = items.filter((i) => i.kind === kind).map((i) => [score(i, words), i]).filter(([s]) => s)
      .sort(([a, x], [b, y]) => b - a || x.order - y.order || away(x, now) - away(y, now));
    return hits.length ? [{ kind, best: hits[0][0], items: hits.slice(0, max[kind]).map(([, i]) => i), total: hits.length }] : [];
  }).sort((a, b) => b.best - a.best);
}
