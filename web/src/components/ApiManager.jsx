import { useEffect, useMemo, useRef, useState } from "react";
import { ArrowDown, ArrowUp, GripVertical, Loader2, Plus, RotateCcw, Trash2 } from "lucide-react";
import { errText, supabase } from "../lib/SupabaseClient";
import { useLang } from "../lib/i18n";
import { colourFor } from "../lib/robots";
import { formOf, rpcArgs } from "../lib/aiProviders";
import { apiRows, lastWriter, moved, removedRows, withOrder, withPutBack, withRemoved, withSwitch } from "../lib/apiList";
import Card from "./ui/Card";
import Button from "./ui/Button";
import { Modal, Segmented } from "./ui/Field";

/* Every API in one list (Wan, 28 Dec 2026: "let me remove, off/on, and organize the API interface"): drag or step a row to say who
   is asked first, one switch to turn it off everywhere, one bin to remove it. A built-in robot's choice is written to
   settings.ai_team (lib/apiList.js); a provider Wan added uses its own row (supabase/074), where removing deletes its key too. */

const DOT = { ok: "bg-ok", bad: "bg-danger", off: "bg-muted" };
const SAVE_AFTER = 1200;            // each save wakes a check of every API, so several quick moves are saved once

function Switch({ on, busy, label, onClick }) {
  return (
    <button type="button" role="switch" aria-checked={on} aria-label={label} disabled={busy} onClick={onClick}
      className="grid h-11 w-14 shrink-0 place-items-center disabled:opacity-50">
      <span className={`relative block h-6 w-11 rounded-full transition ${on ? "bg-ok" : "bg-line"}`}>
        <span className={`absolute top-0.5 h-5 w-5 rounded-full bg-white shadow transition-all ${on ? "left-[22px]" : "left-0.5"}`} />
      </span>
    </button>
  );
}

