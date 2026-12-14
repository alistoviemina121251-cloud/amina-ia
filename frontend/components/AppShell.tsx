"use client";

import { useState } from "react";
import Link from "next/link";
import { usePathname } from "next/navigation";
import { Menu, X } from "lucide-react";
import { BackendStatus } from "@/components/BackendStatus";
import { LanguageSwitcher } from "@/components/LanguageSwitcher";
import { Logo } from "@/components/Logo";
import { GenerationBadge } from "@/features/generation/GenerationBadge";
import { format, useI18n } from "@/lib/i18n";
import { NAVIGATION, type NavItem } from "@/lib/navigation";

function NavEntry({ item, active, onNavigate }: { item: NavItem; active: boolean; onNavigate?: () => void }) {
  const { dict } = useI18n();
  const Icon = item.icon;
  const phase = item.phase === "later" ? dict.common.later : item.phase ? format(dict.common.phase, { n: item.phase }) : null;

  return (
    <Link
      href={item.href}
      onClick={onNavigate}
      aria-current={active ? "page" : undefined}
      className={`flex items-center gap-3 rounded-lg px-3 py-2 text-sm transition-colors ${
        active
          ? "bg-amina-violet/15 text-white ring-1 ring-amina-violet/30"
          : phase
            ? "text-zinc-500 hover:bg-white/5 hover:text-zinc-300"
            : "text-zinc-300 hover:bg-white/5 hover:text-white"
      }`}
    >
      <Icon className="size-4 shrink-0" aria-hidden="true" />
      <span className="truncate">{dict.nav[item.key]}</span>
      {phase ? (
        <span
          className="ml-auto shrink-0 rounded-md border border-line px-1.5 py-0.5 text-[10px] font-medium uppercase tracking-wide text-zinc-500"
          aria-label={format(dict.nav.upcomingHint, { phase })}
        >
          {phase}
        </span>
      ) : null}
    </Link>
  );
}

function NavigationList({ pathname, onNavigate }: { pathname: string; onNavigate?: () => void }) {
  const { dict } = useI18n();
  return (
    <nav className="flex flex-col gap-6" aria-label={dict.nav.mainNavigation}>
      {NAVIGATION.map((section, index) => (
        <div key={section.key ?? index} className="flex flex-col gap-1">
          {section.key ? (
            <p className="px-3 pb-1 text-[11px] font-semibold uppercase tracking-widest text-zinc-500">{dict.nav[section.key]}</p>
          ) : null}
          {section.items.map((item) => (
            <NavEntry key={item.key} item={item} active={pathname === item.href} onNavigate={onNavigate} />
          ))}
        </div>
      ))}
    </nav>
  );
}

export function AppShell({ children }: { children: React.ReactNode }) {
  const pathname = usePathname();
  const { dict } = useI18n();
  const [menuOpen, setMenuOpen] = useState(false);

  return (
    <div className="flex min-h-screen bg-ink-950">
      <aside className="sticky top-0 hidden h-screen w-64 shrink-0 flex-col border-r border-line bg-ink-900/60 px-3 py-5 lg:flex">
        <div className="px-2">
          <Logo withSlogan slogan={dict.common.slogan} />
        </div>
        <div className="mt-8 flex-1 overflow-y-auto">
          <NavigationList pathname={pathname} />
        </div>
      </aside>

      {menuOpen ? (
        <div className="fixed inset-0 z-30 lg:hidden" role="dialog" aria-modal="true" aria-label={dict.nav.mainNavigation}>
          <button
            type="button"
            className="absolute inset-0 bg-black/60"
            aria-label={dict.nav.closeMenu}
            onClick={() => setMenuOpen(false)}
          />
          <div className="relative flex h-full w-72 max-w-[85vw] flex-col overflow-y-auto border-r border-line bg-ink-900 px-3 py-5">
            <div className="mb-6 flex items-center justify-between px-2">
              <Logo />
              <button
                type="button"
                onClick={() => setMenuOpen(false)}
                aria-label={dict.nav.closeMenu}
                className="rounded-lg p-2 text-zinc-400 hover:bg-white/5 hover:text-white"
              >
                <X className="size-5" aria-hidden="true" />
              </button>
            </div>
            <NavigationList pathname={pathname} onNavigate={() => setMenuOpen(false)} />
          </div>
        </div>
      ) : null}

      <div className="flex min-w-0 flex-1 flex-col">
        <header className="sticky top-0 z-20 flex items-center justify-between gap-3 border-b border-line bg-ink-950/80 px-4 py-3 backdrop-blur sm:px-8">
          <div className="flex items-center gap-2 lg:hidden">
            <button
              type="button"
              onClick={() => setMenuOpen(true)}
              aria-label={dict.nav.openMenu}
              aria-expanded={menuOpen}
              className="rounded-lg p-2 text-zinc-300 hover:bg-white/5 hover:text-white"
            >
              <Menu className="size-5" aria-hidden="true" />
            </button>
            <Logo />
          </div>
          <div className="hidden lg:block" />
          <div className="flex items-center gap-2">
            <GenerationBadge />
            <div className="hidden sm:block">
              <BackendStatus />
            </div>
            <LanguageSwitcher />
          </div>
        </header>
        <main className="amina-glow flex-1 px-4 py-8 sm:px-8">{children}</main>
      </div>
    </div>
  );
}
