"use client";

import Link from "next/link";
import { ArrowRight, Download, ShieldAlert } from "lucide-react";
import { useByteFormat } from "@/features/models/useModelManager";
import { INSTALLER_URL, RELEASE, REPORT_URL } from "@/features/site/release";
import { SITE } from "@/features/site/texts";
import { useDocumentTitle } from "@/hooks/useDocumentTitle";
import { format, useI18n } from "@/lib/i18n";

/** Téléchargement de l'installateur : taille, empreinte et avertissements réels. */
export function DownloadView() {
  const { locale } = useI18n();
  const { bytes } = useByteFormat();
  const t = SITE[locale].download;
  useDocumentTitle(SITE[locale].nav.download);
  const heading = "text-lg font-semibold text-white";

  return (
    <div className="mx-auto flex max-w-3xl flex-col gap-10 py-8">
      <header className="amina-fade-up">
        <h1 className="text-3xl font-semibold text-white">{t.title}</h1>
        <p className="mt-1 text-zinc-400">{t.subtitle}</p>
        {RELEASE && INSTALLER_URL ? (
          <>
            <a
              href={INSTALLER_URL}
              download
              className="mt-6 inline-flex items-center gap-2 rounded-xl bg-linear-to-r from-amina-violet via-amina-indigo to-amina-blue px-6 py-3 text-sm font-semibold text-white shadow-lg shadow-amina-violet/25 transition-opacity hover:opacity-90"
            >
              <Download className="size-4" aria-hidden="true" />
              {format(t.button, { size: bytes(RELEASE.size_bytes) })}
            </a>
            <p className="mt-3 text-sm text-zinc-400">
              {format(t.version, {
                version: RELEASE.version,
                date: new Date(`${RELEASE.date}T12:00:00`).toLocaleDateString(locale === "fr" ? "fr-FR" : "en-US", { dateStyle: "long" }),
              })}
            </p>
          </>
        ) : (
          <p className="mt-6 rounded-xl border border-amber-400/30 bg-amber-400/5 px-4 py-3 text-sm text-amber-100">{t.none}</p>
        )}
      </header>

      <section className="flex items-start gap-3 rounded-2xl border border-amber-400/30 bg-amber-400/5 p-5">
        <ShieldAlert className="mt-0.5 size-5 shrink-0 text-amber-200" aria-hidden="true" />
        <div>
          <h2 className="font-semibold text-white">{t.warningTitle}</h2>
          <p className="mt-1 text-sm leading-relaxed text-zinc-300">{t.warning}</p>
        </div>
      </section>

      <section>
        <h2 className={heading}>{t.needsTitle}</h2>
        <div className="mt-3 overflow-x-auto">
          <table className="w-full min-w-xl text-left text-sm">
            <thead className="text-zinc-500">
              <tr>
                {t.needsHeaders.map((header) => (
                  <th key={header} scope="col" className="border-b border-line py-2 pr-4 font-medium">
                    {header}
                  </th>
                ))}
              </tr>
            </thead>
            <tbody className="text-zinc-300">
              {t.needs.map(([use, card, disk]) => (
                <tr key={use}>
                  <th scope="row" className="border-b border-line py-2.5 pr-4 font-medium text-white">
                    {use}
                  </th>
                  <td className="border-b border-line py-2.5 pr-4">{card}</td>
                  <td className="border-b border-line py-2.5 whitespace-nowrap">{disk}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
        <p className="mt-3 text-sm text-zinc-400">{t.memory}</p>
        <p className="mt-2 text-sm text-zinc-400">
          {t.tested}
          {REPORT_URL ? (
            <>
              {" "}
              <a href={REPORT_URL} className="text-amina-blue hover:underline">
                {t.report}
              </a>
            </>
          ) : null}
        </p>
      </section>

      <section>
        <h2 className={heading}>{t.contentsTitle}</h2>
        <ul className="mt-3 flex list-disc flex-col gap-2 pl-5 text-sm leading-relaxed text-zinc-300 marker:text-zinc-600">
          {t.contents.map((item) => (
            <li key={item}>{item}</li>
          ))}
        </ul>
      </section>

      {RELEASE ? (
        <section>
          <h2 className={heading}>{t.checkTitle}</h2>
          <p className="mt-3 text-sm text-zinc-300">{t.check}</p>
          <pre className="mt-3 overflow-x-auto rounded-lg border border-line bg-ink-950 px-3 py-2 font-mono text-xs text-zinc-200">{`Get-FileHash "$HOME\\Downloads\\${RELEASE.file}"`}</pre>
          <p className="mt-2 break-all rounded-lg border border-line bg-ink-950 px-3 py-2 font-mono text-xs text-zinc-200">{RELEASE.sha256.toUpperCase()}</p>
        </section>
      ) : null}

      <Link href="/guide/" className="inline-flex items-center gap-1.5 text-sm font-medium text-amina-blue hover:underline">
        {t.next}
        <ArrowRight className="size-4" aria-hidden="true" />
      </Link>
    </div>
  );
}
