"use client";
import clsx from "clsx";
import { X, Loader2 } from "lucide-react";
import { useEffect, type ButtonHTMLAttributes, type ReactNode } from "react";
import { STATUS_LABEL } from "@/lib/format";

type BtnVariant = "primary" | "secondary" | "ghost" | "danger" | "subtle";

export function Button({
  variant = "secondary",
  size = "md",
  loading,
  icon,
  className,
  children,
  ...rest
}: ButtonHTMLAttributes<HTMLButtonElement> & {
  variant?: BtnVariant;
  size?: "sm" | "md" | "lg" | "icon";
  loading?: boolean;
  icon?: ReactNode;
}) {
  return (
    <button
      {...rest}
      disabled={rest.disabled || loading}
      className={clsx(
        "inline-flex items-center justify-center gap-1.5 rounded-lg font-medium whitespace-nowrap select-none",
        "transition-colors duration-100 disabled:opacity-45 disabled:cursor-not-allowed cursor-pointer",
        "focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-ember-500",
        size === "sm" && "h-7 px-2.5 text-[12.5px]",
        size === "md" && "h-8.5 px-3.5 text-[13px]",
        size === "lg" && "h-11 px-5 text-[14.5px]",
        size === "icon" && "h-8 w-8 text-[13px]",
        variant === "primary" && "bg-ember-500 text-white hover:bg-ember-400 active:bg-ember-600",
        variant === "secondary" && "bg-ink-800 text-ink-100 border border-ink-700 hover:bg-ink-750 hover:border-ink-600",
        variant === "ghost" && "text-ink-300 hover:text-ink-100 hover:bg-ink-800",
        variant === "subtle" && "bg-ink-850 text-ink-200 hover:bg-ink-800",
        variant === "danger" && "bg-bad/12 text-bad border border-bad/30 hover:bg-bad/20",
        className,
      )}
    >
      {loading ? <Loader2 className="h-3.5 w-3.5 animate-spin" /> : icon}
      {children}
    </button>
  );
}

export function Card({ className, children, ...rest }: React.HTMLAttributes<HTMLDivElement>) {
  return (
    <div {...rest} className={clsx("rounded-[var(--radius-card)] border border-ink-800 bg-ink-900", className)}>
      {children}
    </div>
  );
}

export function SectionTitle({ children, action, className }: { children: ReactNode; action?: ReactNode; className?: string }) {
  return (
    <div className={clsx("flex items-center justify-between gap-3 mb-3", className)}>
      <h2 className="text-[13px] font-semibold uppercase tracking-[0.06em] text-ink-400">{children}</h2>
      {action}
    </div>
  );
}

export function Badge({
  children,
  tone = "neutral",
  className,
}: {
  children: ReactNode;
  tone?: "neutral" | "ember" | "ok" | "warn" | "bad" | "info";
  className?: string;
}) {
  return (
    <span
      className={clsx(
        "inline-flex items-center gap-1 rounded-md px-1.5 py-0.5 text-[11.5px] font-medium leading-none whitespace-nowrap",
        tone === "neutral" && "bg-ink-800 text-ink-300",
        tone === "ember" && "bg-ember-500/14 text-ember-300",
        tone === "ok" && "bg-ok/12 text-ok",
        tone === "warn" && "bg-warn/12 text-warn",
        tone === "bad" && "bg-bad/12 text-bad",
        tone === "info" && "bg-info/12 text-info",
        className,
      )}
    >
      {children}
    </span>
  );
}

export function StatusBadge({ status }: { status: string }) {
  const tone =
    status === "completed" || status === "ready" ? "ok"
    : status === "failed" ? "bad"
    : status === "cancelled" ? "neutral"
    : status === "queued" ? "neutral"
    : "ember";
  const active = !["completed", "ready", "failed", "cancelled", "queued", "draft"].includes(status);
  return (
    <Badge tone={tone}>
      {active && <span className="h-1.5 w-1.5 rounded-full bg-current animate-pulse" />}
      {STATUS_LABEL[status] ?? status}
    </Badge>
  );
}

