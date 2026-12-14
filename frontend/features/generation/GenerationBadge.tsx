"use client";

import Link from "next/link";
import { LoaderCircle } from "lucide-react";
import { isWorking, useAudioJob } from "@/features/audio/AudioJobContext";
import { isInstalling, useComponentJob } from "@/features/components/ComponentJobContext";
import { isActive, useGeneration } from "@/features/generation/GenerationContext";
import { isExporting, useMontageJob } from "@/features/montage/MontageJobContext";
import { isRendering, useRender } from "@/features/three-d/RenderContext";
import { format, useI18n } from "@/lib/i18n";
import { STUDIO_ROUTE } from "@/lib/navigation";

/** Rappel dans l'en-tête : un calcul, un export ou une installation tourne, quelle que soit la page affichée. */
export function GenerationBadge() {
  const { dict } = useI18n();
  const { job } = useGeneration();
  const render = useRender().job;
  const audio = useAudioJob().job;
  const montage = useMontageJob().job;
  const component = useComponentJob().job;

  let label: string;
  let href: string;
  if (job && isActive(job)) {
    label = job.state === "sampling" ? format(dict.generation.badgeStep, { step: job.step, total: job.total_steps }) : dict.generation.badge;
    href = `${STUDIO_ROUTE[job.universe]}${job.project_id ? `?project=${encodeURIComponent(job.project_id)}` : ""}`;
  } else if (render && isRendering(render)) {
    const t = dict.threeD.render;
    label = render.state === "rendering" ? format(t.badge, { frame: render.frame, total: render.total_frames }) : t.badgePreparing;
    href = `/scenes?scene=${encodeURIComponent(render.scene_id)}`;
  } else if (audio && isWorking(audio)) {
    label = dict.audio.progress.badge[audio.kind];
    href = `/voice?tab=${audio.kind}`;
  } else if (montage && isExporting(montage)) {
    const t = dict.montage.result;
    label = montage.state === "encoding" ? format(t.badge, { frame: montage.step, total: montage.total_steps }) : t.badgePreparing;
    href = `/editor?montage=${encodeURIComponent(montage.montage_id)}`;
  } else if (component && isInstalling(component)) {
    label = format(dict.components.badge, { name: dict.components.titles[component.component_id] });
    href = "/settings#components";
  } else return null;

  return (
    <Link
      href={href}
      className="inline-flex items-center gap-2 rounded-lg border border-amina-violet/40 bg-amina-violet/10 px-3 py-1.5 text-xs font-medium text-white hover:bg-amina-violet/20"
    >
      <LoaderCircle className="size-3.5 animate-spin" aria-hidden="true" />
      <span className="tabular-nums">{label}</span>
    </Link>
  );
}
