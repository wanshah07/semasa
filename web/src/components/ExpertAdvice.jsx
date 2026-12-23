import { useState } from "react";
import { Check, ExternalLink, Lightbulb, Moon, RotateCcw } from "lucide-react";
import { useLang } from "../lib/i18n";
import { TABLES, errText, supabase } from "../lib/SupabaseClient";
import { stampMYT } from "../lib/format";
import { adviceOf, safeUrl, shownAdvice, withStatus } from "../lib/expertAdvice";
import Button from "./ui/Button";
import Card from "./ui/Card";

/* What the AI experts' posts could bring to Semasa and to ws.regulab's marketing (Wan, 23 Dec 2026: "read and analyze AI expert post
   and recommend me to implement the new update ... automatically"). The worker writes the list once a day; Wan answers want it / not
   now here or on Telegram. An answer only marks the row: nothing is built, switched on or posted by it. */
const EFFORT = { kecil: ["kerja kecil", "small job"], sederhana: ["kerja sederhana", "medium job"], besar: ["kerja besar", "big job"] };

export default function ExpertAdvice({ row, save, onToast }) {
  const { t, lang } = useLang();
  const [local, setLocal] = useState(null);
  const [busy, setBusy] = useState("");
  const [later, setLater] = useState(false);
  const now = local && (!row?.at || local.at === row.at) ? local : row;
  const items = adviceOf(now);
  const shown = shownAdvice(items, later);
  const hidden = items.filter((x) => x.status === "later").length;
  const say = (pair) => pair[lang === "en" ? 1 : 0];

  async function answer(x, status) {
    setBusy(x.id);
    try {
      // the row as it is NOW: the worker, or a tap on Telegram, may have changed it since the page read it
      const { data, error } = await supabase.from(TABLES.settings).select("value").eq("key", "expert_advice").limit(1);
      if (error) throw error;
      const next = withStatus(data?.[0]?.value, x.id, status, new Date().toISOString());
      if (!next) { onToast(t("Cadangan itu sudah tiada.", "That recommendation is gone."), "danger"); return; }
      await save("expert_advice", next);
      setLocal(next);
      onToast(status === "want" ? t("Disimpan dalam senarai Nak. Belum dibina.", "Kept on your want list. Not built yet.")
        : status === "later" ? t("Diketepikan.", "Set aside.") : t("Dikembalikan.", "Brought back."));
    } catch (e) { onToast(errText(e), "danger"); } finally { setBusy(""); }
  }

  return (
    <Card className="mb-5 p-4" data-expert-advice>
      <div className="flex flex-wrap items-baseline gap-x-3 gap-y-1">
        <h2 className="flex items-center gap-2 text-base font-semibold text-ink"><Lightbulb size={16} className="text-accent" /> {t("Cadangan daripada pakar AI", "From the AI experts")}</h2>
        <span className="text-xs text-muted">{now?.at ? t("Dibaca {at} · sekali sehari", "Read {at} · once a day", { at: stampMYT(now.at) }) : t("Belum dibaca lagi.", "Not read yet.")}</span>
        {hidden > 0 && <button type="button" onClick={() => setLater((v) => !v)} className="ml-auto text-xs font-medium text-accent hover:underline" data-advice-later>
          {later ? t("Sembunyi yang diketepikan", "Hide the set aside") : t("Tunjuk {n} yang diketepikan", "Show {n} set aside", { n: hidden })}</button>}
      </div>
      {!shown.length && <p className="mt-2 text-sm text-muted">{t("Tiada cadangan baharu. Post pakar dibaca sekali sehari; yang promosi atau yang Semasa sudah ada tidak disenaraikan.",
        "Nothing new. The experts' posts are read once a day; promotions, and what Semasa already does, are left out.")}</p>}
      <ul className="mt-3 divide-y divide-line">
        {shown.map((x) => (
          <li key={x.id} className={`py-3 first:pt-0 last:pb-0 ${x.status === "later" ? "opacity-60" : ""}`} data-advice={x.id}>
            <div className="flex flex-wrap items-center gap-x-2 gap-y-1">
              <h3 className="text-sm font-semibold text-ink">{x.title}</h3>
              <span className="rounded-pill bg-surface-2 px-2 py-0.5 text-[11px] text-muted">{x.area === "marketing" ? "Marketing" : t("Sistem", "System")} · {say(EFFORT[x.effort] || EFFORT.sederhana)}</span>
              {x.status === "want" && <span className="inline-flex items-center gap-1 text-[11px] font-medium text-accent"><Check size={12} /> {t("Anda nak", "You want it")}</span>}
            </div>
            <p className="mt-1 max-w-[75ch] text-sm leading-relaxed text-ink">{x.what}</p>
            <p className="mt-1 max-w-[75ch] text-sm leading-relaxed text-muted"><strong className="font-medium text-ink">{t("Faedah:", "Benefit:")}</strong> {x.benefit} <strong className="font-medium text-ink">{t("Cara:", "How:")}</strong> {x.how}</p>
            <div className="mt-2 flex flex-wrap items-center gap-2">
              {x.status !== "want" && <Button size="sm" disabled={busy === x.id} onClick={() => answer(x, "want")} data-advice-want><Check size={13} /> {t("Nak", "Want it")}</Button>}
              {x.status === "new" && <Button size="sm" variant="ghost" disabled={busy === x.id} onClick={() => answer(x, "later")} data-advice-not-now><Moon size={13} /> {t("Tak sekarang", "Not now")}</Button>}
              {x.status !== "new" && <Button size="sm" variant="ghost" disabled={busy === x.id} onClick={() => answer(x, "new")}><RotateCcw size={13} /> {t("Batal pilihan", "Undo")}</Button>}
              {x.sources.map((s) => safeUrl(s.url) && (
                <a key={s.url} href={safeUrl(s.url)} target="_blank" rel="noreferrer" className="inline-flex min-h-[32px] items-center gap-1 text-xs text-accent hover:underline"><ExternalLink size={12} /> @{s.handle}</a>
              ))}
            </div>
          </li>
        ))}
      </ul>
    </Card>
  );
}
