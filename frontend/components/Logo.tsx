import Link from "next/link";

export function Logo({ withSlogan = false, slogan }: { withSlogan?: boolean; slogan?: string }) {
  return (
    <Link href="/" className="group flex items-center gap-3" aria-label="AMINA IA">
      <span className="relative grid size-9 place-items-center rounded-xl bg-linear-to-br from-amina-violet via-amina-indigo to-amina-blue shadow-lg shadow-amina-violet/25">
        <svg viewBox="0 0 24 24" className="size-5 text-white" fill="none" aria-hidden="true">
          <path d="M12 3 4.5 20h3.2l1.6-3.8h5.4l1.6 3.8h3.2L12 3Zm-1.6 10.4L12 9.3l1.6 4.1h-3.2Z" fill="currentColor" />
        </svg>
      </span>
      <span className="flex flex-col leading-tight">
        <span className="text-base font-semibold tracking-wide text-white">
          AMINA <span className="amina-gradient-text">IA</span>
        </span>
        {withSlogan && slogan ? <span className="text-xs text-zinc-400">{slogan}</span> : null}
      </span>
    </Link>
  );
}
