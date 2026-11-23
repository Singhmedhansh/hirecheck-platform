import Link from "next/link";

/** The mark: an H whose crossbar is a ring, a seal set between two sides. Uses currentColor. */
export function LogoMark({ className = "size-7" }: { className?: string }) {
  return (
    <svg viewBox="0 0 28 28" fill="none" className={className} aria-hidden>
      <path d="M5 4v20M23 4v20" stroke="currentColor" strokeWidth="3.2" />
      <path d="M5 14h4.2M18.8 14H23" stroke="currentColor" strokeWidth="2.6" />
      <circle cx="14" cy="14" r="4.6" stroke="currentColor" strokeWidth="2.6" />
    </svg>
  );
}

export function Logo({ href = "/", className = "" }: { href?: string; className?: string }) {
  return (
    <Link href={href} aria-label="HireCheck home" className={`flex items-center gap-2 text-ink ${className}`}>
      <LogoMark className="size-7 text-accent" />
      <span className="text-[19px] leading-none font-semibold tracking-[-0.04em]">HireCheck</span>
    </Link>
  );
}
