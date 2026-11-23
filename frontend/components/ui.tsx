"use client";

import { AlertTriangle, CheckCircle2, Info, Loader2, X, XCircle } from "lucide-react";
import { forwardRef, useState, type ButtonHTMLAttributes, type InputHTMLAttributes, type ReactNode, type SelectHTMLAttributes, type TextareaHTMLAttributes } from "react";
import { cn, toneClass, type Tone } from "@/lib/utils";

// ---------- Button ----------
type BtnProps = ButtonHTMLAttributes<HTMLButtonElement> & { variant?: "primary" | "secondary" | "ghost" | "danger"; size?: "sm" | "md"; loading?: boolean };
export function Button({ variant = "primary", size = "md", loading, className, children, disabled, ...p }: BtnProps) {
  const base = "inline-flex items-center justify-center gap-2 rounded-lg font-medium transition-colors disabled:cursor-not-allowed disabled:opacity-55 whitespace-nowrap";
  const sizes = { sm: "h-8 px-3 text-[13px]", md: "h-10 px-4 text-sm" };
  const variants = {
    primary: "bg-ink text-white hover:bg-[#1b2c45]",
    secondary: "border border-line-strong bg-surface text-ink hover:bg-neutral-soft",
    ghost: "text-steel hover:bg-neutral-soft hover:text-ink",
    danger: "bg-risk text-white hover:bg-[#9a1d13]",
  };
  return (
    <button {...p} disabled={disabled || loading} className={cn(base, sizes[size], variants[variant], className)}>
      {loading && <Loader2 className="size-4 animate-spin" aria-hidden />}
      {children}
    </button>
  );
}

// ---------- Surfaces ----------
export function Card({ className, children, as: Tag = "section" }: { className?: string; children: ReactNode; as?: "section" | "div" | "article" }) {
  return <Tag className={cn("rounded-xl border border-line bg-surface p-5 sm:p-6", className)}>{children}</Tag>;
}

export function PageHeader({ title, desc, action }: { title: string; desc?: string; action?: ReactNode }) {
  return (
    <header className="mb-6 flex flex-wrap items-end justify-between gap-3">
      <div className="min-w-0">
        <h1 className="text-[26px] leading-tight font-semibold sm:text-[30px]">{title}</h1>
        {desc && <p className="mt-1 max-w-2xl text-[15px] text-steel">{desc}</p>}
      </div>
      {action}
    </header>
  );
}

export function SectionTitle({ children, hint }: { children: ReactNode; hint?: string }) {
  return (
    <div className="mb-3">
      <h2 className="text-[17px] font-semibold">{children}</h2>
      {hint && <p className="mt-0.5 text-[13.5px] text-steel">{hint}</p>}
    </div>
  );
}

// ---------- Badge ----------
export function Badge({ tone = "neutral", children, className, title }: { tone?: Tone; children: ReactNode; className?: string; title?: string }) {
  return (
    <span title={title} className={cn("inline-flex items-center gap-1 rounded-md px-2 py-0.5 text-[12px] font-medium whitespace-nowrap", toneClass[tone], className)}>
      {children}
    </span>
  );
}

// ---------- Form controls ----------
const control = "w-full min-w-0 max-w-full rounded-lg border border-line-strong bg-surface px-3 text-[15px] text-ink placeholder:text-[#8a97a8] transition-colors hover:border-[#9aa8b8] focus:border-blue focus:outline-none disabled:bg-neutral-soft";

export const Input = forwardRef<HTMLInputElement, InputHTMLAttributes<HTMLInputElement>>(function Input({ className, ...p }, ref) {
  return <input ref={ref} {...p} className={cn(control, "h-10", className)} />;
});
export const Textarea = forwardRef<HTMLTextAreaElement, TextareaHTMLAttributes<HTMLTextAreaElement>>(function Textarea({ className, ...p }, ref) {
  return <textarea ref={ref} {...p} className={cn(control, "min-h-24 py-2 leading-relaxed", className)} />;
});
export const Select = forwardRef<HTMLSelectElement, SelectHTMLAttributes<HTMLSelectElement>>(function Select({ className, children, ...p }, ref) {
  return (
    <select ref={ref} {...p} className={cn(control, "h-10 pr-8", className)}>
      {children}
    </select>
  );
});

