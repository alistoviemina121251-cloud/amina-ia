"use client";

import Link from "next/link";
import { CircleDashed, Download, Info } from "lucide-react";
import { PrinciplesSection, UniversesSection } from "@/features/landing/sections";
import { BASE_PATH } from "@/features/site/release";
import { SITE } from "@/features/site/texts";
import { useI18n } from "@/lib/i18n";

const GALLERY = ["forest", "city", "snow", "planet"] as const;

/** Accueil du site public. Le studio lui-même tourne dans l'application installée, pas sur ce site. */
export function SiteHomeView() {
  const { dict, locale } = useI18n();
  const t = SITE[locale].home;

  return (
    <>
      <section className="amina-fade-up flex flex-col items-center py-16 text-center sm:py-24">
        <span className="rounded-full border border-amina-violet/30 bg-amina-violet/10 px-3 py-1 text-xs font-medium text-violet-200">{t.badge}</span>
        <p className="mt-8 text-sm font-semibold uppercase tracking-[0.35em] text-zinc-400">{dict.common.slogan}</p>
        <h1 className="mt-4 max-w-4xl text-4xl font-bold leading-tight tracking-tight text-white sm:text-6xl">
          <span className="amina-gradient-text">{dict.landing.title}</span>
        </h1>
        <p className="mt-6 max-w-2xl text-base leading-relaxed text-zinc-300 sm:text-lg">{dict.landing.subtitle}</p>
        <div className="mt-10 flex flex-col gap-3 sm:flex-row">
          <Link
            href="/download/"
            className="inline-flex items-center justify-center gap-2 rounded-xl bg-linear-to-r from-amina-violet via-amina-indigo to-amina-blue px-6 py-3 text-sm font-semibold text-white shadow-lg shadow-amina-violet/25 transition-opacity hover:opacity-90"
          >
            <Download className="size-4" aria-hidden="true" />
            {t.download}
          </Link>
          <Link
            href="/guide/"
            className="inline-flex items-center justify-center rounded-xl border border-line bg-ink-900/70 px-6 py-3 text-sm font-semibold text-zinc-200 transition-colors hover:border-amina-violet/50 hover:text-white"
          >
            {t.guide}
          </Link>
        </div>
        <p className="mt-8 flex max-w-2xl items-start gap-2 rounded-xl border border-sky-400/20 bg-sky-400/5 px-4 py-3 text-left text-sm text-sky-100">
          <Info className="mt-0.5 size-4 shrink-0" aria-hidden="true" />
          {t.honesty}
        </p>
      </section>

      <section className="py-12">
        <h2 className="text-2xl font-semibold text-white">{t.featuresTitle}</h2>
        <dl className="mt-6 grid gap-x-10 gap-y-6 sm:grid-cols-2">
          {t.features.map(([title, text]) => (
            <div key={title} className="border-l-2 border-amina-violet/40 pl-4">
              <dt className="font-semibold text-white">{title}</dt>
              <dd className="mt-1 text-sm leading-relaxed text-zinc-400">{text}</dd>
            </div>
          ))}
        </dl>
      </section>

      <UniversesSection
        wrap={(universe, className, content) => (
          <div key={universe} className={className}>
            {content}
          </div>
        )}
      />

      <section className="py-12">
        <h2 className="text-2xl font-semibold text-white">{t.galleryTitle}</h2>
        <p className="mt-1 text-sm text-zinc-400">{t.galleryHint}</p>
        <ul className="mt-6 grid grid-cols-2 gap-4 lg:grid-cols-4">
          {GALLERY.map((name) => (
            <li key={name}>
              {/* eslint-disable-next-line @next/next/no-img-element -- site statique : aucune optimisation à la demande */}
              <img src={`${BASE_PATH}/3d/set-${name}.webp`} alt="" loading="lazy" className="aspect-video w-full rounded-xl border border-line object-cover" />
              <p className="mt-2 text-sm text-zinc-300">{t.gallery[name]}</p>
            </li>
          ))}
        </ul>
      </section>

      <PrinciplesSection />

      <section className="py-12">
        <h2 className="text-2xl font-semibold text-white">{t.limitsTitle}</h2>
        <ul className="mt-4 flex flex-col gap-2 text-sm text-zinc-400">
          {Object.values(dict.about.notYetItems).map((item) => (
            <li key={item} className="flex items-start gap-2">
              <CircleDashed className="mt-0.5 size-4 shrink-0 text-zinc-500" aria-hidden="true" />
              {item}
            </li>
          ))}
        </ul>
      </section>
    </>
  );
}
