import type { TFunction } from "i18next";
import { paramText } from "../control/api";

type Exists = (key: string) => boolean;
const flat = (code: string) => code.replaceAll(".", "_");

/** "command.approved" -> "Komut onaylandı"; unknown codes stay as they are. */
export function actionText(action: string, t: TFunction, exists: Exists): string {
  const key = `audit.actions.${flat(action)}`;
  return exists(key) ? t(key) : action;
}

/** "command:12" -> "Komut #12". */
export function targetText(target: string | null, t: TFunction, exists: Exists): string {
  if (!target) return "—";
  const [kind = "", id = ""] = target.split(":", 2);
  const key = `audit.targets.${kind}`;
  if (!exists(key)) return target;
  return /^\d+$/.test(id) ? `${t(key)} #${id}` : `${t(key)}${id ? ` ${id}` : ""}`;
}

/** Readable details: known keys and values in the UI language, the rest as key: value. */
export function detailText(
  data: Record<string, unknown> | null,
  t: TFunction,
  lang: string,
  exists: Exists,
  siteCode: (id: number) => string | undefined,
): string {
  if (!data) return "";
  const { from, to, type, mode, params, target, old, new: next, ...rest } = data;
  const tr = (prefix: string, v: unknown) => (exists(`${prefix}.${String(v)}`) ? t(`${prefix}.${String(v)}`) : String(v));
  const out: string[] = [];
  const p = (params ?? {}) as { pct?: number; q_pct?: number; pf?: number; reason?: string };
  if (type !== undefined) out.push([tr("control.cmd", type), paramText(p, t, lang)].filter(Boolean).join(" "));
  if (target && typeof target === "object") {
    const g = target as { site_id?: number; tag?: string; devices?: number[] };
    if (g.site_id !== undefined) out.push(siteCode(g.site_id) ?? `#${g.site_id}`);
    if (g.tag !== undefined) out.push(`${t("control.targetKind.tag")}: ${g.tag}`);
    else if (g.site_id !== undefined) out.push(t("control.wholeSite"));
    else if (g.devices) out.push(t("control.nDevices", { n: g.devices.length }));
  }
  if (mode !== undefined && mode !== null) out.push(tr("control.modes", mode));
  if (from !== undefined && to !== undefined) out.push(`${tr("control.status", from)} → ${tr("control.status", to)}`);
  if (old !== undefined && next !== undefined) out.push(`${tr("role", old)} → ${tr("role", next)}`); // user.role_changed
  if (p.reason) out.push(`${t("control.reasonShort")}: ${p.reason}`);
  for (const [k, v] of Object.entries(rest)) {
    const value = k === "role" ? tr("role", v) : v !== null && typeof v === "object" ? JSON.stringify(v) : String(v);
    out.push(`${tr("audit.keys", k)}: ${value}`);
  }
  return out.join(" · ");
}