export function Progress({ value, indeterminate, className, tone = "ember" }: { value: number; indeterminate?: boolean; className?: string; tone?: "ember" | "ok" | "bad" }) {
  return (
    <div className={clsx("relative h-1.5 w-full overflow-hidden rounded-full bg-ink-800", className)}>
      {indeterminate ? (
        <div className="absolute inset-y-0 w-1/3 rounded-full bg-ember-500/70 animate-indeterminate" />
      ) : (
        <div
          className={clsx(
            "h-full rounded-full transition-[width] duration-500 ease-out",
            tone === "ember" && "bg-ember-500",
            tone === "ok" && "bg-ok",
            tone === "bad" && "bg-bad",
          )}
          style={{ width: `${Math.max(0, Math.min(100, value * 100))}%` }}
        />
      )}
    </div>
  );
}

export function Spinner({ className }: { className?: string }) {
  return <Loader2 className={clsx("animate-spin text-ink-400", className ?? "h-4 w-4")} />;
}

export function ScoreRing({ score, size = 40 }: { score: number; size?: number }) {
  const r = (size - 5) / 2;
  const c = 2 * Math.PI * r;
  const pct = Math.max(0, Math.min(100, score)) / 100;
  const color = score >= 75 ? "var(--color-ok)" : score >= 55 ? "var(--color-ember-500)" : "var(--color-ink-400)";
  return (
    <div className="relative shrink-0" style={{ width: size, height: size }} title={`Internal ranking score ${score}/100`}>
      <svg width={size} height={size} className="-rotate-90">
        <circle cx={size / 2} cy={size / 2} r={r} stroke="var(--color-ink-750)" strokeWidth="3" fill="none" />
        <circle
          cx={size / 2} cy={size / 2} r={r} stroke={color} strokeWidth="3" fill="none"
          strokeDasharray={c} strokeDashoffset={c * (1 - pct)} strokeLinecap="round"
        />
      </svg>
      <span className="num absolute inset-0 flex items-center justify-center text-[12.5px] font-semibold">
        {Math.round(score)}
      </span>
    </div>
  );
}

export function Toggle({ checked, onChange, label, hint, disabled }: { checked: boolean; onChange: (v: boolean) => void; label?: ReactNode; hint?: ReactNode; disabled?: boolean }) {
  return (
    <label className={clsx("flex items-start gap-3 select-none", disabled ? "opacity-50" : "cursor-pointer")}>
      <button
        type="button"
        role="switch"
        aria-checked={checked}
        disabled={disabled}
        onClick={() => onChange(!checked)}
        className={clsx(
          "relative mt-0.5 h-5 w-9 shrink-0 rounded-full transition-colors",
          checked ? "bg-ember-500" : "bg-ink-700",
        )}
      >
        <span className={clsx("absolute left-0 top-0.5 h-4 w-4 rounded-full bg-white transition-transform", checked ? "translate-x-4.5" : "translate-x-0.5")} />
      </button>
      {(label || hint) && (
        <span className="min-w-0">
          {label && <span className="block text-[13.5px] text-ink-100">{label}</span>}
          {hint && <span className="block text-[12.5px] text-ink-400 mt-0.5">{hint}</span>}
        </span>
      )}
    </label>
  );
}

export function Label({ children, hint, className }: { children: ReactNode; hint?: ReactNode; className?: string }) {
  return (
    <div className={clsx("mb-1.5 flex items-baseline justify-between gap-2", className)}>
      <span className="text-[12.5px] font-medium text-ink-300">{children}</span>
      {hint && <span className="text-[11.5px] text-ink-500">{hint}</span>}
    </div>
  );
}

