"use client";

import { Info, OctagonExclamationPoint, TriangleExclamationPoint, type LucideIcon } from "lucide-react";
import { format, useI18n } from "@/lib/i18n";
import type { PreflightCheck, Severity } from "@/lib/types";

const SEVERITY: Record<Severity, { icon: LucideIcon; className: string }> = {
  critical: { icon: OctagonExclamationPoint, className: "text-rose-300" },
  warning: { icon: TriangleExclamationPoint, className: "text-amber-200" },
  info: { icon: Info, className: "text-sky-200" },
};

/** Vérifications du moteur, traduites. `texts` : un modèle de phrase par code. */
export function CheckList({ checks, texts }: { checks: PreflightCheck[]; texts: Record<string, string> }) {
  const { formatNumber } = useI18n();
  return checks.map((check, index) => {
    const { icon: Icon, className } = SEVERITY[check.severity];
    const params = Object.fromEntries(Object.entries(check.params).map(([key, value]) => [key, typeof value === "number" ? formatNumber(value) : value]));
    return (
      <p key={`${check.code}-${index}`} className={`flex items-start gap-2 ${className}`}>
        <Icon className="mt-0.5 size-4 shrink-0" aria-hidden="true" />
        {format(texts[check.code] ?? check.code, params)}
      </p>
    );
  });
}
