"use client";

import Link from "next/link";
import { ArrowRight, Info } from "lucide-react";
import { BackendStatus } from "@/components/BackendStatus";
import { LanguageSwitcher } from "@/components/LanguageSwitcher";
import { Logo } from "@/components/Logo";
import { PrinciplesSection, RoadmapSection, UniversesSection } from "@/features/landing/sections";
import { useI18n } from "@/lib/i18n";
import { STUDIO_ROUTE } from "@/lib/navigation";

export function LandingView() {
  const { dict } = useI18n();
  const t = dict.landing;

  return (
    <div className="amina-glow min-h-screen">
      <header className="mx-auto flex max-w-6xl items-center justify-between gap-4 px-6 py-5">
        <Logo />
        <div className="flex items-center gap-2">
          <div className="hidden sm:block">
            <BackendStatus />
          </div>
          <LanguageSwitcher />
        </div>
      </header>

      <main className="mx-auto max-w-6xl px-6">
        <section className="amina-fade-up flex flex-col items-center py-20 text-center sm:py-28">
          <span className="rounded-full border border-amina-violet/30 bg-amina-violet/10 px-3 py-1 text-xs font-medium text-violet-200">
            {t.badge}
          </span>
          <p className="mt-8 text-sm font-semibold uppercase tracking-[0.35em] text-zinc-400">{dict.common.slogan}</p>
          <h1 className="mt-4 max-w-4xl text-4xl font-bold leading-tight tracking-tight text-white sm:text-6xl">
            <span className="amina-gradient-text">{t.title}</span>
          </h1>
          <p className="mt-6 max-w-2xl text-base leading-relaxed text-zinc-300 sm:text-lg">{t.subtitle}</p>
          <div className="mt-10 flex flex-col gap-3 sm:flex-row">
            <Link
              href="/studio/text-to-video"
              className="inline-flex items-center justify-center gap-2 rounded-xl bg-linear-to-r from-amina-violet via-amina-indigo to-amina-blue px-6 py-3 text-sm font-semibold text-white shadow-lg shadow-amina-violet/25 transition-opacity hover:opacity-90"
            >
              {t.ctaPrimary}
              <ArrowRight className="size-4" aria-hidden="true" />
            </Link>
            <Link
              href="/dashboard"
              className="inline-flex items-center justify-center rounded-xl border border-line bg-ink-900/70 px-6 py-3 text-sm font-semibold text-zinc-200 transition-colors hover:border-amina-violet/50 hover:text-white"
            >
              {t.ctaSecondary}
            </Link>
            <a
              href="#roadmap"
              className="inline-flex items-center justify-center rounded-xl px-6 py-3 text-sm font-semibold text-zinc-400 transition-colors hover:text-white"
            >
              {t.ctaRoadmap}
            </a>
          </div>
          <p className="mt-8 flex max-w-2xl items-start gap-2 rounded-xl border border-sky-400/20 bg-sky-400/5 px-4 py-3 text-left text-xs text-sky-100">
            <Info className="mt-0.5 size-4 shrink-0" aria-hidden="true" />
            {t.honesty}
          </p>
        </section>

        <UniversesSection
          wrap={(universe, className, content) => (
            <Link key={universe} href={STUDIO_ROUTE[universe]} className={`group ${className} transition-colors hover:border-amina-violet/50`}>
              {content}
              <span className="mt-5 inline-flex items-center gap-1.5 text-sm font-medium text-amina-blue">
                {t.openUniverse}
                <ArrowRight className="size-4 transition-transform group-hover:translate-x-0.5" aria-hidden="true" />
              </span>
            </Link>
          )}
        />
        <PrinciplesSection />
        <RoadmapSection />
      </main>

      <footer className="mx-auto mt-12 flex max-w-6xl flex-col items-center justify-between gap-2 border-t border-line px-6 py-8 text-xs text-zinc-500 sm:flex-row">
        <span>{t.footer}</span>
        <span>{dict.common.slogan}</span>
      </footer>
    </div>
  );
}
