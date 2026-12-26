import { useLang } from "../../lib/i18n";
import { AREAS, REPEATS } from "../../lib/planner";
import Button from "../ui/Button";
import { Input, Label, Modal, Segmented, Select, TextArea } from "../ui/Field";

/** The one form for a plan or a task. */
export default function PlanForm({ form, setForm, onSave, onDelete, busy }) {
  const { t, lang } = useLang();
  const L = lang === "en" ? 1 : 0;
  const set = (k) => (e) => setForm({ ...form, [k]: e?.target ? (e.target.type === "checkbox" ? e.target.checked : e.target.value) : e });
  const opts = (map) => Object.entries(map).map(([k, v]) => [k, v[L]]);
  return (
    <Modal open={Boolean(form)} onClose={() => setForm(null)} title={form?.id ? t("Sunting", "Edit") : t("Tambah ke perancang", "Add to the planner")}>
      {form && (
        <form className="grid gap-3 sm:grid-cols-2" data-unsaved={form.title ? "" : undefined} data-plan-form onSubmit={(e) => { e.preventDefault(); onSave(form); }}>
          <div className="sm:col-span-2"><Segmented value={form.kind} onChange={set("kind")} options={[["plan", t("Rancangan", "Plan")], ["task", t("Tugasan", "Task")]]} /></div>
          <label className="sm:col-span-2"><Label>{t("Tajuk", "Title")}</Label><Input autoFocus maxLength={200} value={form.title} onChange={set("title")} placeholder={form.kind === "task" ? t("Contoh: Bayar cukai jalan", "e.g. Renew road tax") : t("Contoh: Audit GMP klien", "e.g. Client GMP audit")} /></label>
          <label><Label hint={form.kind === "task" ? t("boleh kosong", "may be empty") : ""}>{t("Mula", "Start")}</Label><Input type="date" value={form.start_date || ""} onChange={set("start_date")} /></label>
          <label><Label hint={t("jika lebih sehari", "if more than a day")}>{t("Tamat", "End")}</Label><Input type="date" value={form.end_date || ""} min={form.start_date || undefined} onChange={set("end_date")} /></label>
          <label><Label hint={t("kosong = sepanjang hari", "empty = all day")}>{t("Masa", "Time")}</Label><Input type="time" value={form.at_time || ""} onChange={set("at_time")} /></label>
          <label><Label>{t("Ulang", "Repeat")}</Label><Select className="w-full" value={form.repeat} onChange={set("repeat")} options={opts(REPEATS)} /></label>
          <label><Label>{t("Bahagian", "Area")}</Label><Select className="w-full" value={form.area} onChange={set("area")} options={opts(AREAS)} /></label>
          <label className="sm:col-span-2"><Label>{t("Nota", "Notes")}</Label><TextArea rows={2} value={form.notes || ""} onChange={set("notes")} /></label>
          {form.kind === "plan" && <label className="flex items-center gap-2 text-sm sm:col-span-2"><input type="checkbox" checked={Boolean(form.is_goal)} onChange={set("is_goal")} /> {t("Kerja untuk matlamat utama", "Work for the main goal")}</label>}
          {form.kind === "task" && <label className="flex items-center gap-2 text-sm sm:col-span-2"><input type="checkbox" data-remind checked={Boolean(form.remind)} onChange={set("remind")} /> {t("Ingatkan saya di Telegram pada masa itu", "Remind me on Telegram at that hour")}</label>}
          <label className="flex items-center gap-2 text-sm sm:col-span-2"><input type="checkbox" checked={Boolean(form.is_private)} onChange={set("is_private")} /> {t("Peribadi: kalendar telefon hanya tunjuk “Sibuk”", "Private: the phone calendar only says “Busy”")}</label>
          <div className="flex justify-between gap-2 sm:col-span-2">
            {form.id ? <Button type="button" variant="danger" disabled={busy} onClick={() => onDelete(form)}>{t("Padam", "Delete")}</Button> : <span />}
            <Button type="submit" disabled={busy}>{t("Simpan", "Save")}</Button>
          </div>
        </form>
      )}
    </Modal>
  );
}
