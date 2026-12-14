"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";
import { LanguageSwitcher } from "@/components/LanguageSwitcher";
import { Logo } from "@/components/Logo";
import { SOURCE_URL } from "@/features/site/release";
import { SITE } from "@/features/site/texts";
import { useI18n } from "@/lib/i18n";

const PAGES = [
  { key: "home", href: "/" },
  { key: "download", href: "/download/" },
  { key: "guide", href: "/guide/" },
] as const;

/** En-tête et pied de page du site public. */
export function SiteShell({ children }: { children: React.ReactNode }) {
  const { dict, locale } = useI18n();
  const t = SITE[locale];
  const pathname = usePathname();
  const linkClass = "rounded-lg px-3 py-2 text-sm text-zinc-300 hover:bg-white/5 hover:text-white aria-[current=page]:text-white";

  return (
    <div className="amina-glow flex min-h-screen flex-col">
      <header className="mx-auto flex w-full max-w-6xl flex-wrap items-center justify-between gap-x-4 gap-y-2 px-6 py-5">
        <Logo />
        <div className="flex flex-wrap items-center gap-1">
          <nav aria-label={dict.nav.mainNavigation} className="flex flex-wrap">
            {PAGES.map(({ key, href }) => (
              <Link key={key} href={href} aria-current={pathname === href ? "page" : undefined} className={linkClass}>
                {t.nav[key]}
              </Link>
            ))}
            {SOURCE_URL ? (
              <a href={SOURCE_URL} className={linkClass}>
                {t.nav.source}
              </a>
            ) : null}
          </nav>
          <LanguageSwitcher />
        </div>
      </header>
      <main className="mx-auto w-full max-w-6xl flex-1 px-6">{children}</main>
      <footer className="mx-auto mt-16 flex w-full max-w-6xl flex-col justify-between gap-2 border-t border-line px-6 py-8 text-xs text-zinc-500 sm:flex-row">
        <span>{t.footer.license}</span>
        <span>{t.footer.privacy}</span>
      </footer>
    </div>
  );
}