export default function ApiManager({ statusRows = [], usageRows = [], providers = [], team, save, onChanged, onToast, onAdd }) {
  const { t, lang } = useLang();
  const L = lang === "en" ? 1 : 0;
  const [ops, setOps] = useState([]);                    // changes shown at once and not saved yet: [(team) => team]
  const [filter, setFilter] = useState("all");
  const [busy, setBusy] = useState("");                  // the provider whose own row is being saved
  const [saving, setSaving] = useState(false);
  const [asking, setAsking] = useState(null);            // the row whose removal is being confirmed
  const [drag, setDrag] = useState("");
  const latest = useRef(team);
  latest.current = team;
  const canSave = typeof save === "function";

  const now = useMemo(() => ops.reduce((x, f) => f(x), team), [ops, team]);
  const rows = useMemo(() => apiRows({ statusRows, usageRows, providers, team: now }), [statusRows, usageRows, providers, now]);
  const gone = useMemo(() => removedRows(now, statusRows), [now, statusRows]);
  const slugs = rows.map((r) => r.slug);
  const count = (g) => rows.filter((r) => r.group === g).length;
  const shown = filter === "all" ? rows : rows.filter((r) => r.group === filter);

  // one save for a burst of moves, laid over the newest settings so a pin saved meanwhile is kept
  useEffect(() => {
    if (!ops.length || saving) return undefined;
    const id = setTimeout(async () => {
      const todo = ops;
      setSaving(true);
      try { await save("ai_team", todo.reduce((x, f) => f(x), latest.current)); }
      catch (e) { onToast?.(t("Tidak disimpan: {e}", "Not saved: {e}", { e: e?.message || String(e) }), "danger"); }
      setOps((cur) => cur.filter((f) => !todo.includes(f)));
      setSaving(false);
    }, SAVE_AFTER);
    return () => clearTimeout(id);
  }, [ops, saving]); // eslint-disable-line react-hooks/exhaustive-deps
  // leaving the page inside that second still saves what was changed
  const waiting = useRef(null);
  waiting.current = ops.length && !saving ? () => save("ai_team", ops.reduce((x, f) => f(x), latest.current)) : null;
  useEffect(() => () => { waiting.current?.().catch?.(() => {}); }, []);

  const change = (f) => { if (canSave) setOps((cur) => [...cur, f]); };
  const move = (slug, to) => { const next = moved(slugs, slug, to); if (next.join() !== slugs.join()) change((x) => withOrder(x, next)); };

  const refused = (r) => {
    if (!lastWriter(rows, r.slug)) return false;
    onToast?.(t("{n} satu-satunya API yang masih boleh menulis. Hidupkan atau tambah yang lain dahulu.", "{n} is the only API that can still write. Switch on or add another one first.", { n: r.name }), "danger");
    return true;
  };

  async function provider(name, args) {
    setBusy(args.p_id);
    const { error } = await supabase.rpc(name, args);
    if (error) onToast?.(errText(error), "danger"); else await onChanged?.();
    setBusy("");
    return !error;
  }

  async function toggle(r) {
    const on = r.group === "off";
    if (!on && refused(r)) return;
    if (r.added) { if (!await provider("semasa_save_ai_provider", rpcArgs({ ...formOf(r.provider), enabled: on }))) return; }
    else change((x) => withSwitch(x, r.slug, on));
    onToast?.(on ? t("{n} dihidupkan.", "{n} is on.", { n: r.name }) : t("{n} dimatikan: tiada kerja akan menggunakannya.", "{n} is off: nothing will use it.", { n: r.name }), "ok");
  }

  async function remove(r) {
    setAsking(null);
    if (r.added) { if (!await provider("semasa_delete_ai_provider", { p_id: r.slug })) return; }
    else change((x) => withRemoved(x, r.slug));
    onToast?.(t("{n} dibuang.", "{n} removed.", { n: r.name }), "ok");
  }

  return (
    <Card className="p-3 sm:p-4" data-api-manager>
      <div className="mb-3 flex flex-wrap items-center justify-between gap-2">
        <Segmented value={filter} onChange={setFilter} options={[["all", `${t("Semua", "All")} ${rows.length}`], ["ok", `${t("Berfungsi", "Working")} ${count("ok")}`],
          ["bad", `${t("Bermasalah", "Not working")} ${count("bad")}`], ["off", `${t("Dimatikan", "Off")} ${count("off")}`]]} />
        <span className="flex items-center gap-2">
          {(ops.length > 0 || saving) && <span className="inline-flex items-center gap-1 text-xs text-muted" role="status"><Loader2 size={12} className="animate-spin" /> {t("Menyimpan…", "Saving…")}</span>}
          <Button size="sm" onClick={onAdd} data-api-add><Plus size={13} /> {t("Tambah API", "Add an API")}</Button>
        </span>
      </div>

      <ol className="divide-y divide-line rounded-tile border border-line" data-api-list>
        {shown.map((r, i) => {
          const at = slugs.indexOf(r.slug), up = shown[i - 1], down = shown[i + 1];
          return (
            <li key={r.slug} data-api-row={r.slug} data-group={r.group}
              onDragOver={(e) => { if (drag) e.preventDefault(); }} onDrop={(e) => { e.preventDefault(); if (drag) move(drag, at); setDrag(""); }}
              className={`flex flex-wrap items-center gap-x-2 gap-y-1 px-2 py-2 sm:flex-nowrap sm:px-3 ${drag === r.slug ? "opacity-40" : ""} ${r.group === "off" ? "bg-surface-2/50" : ""}`}>
              <span draggable={canSave} onDragStart={(e) => { setDrag(r.slug); e.dataTransfer.effectAllowed = "move"; e.dataTransfer.setData("text/plain", r.slug); }} onDragEnd={() => setDrag("")}
                className="hidden cursor-grab text-muted lg:block" title={t("Seret untuk menyusun", "Drag to arrange")} aria-hidden="true"><GripVertical size={16} /></span>
              <span className="w-5 shrink-0 text-center text-sm tabular-nums text-muted">{at + 1}</span>
              <span className="h-8 w-1 shrink-0 rounded-full" style={{ background: colourFor(r, r.group === "ok") }} aria-hidden="true" />
              <div className="min-w-0 flex-1 basis-[calc(100%-4rem)] sm:basis-0">
                <p className="flex items-center gap-2 text-sm font-medium"><span className="truncate">{r.name}</span>{r.second && <span className="shrink-0 text-xs font-normal text-muted">{r.second}</span>}</p>
                <p className="flex items-center gap-1.5 text-xs"><span className={`h-2 w-2 shrink-0 rounded-full ${DOT[r.group]}`} aria-hidden="true" />
                  <span className={`truncate ${r.group === "bad" ? "text-danger" : "text-muted"}`} title={r.row?.error || ""}>{r.why[L]}</span></p>
                <p className="truncate text-[11px] text-muted">{[r.model, r.host].filter(Boolean).join(" · ")}</p>
              </div>
              <div className="ml-auto flex shrink-0 items-center">
                <button type="button" disabled={!canSave || !up} onClick={() => move(r.slug, slugs.indexOf(up.slug))} aria-label={t("Naikkan {n}", "Move {n} up", { n: r.name })}
                  className="grid h-11 w-9 place-items-center text-muted hover:text-ink disabled:opacity-25"><ArrowUp size={16} /></button>
                <button type="button" disabled={!canSave || !down} onClick={() => move(r.slug, slugs.indexOf(down.slug))} aria-label={t("Turunkan {n}", "Move {n} down", { n: r.name })}
                  className="grid h-11 w-9 place-items-center text-muted hover:text-ink disabled:opacity-25"><ArrowDown size={16} /></button>
                <Switch on={r.group !== "off"} busy={!canSave || busy === r.slug} label={t("{n}: hidup atau mati", "{n}: on or off", { n: r.name })} onClick={() => toggle(r)} />
                <button type="button" disabled={!canSave || busy === r.slug} onClick={() => { if (!refused(r)) setAsking(r); }} aria-label={t("Buang {n}", "Remove {n}", { n: r.name })}
                  className="grid h-11 w-9 place-items-center text-muted hover:text-danger disabled:opacity-25"><Trash2 size={16} /></button>
              </div>
            </li>
          );
        })}
        {!shown.length && <li className="p-4 text-sm text-muted">{t("Tiada API dalam kumpulan ini.", "No API in this group.")}</li>}
      </ol>
      <p className="mt-2 text-xs text-muted">{t("Yang teratas ditanya dahulu untuk menulis dan membaca; jika ia tidak menjawab, yang seterusnya mengambil alih. Gambar ada susunannya sendiri: ChatGPT dahulu, KiosAPI terakhir.",
        "The top one is asked first to write and read; when it does not answer, the next one takes over. Pictures keep their own order: ChatGPT first, KiosAPI last.")}</p>

      {gone.length > 0 && (
        <div className="mt-3 rounded-tile bg-surface-2/60 p-3" data-api-removed>
          <p className="mb-1 text-xs font-medium text-muted">{t("Dibuang", "Removed")}</p>
          {gone.map((r) => (
            <p key={r.slug} className="flex items-center justify-between gap-2 text-sm"><span>{r.name}{r.second && <span className="text-xs text-muted"> {r.second}</span>}</span>
              <Button size="sm" variant="ghost" disabled={!canSave} onClick={() => change((x) => withPutBack(x, r.slug))}><RotateCcw size={12} /> {t("Letak semula", "Put back")}</Button></p>
          ))}
        </div>
      )}

      <Modal open={!!asking} onClose={() => setAsking(null)} title={asking ? t("Buang {n}?", "Remove {n}?", { n: asking.name }) : ""}>
        {asking && <div className="space-y-4" data-api-confirm>
          <p className="text-sm">{asking.added
            ? t("API ini dan kuncinya dipadam terus daripada Semasa. Untuk menggunakannya semula, anda perlu tampal kunci itu sekali lagi. Jika hanya mahu berehat sekejap, matikan sahaja.",
              "This API and its key are deleted from Semasa for good. To use it again you would have to paste the key once more. If you only want a break from it, switch it off instead.")
            : t("API ini hilang daripada halaman dan tiada kerja menggunakannya. Kuncinya masih tersimpan, jadi anda boleh letak semula bila-bila masa.",
              "This API leaves the page and nothing uses it. Its key stays saved, so you can put it back at any time.")}</p>
          <div className="flex justify-end gap-2">
            <Button variant="ghost" size="sm" onClick={() => setAsking(null)}>{t("Batal", "Cancel")}</Button>
            <Button variant="danger" size="sm" onClick={() => remove(asking)} data-api-remove-yes><Trash2 size={13} /> {asking.added ? t("Padam terus", "Delete for good") : t("Buang", "Remove")}</Button>
          </div>
        </div>}
      </Modal>
    </Card>
  );
}