export function Field({ label, hint, error, children, className }: { label: string; hint?: string; error?: string; children: ReactNode; className?: string }) {
  return (
    <label className={cn("block min-w-0", className)}>
      <span className="mb-1.5 block text-[13.5px] font-medium">{label}</span>
      {children}
      {hint && !error && <span className="mt-1 block text-[12.5px] text-steel">{hint}</span>}
      {error && (
        <span role="alert" className="mt-1 block text-[12.5px] font-medium text-risk">
          {error}
        </span>
      )}
    </label>
  );
}

/** Comma-separated list editor backed by a plain string, for short tag lists. */
export function ListInput({ value, onChange, placeholder }: { value: string[]; onChange: (v: string[]) => void; placeholder?: string }) {
  const [text, setText] = useState(value.join(", "));
  return (
    <Input
      value={text}
      placeholder={placeholder}
      onChange={(e) => {
        setText(e.target.value);
        onChange(e.target.value.split(",").map((s) => s.trim()).filter(Boolean));
      }}
    />
  );
}

export function Checkbox({ checked, onChange, label, disabled }: { checked: boolean; onChange: (v: boolean) => void; label: ReactNode; disabled?: boolean }) {
  return (
    <label className={cn("flex cursor-pointer items-start gap-2.5 text-[14.5px]", disabled && "cursor-not-allowed opacity-60")}>
      <input type="checkbox" checked={checked} disabled={disabled} onChange={(e) => onChange(e.target.checked)} className="mt-0.5 size-4 shrink-0 accent-[#0f766e]" />
      <span>{label}</span>
    </label>
  );
}

// ---------- Feedback ----------
export function Spinner({ label = "Loading" }: { label?: string }) {
  return (
    <div role="status" className="flex items-center gap-2 text-sm text-steel">
      <Loader2 className="size-4 animate-spin" aria-hidden /> {label}…
    </div>
  );
}

export function Skeleton({ className }: { className?: string }) {
  return <div aria-hidden className={cn("skeleton rounded-lg", className)} />;
}

export function LoadingBlock({ rows = 3 }: { rows?: number }) {
  return (
    <div role="status" aria-label="Loading" className="space-y-3">
      {Array.from({ length: rows }).map((_, i) => (
        <Skeleton key={i} className="h-16" />
      ))}
    </div>
  );
}

export function EmptyState({ title, body, action, icon }: { title: string; body?: string; action?: ReactNode; icon?: ReactNode }) {
  return (
    <div className="rounded-xl border border-dashed border-line-strong bg-surface/60 px-6 py-10 text-center">
      {icon && <div className="mx-auto mb-3 grid size-10 place-items-center rounded-full bg-neutral-soft text-steel">{icon}</div>}
      <p className="text-[16px] font-semibold">{title}</p>
      {body && <p className="mx-auto mt-1 max-w-md text-[14.5px] text-steel">{body}</p>}
      {action && <div className="mt-4 flex justify-center">{action}</div>}
    </div>
  );
}

export function ErrorState({ message, onRetry }: { message: string; onRetry?: () => void }) {
  return (
    <div role="alert" className="rounded-xl border border-risk/30 bg-risk-soft/60 p-5">
      <p className="flex items-center gap-2 font-semibold text-risk">
        <XCircle className="size-4" aria-hidden /> Something went wrong
      </p>
      <p className="mt-1 text-[14.5px]">{message}</p>
      {onRetry && (
        <Button variant="secondary" size="sm" className="mt-3" onClick={onRetry}>
          Try again
        </Button>
      )}
    </div>
  );
}

