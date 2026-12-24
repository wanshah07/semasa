/* The rota's domains as a reader sees them, [Malay, English]. The ids are the ones in settings.brand and rules/compliance.json. */
export const DOMAIN_WORDS = {
  kosmetik: ["Kosmetik", "Cosmetics"], kajian_kes: ["Kajian kes", "Case study"], sains_kosmetik: ["Sains kosmetik", "Cosmetic science"], halal_my: ["Halal", "Halal"],
  fatwa: ["Fatwa", "Fatwa"], farmaseutikal: ["Farmaseutikal", "Pharma"], makanan: ["Makanan", "Food"],
};
/* the same in one short word, for a day's heading on the schedule */
const SHORT = { kajian_kes: ["Kes", "Cases"], sains_kosmetik: ["Sains", "Science"], farmaseutikal: ["Farma", "Pharma"] };
export const domainShort = (id, lang) => (SHORT[id] ? SHORT[id][lang === "en" ? 1 : 0] : domainName(id, lang));
/** One domain in the page's language; an id this list does not know is shown as it is. */
export const domainName = (id, lang) => (DOMAIN_WORDS[id] ? DOMAIN_WORDS[id][lang === "en" ? 1 : 0] : id || "");
