import { slotsOn, myt, PURGE_HOURS, LATE_GRACE_MIN } from "../lib/slots";
import { Modal } from "./ui/Field";
import { publishingOn } from "../lib/publishing";
import { useLang } from "../lib/i18n";

/* Studio's Panduan (argus rule 5: "include the layman guide in the system using ? icon"): what happens to a post and
   why it has or has not gone out, Bahasa Malaysia first and English under it. It reads its numbers (slots, rota, the
   switches) from the settings it is handed rather than restating them, so the guide and the page cannot drift apart.
   The publisher's clock is the one thing a page cannot read: it is .github/workflows/publish.yml, cron
   "20 22,3,11 * * *" UTC, kept here as the Malaysian times it means. Change both together. */
export const PUBLISH_RUNS_MYT = ["06:20", "11:20", "19:20"];

const DAYS_BM = ["Ahad", "Isnin", "Selasa", "Rabu", "Khamis", "Jumaat", "Sabtu"];
const DAYS_EN = ["Sunday", "Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday"];

/* One language at a time (Wan, 11 Nov 2026: "if in english version, all must write in english, same goes to malay"):
   the guide used to print Malay with English under it. The page's language switch decides which one shows. */
function Pair({ bm, en }) {
  const { lang } = useLang();
  return (
    <div className="space-y-1">
      <p className="text-sm leading-relaxed text-ink">{lang === "en" ? en : bm}</p>
    </div>
  );
}