const noticeStyles: Record<string, { box: string; icon: ReactNode }> = {
  info: { box: "border-blue/25 bg-blue-soft/60", icon: <Info className="size-4 text-blue" aria-hidden /> },
  warn: { box: "border-warn/30 bg-warn-soft/70", icon: <AlertTriangle className="size-4 text-warn" aria-hidden /> },
  error: { box: "border-risk/30 bg-risk-soft/70", icon: <XCircle className="size-4 text-risk" aria-hidden /> },
  success: { box: "border-good/30 bg-good-soft/70", icon: <CheckCircle2 className="size-4 text-good" aria-hidden /> },
};
export function Notice({ kind = "info", title, children, onClose }: { kind?: "info" | "warn" | "error" | "success"; title?: string; children?: ReactNode; onClose?: () => void }) {
  const s = noticeStyles[kind];
  return (
    <div role={kind === "error" ? "alert" : "status"} className={cn("flex gap-3 rounded-lg border p-3.5 text-[14.5px]", s.box)}>
      <span className="mt-0.5 shrink-0">{s.icon}</span>
      <div className="min-w-0 flex-1">
        {title && <p className="font-semibold">{title}</p>}
        {children && <div className={cn(title && "mt-0.5", "text-ink/90")}>{children}</div>}
      </div>
      {onClose && (
        <button aria-label="Dismiss" onClick={onClose} className="shrink-0 text-steel hover:text-ink">
          <X className="size-4" />
        </button>
      )}
    </div>
  );
}

export function Tabs<T extends string>({ tabs, value, onChange }: { tabs: { id: T; label: string }[]; value: T; onChange: (v: T) => void }) {
  return (
    <div role="tablist" className="flex gap-1 overflow-x-auto rounded-lg bg-neutral-soft p-1">
      {tabs.map((t) => (
        <button
          key={t.id}
          role="tab"
          aria-selected={value === t.id}
          onClick={() => onChange(t.id)}
          className={cn("h-8 shrink-0 rounded-md px-3.5 text-[13.5px] font-medium transition-colors", value === t.id ? "bg-surface text-ink shadow-[0_1px_2px_rgba(15,27,45,0.12)]" : "text-steel hover:text-ink")}
        >
          {t.label}
        </button>
      ))}
    </div>
  );
}

export function Meter({ value, max = 100, tone = "good", label }: { value: number; max?: number; tone?: Tone; label?: string }) {
  const pct = Math.max(0, Math.min(100, (value / max) * 100));
  const fill: Record<Tone, string> = { good: "bg-good", warn: "bg-warn", orange: "bg-orange", risk: "bg-risk", neutral: "bg-steel", blue: "bg-blue" };
  return (
    <div role="meter" aria-label={label} aria-valuenow={Math.round(value)} aria-valuemin={0} aria-valuemax={max} className="h-2 w-full overflow-hidden rounded-full bg-neutral-soft">
      <div className={cn("h-full rounded-full transition-[width] duration-500", fill[tone])} style={{ width: `${pct}%` }} />
    </div>
  );
}

export function ConfirmButton({ label, confirmLabel = "Confirm", onConfirm, variant = "danger", loading }: { label: string; confirmLabel?: string; onConfirm: () => void; variant?: "danger" | "secondary"; loading?: boolean }) {
  const [armed, setArmed] = useState(false);
  if (!armed) return <Button variant="secondary" size="sm" onClick={() => setArmed(true)}>{label}</Button>;
  return (
    <span className="inline-flex items-center gap-2">
      <Button variant={variant} size="sm" loading={loading} onClick={() => { onConfirm(); setArmed(false); }}>{confirmLabel}</Button>
      <Button variant="ghost" size="sm" onClick={() => setArmed(false)}>Cancel</Button>
    </span>
  );
}