export function Segmented<T extends string>({
  value,
  options,
  onChange,
  size = "md",
  className,
}: {
  value: T;
  options: { value: T; label: ReactNode; title?: string }[];
  onChange: (v: T) => void;
  size?: "sm" | "md";
  className?: string;
}) {
  return (
    <div className={clsx("inline-flex rounded-lg border border-ink-700 bg-ink-925 p-0.5", className)}>
      {options.map((o) => (
        <button
          key={o.value}
          type="button"
          title={o.title}
          onClick={() => onChange(o.value)}
          className={clsx(
            "rounded-md font-medium transition-colors cursor-pointer whitespace-nowrap",
            size === "sm" ? "px-2 py-1 text-[12px]" : "px-3 py-1.5 text-[12.5px]",
            value === o.value ? "bg-ink-750 text-ink-50 shadow-sm" : "text-ink-400 hover:text-ink-200",
          )}
        >
          {o.label}
        </button>
      ))}
    </div>
  );
}

export function Chip({ active, onClick, children, className }: { active?: boolean; onClick?: () => void; children: ReactNode; className?: string }) {
  return (
    <button
      type="button"
      onClick={onClick}
      className={clsx(
        "rounded-full border px-3 py-1 text-[12.5px] transition-colors cursor-pointer",
        active ? "border-ember-500/60 bg-ember-500/12 text-ember-300" : "border-ink-700 text-ink-300 hover:border-ink-600 hover:text-ink-100",
        className,
      )}
    >
      {children}
    </button>
  );
}

export function Modal({
  open,
  onClose,
  title,
  children,
  footer,
  width = 520,
}: {
  open: boolean;
  onClose: () => void;
  title?: ReactNode;
  children: ReactNode;
  footer?: ReactNode;
  width?: number;
}) {
  useEffect(() => {
    if (!open) return;
    const h = (e: KeyboardEvent) => e.key === "Escape" && onClose();
    window.addEventListener("keydown", h);
    return () => window.removeEventListener("keydown", h);
  }, [open, onClose]);
  if (!open) return null;
  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center p-4">
      <div className="absolute inset-0 bg-black/65" onClick={onClose} />
      <div
        className="relative animate-in w-full max-h-[90vh] overflow-hidden flex flex-col rounded-xl border border-ink-700 bg-ink-900 shadow-2xl"
        style={{ maxWidth: width }}
      >
        {title && (
          <div className="flex items-center justify-between border-b border-ink-800 px-5 py-3.5">
            <h3 className="text-[15px] font-semibold">{title}</h3>
            <button onClick={onClose} className="text-ink-400 hover:text-ink-100 cursor-pointer" aria-label="Close">
              <X className="h-4 w-4" />
            </button>
          </div>
        )}
        <div className="overflow-y-auto px-5 py-4">{children}</div>
        {footer && <div className="flex justify-end gap-2 border-t border-ink-800 px-5 py-3">{footer}</div>}
      </div>
    </div>
  );
}

export function EmptyState({ icon, title, children, action }: { icon?: ReactNode; title: ReactNode; children?: ReactNode; action?: ReactNode }) {
  return (
    <div className="flex flex-col items-center justify-center text-center py-16 px-6">
      {icon && <div className="mb-4 rounded-xl border border-ink-800 bg-ink-875 p-3 text-ink-400">{icon}</div>}
      <h3 className="text-[15px] font-semibold">{title}</h3>
      {children && <p className="mt-1.5 max-w-md text-[13px] text-ink-400">{children}</p>}
      {action && <div className="mt-5">{action}</div>}
    </div>
  );
}

export function PageHeader({ title, subtitle, actions }: { title: ReactNode; subtitle?: ReactNode; actions?: ReactNode }) {
  return (
    <div className="mb-6 flex flex-wrap items-end justify-between gap-4">
      <div className="min-w-0">
        <h1 className="text-[22px] font-semibold tracking-tight">{title}</h1>
        {subtitle && <p className="mt-1 text-[13.5px] text-ink-400">{subtitle}</p>}
      </div>
      {actions && <div className="flex items-center gap-2">{actions}</div>}
    </div>
  );
}

export function ErrorNote({ children }: { children: ReactNode }) {
  return (
    <div className="rounded-lg border border-bad/30 bg-bad/8 px-3.5 py-2.5 text-[13px] text-bad whitespace-pre-wrap break-words">
      {children}
    </div>
  );
}
