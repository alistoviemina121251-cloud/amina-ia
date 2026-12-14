"use client";

import { GUIDE } from "@/features/guide/texts";
import { useDocumentTitle } from "@/hooks/useDocumentTitle";
import { useI18n } from "@/lib/i18n";

/** Guide d'utilisation, commun à l'application et au site public. */
export function GuideView() {
  const guide = GUIDE[useI18n().locale];
  useDocumentTitle(guide.title);

  return (
    <div className="mx-auto flex max-w-3xl flex-col gap-8">
      <header className="amina-fade-up">
        <h1 className="text-2xl font-semibold text-white sm:text-3xl">{guide.title}</h1>
        <p className="mt-1 text-sm text-zinc-400">{guide.subtitle}</p>
      </header>

      <nav aria-label={guide.contents} className="rounded-2xl border border-line bg-ink-900/70 p-5">
        <ul className="grid gap-2 text-sm sm:grid-cols-2">
          {guide.sections.map((section) => (
            <li key={section.id}>
              <a href={`#${section.id}`} className="text-zinc-300 hover:text-white hover:underline">
                {section.title}
              </a>
            </li>
          ))}
        </ul>
      </nav>

      {guide.sections.map((section) => (
        <section key={section.id} id={section.id} className="scroll-mt-24">
          <h2 className="text-lg font-semibold text-white">{section.title}</h2>
          <div className="mt-3 flex flex-col gap-3 text-sm leading-relaxed text-zinc-300">
            {section.text?.map((paragraph) => (
              <p key={paragraph}>{paragraph}</p>
            ))}
            {section.steps ? (
              <ol className="flex list-decimal flex-col gap-2 pl-5 marker:text-zinc-500">
                {section.steps.map((step) => (
                  <li key={step} className="pl-1">
                    {step}
                  </li>
                ))}
              </ol>
            ) : null}
            {section.answers ? (
              <dl className="flex flex-col gap-4">
                {section.answers.map(([question, answer]) => (
                  <div key={question}>
                    <dt className="font-medium text-white">{question}</dt>
                    <dd className="mt-0.5">{answer}</dd>
                  </div>
                ))}
              </dl>
            ) : null}
          </div>
        </section>
      ))}
    </div>
  );
}
