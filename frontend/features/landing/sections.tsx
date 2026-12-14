import { Box, Check, Clapperboard, Code, Heart, Lock, ShieldCheck, type LucideIcon } from "lucide-react";
import { format, useI18n } from "@/lib/i18n";

/** Parties communes à l'accueil de l'application et à celui du site public. */

const DONE_PHASES = 8;
const PHASE_KEYS = ["p1", "p2", "p3", "p4", "p5", "p6", "p7", "p8"] as const;

function Principle({ icon: Icon, title, desc }: { icon: LucideIcon; title: string; desc: string }) {
  return (
    <div className="rounded-2xl border border-line bg-ink-900/60 p-5">
      <Icon className="size-5 text-amina-violet" aria-hidden="true" />
      <h3 className="mt-3 font-semibold text-white">{title}</h3>
      <p className="mt-1 text-sm text-zinc-400">{desc}</p>
    </div>
  );
}

export function PrinciplesSection() {
  const t = useI18n().dict.landing;
  return (
    <section className="py-12">
      <h2 className="text-2xl font-semibold text-white">{t.principlesTitle}</h2>
      <div className="mt-6 grid grid-cols-1 gap-4 sm:grid-cols-2 lg:grid-cols-4">
        <Principle icon={Heart} title={t.principleFreeTitle} desc={t.principleFreeDesc} />
        <Principle icon={Lock} title={t.principleLocalTitle} desc={t.principleLocalDesc} />
        <Principle icon={Code} title={t.principleOpenTitle} desc={t.principleOpenDesc} />
        <Principle icon={ShieldCheck} title={t.principleHonestTitle} desc={t.principleHonestDesc} />
      </div>
    </section>
  );
}

/** Les deux univers. `wrap` entoure chaque carte : un lien vers le studio dans l'application, un simple bloc sur le site. */
export function UniversesSection({
  wrap,
}: {
  wrap: (universe: "realistic" | "animation3d", className: string, content: React.ReactNode) => React.ReactNode;
}) {
  const t = useI18n().dict.landing;
  const card = (Icon: LucideIcon, title: string, desc: string) => (
    <>
      <div className="flex items-center justify-between">
        <span className="grid size-11 place-items-center rounded-xl bg-white/10">
          <Icon className="size-5 text-white" aria-hidden="true" />
        </span>
        <span className="rounded-full border border-white/15 px-2.5 py-1 text-[11px] font-medium text-zinc-200">{t.localBadge}</span>
      </div>
      <h3 className="mt-6 text-xl font-semibold text-white">{title}</h3>
      <p className="mt-2 text-sm leading-relaxed text-zinc-300">{desc}</p>
    </>
  );
  const className = "relative flex flex-col overflow-hidden rounded-3xl border border-line bg-linear-to-br p-7";
  return (
    <section className="py-12">
      <h2 className="text-2xl font-semibold text-white">{t.universesTitle}</h2>
      <div className="mt-6 grid grid-cols-1 gap-5 md:grid-cols-2">
        {wrap("realistic", `${className} from-amina-indigo/25 to-ink-900`, card(Clapperboard, t.realisticTitle, t.realisticDesc))}
        {wrap("animation3d", `${className} from-amina-violet/25 to-ink-900`, card(Box, t.animationTitle, t.animationDesc))}
      </div>
    </section>
  );
}

export function RoadmapSection() {
  const { dict } = useI18n();
  const t = dict.landing;
  return (
    <section id="roadmap" className="scroll-mt-8 py-12">
      <h2 className="text-2xl font-semibold text-white">{t.roadmapTitle}</h2>
      <ol className="mt-6 grid grid-cols-1 gap-3 sm:grid-cols-2">
        {PHASE_KEYS.map((key, index) => {
          const phase = index + 1;
          const done = phase <= DONE_PHASES;
          return (
            <li key={key} className="flex items-center gap-4 rounded-xl border border-line bg-ink-900/60 p-4">
              <span
                className={`grid size-9 shrink-0 place-items-center rounded-lg text-sm font-bold ${
                  done ? "bg-emerald-400/15 text-emerald-200" : "bg-white/5 text-zinc-400"
                }`}
              >
                {done ? <Check className="size-4" aria-hidden="true" /> : phase}
              </span>
              <div className="min-w-0">
                <p className="text-sm font-medium text-white">{t.phases[key]}</p>
                <p className={`text-xs ${done ? "text-emerald-300" : "text-zinc-500"}`}>
                  {format(dict.common.phase, { n: phase })} · {done ? t.roadmapDone : t.roadmapPlanned}
                </p>
              </div>
            </li>
          );
        })}
      </ol>
    </section>
  );
}
