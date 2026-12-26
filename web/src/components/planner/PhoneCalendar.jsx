import { useState } from "react";
import { Copy, Smartphone } from "lucide-react";
import { useLang } from "../../lib/i18n";
import { DEFAULT_FEED, KINDS, feedUrl, newToken, webcal } from "../../lib/planner";
import Button from "../ui/Button";
import { Modal } from "../ui/Field";

/** The private link that shows the planner in the phone's own calendar. Made, changed and turned off here. */
export default function PhoneCalendar({ open, onClose, feed, saveFeed, base, busy, onToast }) {
  const { t, lang } = useLang();
  const L = lang === "en" ? 1 : 0, on = Boolean(feed?.token), kinds = feed?.kinds || DEFAULT_FEED;
  const [shown, setShown] = useState(false);
  const url = on ? feedUrl(base, feed.token) : "";
  const site = `${window.location.origin}${window.location.pathname}`;
  const make = async () => { if (await saveFeed({ token: newToken(), kinds, lang, site, at: new Date().toISOString() })) onToast(t("Pautan dibuat.", "Link made."), "ok"); };
  const off = async () => { if (window.confirm(t("Tutup pautan? Kalendar telefon akan berhenti dikemas kini.", "Turn the link off? The phone calendar will stop updating."))) await saveFeed({ kinds }); };
  const again = async () => { if (window.confirm(t("Buat pautan baharu? Pautan lama terus mati, jadi tambah semula pada telefon.", "Make a new link? The old one stops at once, so add it to the phone again."))) await make(); };
  const copy = async () => { try { await navigator.clipboard.writeText(url); onToast(t("Pautan disalin.", "Link copied."), "ok"); } catch { setShown(true); } };
  const toggle = (k) => saveFeed({ ...feed, kinds: kinds.includes(k) ? kinds.filter((x) => x !== k) : [...kinds, k] });
  return (
    <Modal open={open} onClose={onClose} title={t("Kalendar telefon", "Phone calendar")}>
      <div className="space-y-4 text-sm" data-phone-calendar>
        <p>{t("Satu pautan peribadi supaya perancang ini muncul dalam kalendar iPhone, Google atau Outlook dan dikemas kini sendiri.", "One private link that puts this planner in your iPhone, Google or Outlook calendar and keeps it up to date.")}</p>
        {!on ? <Button disabled={busy} onClick={make} data-make-link><Smartphone size={14} /> {t("Buat pautan", "Make the link")}</Button> : (
          <>
            <div className="flex flex-wrap gap-2">
              <a href={webcal(url)} className="inline-flex min-h-[44px] items-center gap-2 rounded-pill bg-accent px-4 text-sm font-medium text-accent-ink lg:min-h-[38px]"><Smartphone size={14} /> {t("Tambah pada iPhone / Mac", "Add on iPhone / Mac")}</a>
              <Button variant="ghost" onClick={copy}><Copy size={14} /> {t("Salin pautan", "Copy the link")}</Button>
            </div>
            {shown && <p className="break-all rounded-tile bg-surface-2 p-2 font-mono text-xs">{url}</p>}
            <p className="text-muted">{t("Google Calendar: pada komputer, pilih “Other calendars” → “From URL”, kemudian tampal pautan. Google boleh ambil beberapa jam untuk menunjukkan perubahan.", "Google Calendar: on a computer, choose “Other calendars” → “From URL” and paste the link. Google can take some hours to show a change.")}</p>
            <fieldset><legend className="mb-1 font-medium">{t("Yang ditunjuk pada telefon", "What the phone shows")}</legend>
              <div className="grid grid-cols-2 gap-1">{Object.keys(KINDS).map((k) => <label key={k} className="flex min-h-[36px] items-center gap-2"><input type="checkbox" disabled={busy} checked={kinds.includes(k)} onChange={() => toggle(k)} /> {KINDS[k][L]}</label>)}</div></fieldset>
            <div className="flex flex-wrap gap-2 border-t border-line pt-3"><Button size="sm" variant="ghost" disabled={busy} onClick={again}>{t("Buat pautan baharu", "Make a new link")}</Button><Button size="sm" variant="danger" disabled={busy} onClick={off}>{t("Tutup pautan", "Turn it off")}</Button></div>
          </>
        )}
        <p className="rounded-tile bg-warn/10 p-3 text-warn">{t("Sesiapa yang ada pautan ini boleh membacanya, jadi jangan kongsi. Amaun, nama klien dan nama projek tidak dihantar ke telefon.", "Anyone who has this link can read it, so do not share it. Amounts, client names and project names are never sent to the phone.")}</p>
      </div>
    </Modal>
  );
}
