import { AlertTriangle, Check, CircleCheck, CircleDot, Pencil } from "lucide-react";
import { useLang } from "../lib/i18n";

/** The mark of a post's standing, shared by Papan and the schedule: [icon, colour, Malay, English]. */
export const MARKS = {
  posted: [Check, "text-muted", "sudah keluar", "posted"], scheduled: [CircleDot, "text-accent", "dijadualkan", "scheduled"],
  approved: [CircleCheck, "text-ok", "diluluskan", "approved"], draft: [Pencil, "text-warn", "draf", "draft"],
  failed: [AlertTriangle, "text-danger", "saluran gagal", "channel failed"], missed: [AlertTriangle, "text-danger", "terlepas siaran", "missed its turn"],
};
export default function Mark({ state, size = 16, className = "" }) {
  const { t } = useLang();
  const [Icon, tone, bm, en] = MARKS[state] || MARKS.draft;
  return <Icon size={size} role="img" aria-label={t(bm, en)} className={`shrink-0 ${tone} ${className}`} />;
}