export default function Guide({ open, onClose, settings = {}, brand }) {
  const { t, lang } = useLang();
  const DAYS = lang === "en" ? DAYS_EN : DAYS_BM;
  const reg = slotsOn(brand, "regulab", myt().date).join(" · ");
  const li = slotsOn(brand, "linkedin", myt().date).join(" · ");
  const liDays = Array.isArray(brand?.linkedin?.days) && brand.linkedin.days.length ? brand.linkedin.days : null;
  const rota = [1, 2, 3, 4, 5, 6, 0].map((d) => {
    const v = (brand?.regulab?.schedule || {})[String(d)];
    const list = Array.isArray(v) ? v : v ? [v] : null;
    return { d, list };
  });
  const publishing = publishingOn(settings.publishing);
  const auto = settings.autofill?.enabled === true;
  const runs = PUBLISH_RUNS_MYT.join(" · ");
  const sec = "space-y-2 border-t border-line pt-3";
  return (
    <Modal open={open} onClose={onClose} title={t("Panduan", "Guide")}>
      <div className="max-h-[70vh] space-y-4 overflow-y-auto pr-1">
        <div className="space-y-2">
          <h4 className="text-sm font-semibold">{t("1 · Aliran kerja", "1 · The flow")}</h4>
          <Pair bm="Regulatori, Penerbitan Terkini atau Isu semasa → Jadikan idea → Semasa menulis draf dan gambar → anda semak di tab Post → Luluskan. Hanya post yang anda luluskan akan dihantar."
            en="Regulatory, Latest publication or Current issues → Make an idea → Semasa writes the draft and pictures → you check it in Posts → Approve. Only posts you approve are ever sent." />
        </div>

        <div className={sec}>
          <h4 className="text-sm font-semibold">{t("2 · Bila post keluar", "2 · When a post goes out")}</h4>
          <Pair bm={`Slot ws.regulab: ${reg} MYT. Slot LinkedIn: ${li} MYT${liDays ? `, pada ${liDays.map((d) => DAYS_BM[d]).join(", ")}` : ", setiap hari"}. Penerbit berjalan pada ${runs} MYT. Post yang lewat lebih ${LATE_GRACE_MIN} minit dari slotnya tidak dihantar lewat: post diluluskan dipindah sendiri ke slot kosong seterusnya, dan draf dipindah apabila anda meluluskannya (di Semasa atau Telegram).`}
            en={`ws.regulab slots: ${reg} MYT. LinkedIn slots: ${li} MYT${liDays ? `, on ${liDays.map((d) => DAYS_EN[d]).join(", ")}` : ", every day"}. The publisher runs at ${runs} MYT. A post more than ${LATE_GRACE_MIN} minutes past its slot is never sent late: an approved one moves to the next free slot by itself, and a draft moves when you approve it (in Semasa or on Telegram).`} />
          <p className={`rounded-tile p-2 text-[12.5px] ${publishing ? "bg-ok/10 text-ok" : "bg-warn/10 text-ink"}`}>
            {publishing
              ? t("Penerbitan HIDUP.", "Publishing is ON.")
              : t("Penerbitan MATI: penerbit hanya merekod apa yang akan dihantar (cubaan kering).", "Publishing is OFF: the publisher only records what it would send (a dry run).")}
          </p>
        </div>

        <div className={sec}>
          <h4 className="text-sm font-semibold">{t("3 · Rota minggu", "3 · The weekly rota")}</h4>
          <ul className="grid gap-1 text-[12.5px] sm:grid-cols-2">
            {rota.map(({ d, list }) => (
              <li key={d}><b>{DAYS[d]}</b>: {list === null ? t("semua domain", "any domain") : list.length ? list.join(", ") : t("tiada post", "no posting")}</li>
            ))}
          </ul>
          <Pair bm="Kajian kes (kajian_kes) boleh masuk mana-mana hari yang ada post. Post di luar rota hanya diberi nota, tidak disekat."
            en="A case study (kajian_kes) may take any posting day. A post off the rota gets a note, never a block." />
        </div>

        <div className={sec}>
          <h4 className="text-sm font-semibold">{t("4 · Draf yang tak kena", "4 · A draft that is not right")}</h4>
          <Pair bm="Tulis semula dengan nota: Semasa menulis semula perkataan sahaja, slaid dan gambar kekal. Tolak & ganti: Semasa menulis pengganti untuk slot yang sama, boleh guna gambar yang sama. Sejarah menyimpan setiap versi lama."
            en="Revise with a note: Semasa rewrites the words only; slides and pictures stay. Reject & replace: Semasa writes a replacement for the same slot and can reuse the same pictures. History keeps every older version." />
          <Pair bm={`Post yang ditolak dipadam sendiri ${PURGE_HOURS} jam selepas ditolak. Pulihkan sebelum itu jika perlu.`}
            en={`A rejected post deletes itself ${PURGE_HOURS} hours after it was rejected. Restore it before then if you need it.`} />
        </div>

        <div className={sec}>
          <h4 className="text-sm font-semibold">{t("5 · Semakan", "5 · The checks")}</h4>
          <Pair bm="■ menyekat kelulusan (CTA, laman web dalam kapsyen, sumber media sosial, perkataan Indonesia, dan lain-lain). □ hanya nota. Tekan Betulkan → untuk terus ke tempatnya, atau Buang ayat seruan untuk membuang CTA dan laman web sekali klik."
            en="■ blocks approval (a CTA, a website in a caption, a social media source, an Indonesian word, and so on). □ is only a note. Press Fix → to jump to the place, or Remove ask to take out every CTA and website in one click." />
        </div>

        <div className={sec}>
          <h4 className="text-sm font-semibold">{t("6 · Gambar", "6 · Pictures")}</h4>
          <Pair bm="Jana dengan AI, pilih dari Unsplash, atau muat naik gambar sendiri (dihoskan kekal, tiada kos). Slaid dan poster dilukis tanpa AI, dengan latar gambar anda sendiri dari Studio."
            en="Generate with AI, pick from Unsplash, or upload your own picture (hosted for good, no cost). Slides and posters are drawn without AI, on your own photographs from Studio." />
        </div>

        <div className={sec}>
          <h4 className="text-sm font-semibold">{t("7 · Auto-isi slot kosong", "7 · Filling empty slots")}</h4>
          <p className={`rounded-tile p-2 text-[12.5px] ${auto ? "bg-accent/10 text-ink" : "bg-surface-2 text-muted"}`}>
            {auto
              ? t(`HIDUP: setiap larian Semasa menulis idea untuk slot kosong ${settings.autofill?.days_ahead || 3} hari ke depan, fakta dahulu: pengumuman pengawal selia atau kerajaan di tempat pertama, kemudian sumber rasmi${settings.autofill?.news === true ? ", kemudian berita akhbar" : " (berita akhbar dimatikan)"}. Semuanya draf.`,
                `ON: each Semasa run writes ideas for the empty slots of the next ${settings.autofill?.days_ahead || 3} days, facts first: a regulator's or government announcement first, then official sources${settings.autofill?.news === true ? ", then newspaper headlines" : " (newspaper headlines are off)"}. All of them stay drafts.`)
              : t("MATI: tiada idea ditulis tanpa klik anda. Hidupkan di Tetapan.", "OFF: no idea is written without your click. Switch it on in Settings.")}
          </p>
        </div>

        <div className={sec}>
          <h4 className="text-sm font-semibold">{t("8 · Fakta dahulu, dan istilah teknikal", "8 · Facts first, and technical terms")}</h4>
          <Pair bm="Semasa menulis daripada fakta rasmi: pengumuman pengawal selia atau kerajaan di tempat pertama. Setiap istilah teknikal diterangkan dua kali dengan perkataan yang sama: nota kaki kecil pada poster atau slaid (medan Nota kaki), dan baris Definisi di hujung kapsyen. Maksudnya datang dari rules/glossary.json. Amaran kuning “terangkan ...” bermaksud satu istilah belum diterangkan; ia tidak menghalang kelulusan."
            en="Semasa writes from official facts: an announcement by a regulator or the government comes first. Every technical term is explained twice in the same words: a small footnote on the poster or slide (the Footnote field) and a Definition line at the end of the caption. The meanings come from rules/glossary.json. A yellow “explain ...” warning means a term has not been explained yet; it never blocks approval." />
        </div>
      </div>
    </Modal>
  );
}
