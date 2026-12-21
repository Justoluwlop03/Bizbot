"use client";

import clsx from "clsx";
import { AnimatePresence, motion, useInView, useMotionValue, useSpring, type HTMLMotionProps } from "framer-motion";
import { Loader2, X } from "lucide-react";
import {
  forwardRef,
  useEffect,
  useId,
  useRef,
  useSyncExternalStore,
  type InputHTMLAttributes,
  type ReactNode,
  type SelectHTMLAttributes,
  type TextareaHTMLAttributes,
} from "react";
import { createPortal } from "react-dom";

export const cn = clsx;

export const spring = { type: "spring", stiffness: 380, damping: 32, mass: 0.8 } as const;
export const ease = [0.22, 1, 0.36, 1] as const;

/* ---------- Buttons ---------- */

type BtnProps = HTMLMotionProps<"button"> & {
  variant?: "gold" | "ghost" | "outline" | "danger" | "success";
  size?: "sm" | "md" | "lg";
  loading?: boolean;
  icon?: ReactNode;
};

export const Button = forwardRef<HTMLButtonElement, BtnProps>(function Button(
  { variant = "gold", size = "md", loading, icon, className, children, disabled, ...rest },
  ref,
) {
  return (
    <motion.button
      ref={ref}
      whileTap={disabled || loading ? undefined : { scale: 0.985 }}
      transition={{ duration: 0.12 }}
      disabled={disabled || loading}
      className={cn(
        "relative inline-flex select-none items-center justify-center gap-2 whitespace-nowrap rounded-lg font-medium outline-none transition-colors duration-150 focus-visible:ring-2 focus-visible:ring-white/30 focus-visible:ring-offset-2 focus-visible:ring-offset-ink-950 disabled:cursor-not-allowed disabled:opacity-40 [&_svg]:size-4 [&_svg]:shrink-0",
        size === "sm" && "h-8 px-3 text-[13px]",
        size === "md" && "h-9 px-3.5 text-sm",
        size === "lg" && "h-11 px-5 text-sm",
        variant === "gold" && "bg-gold text-ink-950 hover:bg-white",
        variant === "ghost" && "text-white/65 hover:bg-white/[0.06] hover:text-white",
        variant === "outline" && "border border-white/10 bg-ink-800 text-white/85 hover:border-white/20 hover:bg-ink-700",
        variant === "danger" && "border border-rose-500/25 bg-rose-500/10 text-rose-300 hover:bg-rose-500/15",
        variant === "success" && "border border-emerald-500/25 bg-emerald-500/10 text-emerald-300 hover:bg-emerald-500/15",
        className,
      )}
      {...rest}
    >
      {loading ? <Loader2 className="size-4 animate-spin" /> : icon}
      {children as ReactNode}
    </motion.button>
  );
});

/* ---------- Surfaces ---------- */

export function Card({ className, children, hover, delay = 0, ...rest }: HTMLMotionProps<"div"> & { hover?: boolean; delay?: number }) {
  return (
    <motion.div
      initial={{ opacity: 0, y: 4 }}
      animate={{ opacity: 1, y: 0 }}
      transition={{ duration: 0.25, ease, delay: delay * 0.5 }}
      className={cn("glass rounded-xl", hover && "transition-colors duration-150 hover:gold-ring", className)}
      {...rest}
    >
      {children}
    </motion.div>
  );
}

export function PageHeader({ title, subtitle, actions, eyebrow }: { title: string; subtitle?: ReactNode; actions?: ReactNode; eyebrow?: string }) {
  return (
    <div className="mb-6 flex flex-col gap-4 border-b border-white/[0.06] pb-5 sm:flex-row sm:items-end sm:justify-between">
      <div className="min-w-0">
        {eyebrow && <p className="mb-1.5 text-xs font-medium text-white/40">{eyebrow}</p>}
        <h1 className="text-xl font-semibold tracking-tight text-white sm:text-2xl">{title}</h1>
        {subtitle && <p className="mt-1 max-w-2xl text-sm text-white/45">{subtitle}</p>}
      </div>
      {actions && <div className="flex flex-wrap items-center gap-2">{actions}</div>}
    </div>
  );
}

export function Badge({ children, className }: { children: ReactNode; className?: string }) {
  return (
    <span className={cn("inline-flex items-center gap-1 whitespace-nowrap rounded-md px-1.5 py-0.5 text-[11px] font-medium ring-1 ring-inset", className || "bg-white/5 text-white/70 ring-white/10")}>
      {children}
    </span>
  );
}

export function Skeleton({ className }: { className?: string }) {
  return (
    <div className={cn("animate-pulse rounded-lg bg-white/[0.045]", className)} />
  );
}

export function EmptyState({ icon, title, text, action }: { icon: ReactNode; title: string; text?: string; action?: ReactNode }) {
  return (
    <motion.div initial={{ opacity: 0 }} animate={{ opacity: 1 }} transition={{ duration: 0.25 }} className="flex flex-col items-center justify-center px-6 py-14 text-center">
      <div className="mb-4 grid size-10 place-items-center rounded-lg border border-white/10 bg-ink-800 text-white/50 [&_svg]:size-[18px]">{icon}</div>
      <h3 className="text-sm font-medium text-white">{title}</h3>
      {text && <p className="mt-1 max-w-sm text-sm text-white/45">{text}</p>}
      {action && <div className="mt-5">{action}</div>}
    </motion.div>
  );
}

/* ---------- Form controls ---------- */

const inputCls =
  "w-full rounded-lg border border-white/10 bg-ink-950 px-3 text-sm text-white placeholder:text-white/25 outline-none transition-[border-color,box-shadow] duration-150 hover:border-white/15 focus:border-white/25 focus:ring-2 focus:ring-white/[0.06]";

export function Field({ label, hint, children, className, error }: { label?: string; hint?: ReactNode; children: ReactNode; className?: string; error?: string | null }) {
  return (
    <label className={cn("block", className)}>
      {label && <span className="mb-1.5 block text-[13px] font-medium text-white/70">{label}</span>}
      {children}
      <AnimatePresence initial={false}>
        {error ? (
          <motion.span key="e" initial={{ opacity: 0, height: 0 }} animate={{ opacity: 1, height: "auto" }} exit={{ opacity: 0, height: 0 }} className="mt-1 block text-xs text-rose-300">
            {error}
          </motion.span>
        ) : hint ? (
          <span className="mt-1.5 block text-xs text-white/35">{hint}</span>
        ) : null}
      </AnimatePresence>
    </label>
  );
}

export const Input = forwardRef<HTMLInputElement, InputHTMLAttributes<HTMLInputElement> & { prefix?: string; suffix?: string }>(function Input(
  { className, prefix, suffix, ...rest },
  ref,
) {
  if (prefix || suffix) {
    return (
      <div className="relative">
        {prefix && <span className="pointer-events-none absolute inset-y-0 left-3 flex items-center text-sm text-white/35">{prefix}</span>}
        <input ref={ref} className={cn(inputCls, "h-9", prefix && "pl-7", suffix && "pr-12", className)} {...rest} />
        {suffix && <span className="pointer-events-none absolute inset-y-0 right-3 flex items-center text-xs text-white/35">{suffix}</span>}
      </div>
    );
  }
  return <input ref={ref} className={cn(inputCls, "h-9", className)} {...rest} />;
});

export const Textarea = forwardRef<HTMLTextAreaElement, TextareaHTMLAttributes<HTMLTextAreaElement>>(function Textarea({ className, ...rest }, ref) {
  return <textarea ref={ref} className={cn(inputCls, "min-h-24 resize-y py-2.5 leading-relaxed", className)} {...rest} />;
});

export function Select({ className, children, ...rest }: SelectHTMLAttributes<HTMLSelectElement>) {
  return (
    <select className={cn(inputCls, "h-9 appearance-none bg-[url('data:image/svg+xml;utf8,<svg xmlns=%22http://www.w3.org/2000/svg%22 width=%2212%22 height=%2212%22 viewBox=%220 0 24 24%22 fill=%22none%22 stroke=%22%23a1a1aa%22 stroke-width=%222%22><path d=%22m6 9 6 6 6-6%22/></svg>')] bg-[position:right_0.75rem_center] bg-no-repeat pr-9 [&>option]:bg-ink-800", className)} {...rest}>
      {children}
    </select>
  );
}

export function Switch({ checked, onChange, label, disabled, size = "md" }: { checked: boolean; onChange: (v: boolean) => void; label?: ReactNode; disabled?: boolean; size?: "sm" | "md" }) {
  const id = useId();
  const w = size === "sm" ? "w-8 h-[18px]" : "w-9 h-5";
  const k = size === "sm" ? "size-3.5" : "size-4";
  return (
    <div className="inline-flex items-center gap-3">
      <button
        id={id}
        type="button"
        role="switch"
        aria-checked={checked}
        disabled={disabled}
        onClick={(e) => {
          e.stopPropagation();
          onChange(!checked);
        }}
        className={cn("relative flex shrink-0 items-center rounded-full p-0.5 transition-colors duration-300 disabled:opacity-50", w, checked ? "justify-end bg-emerald-500" : "justify-start bg-white/15")}
      >
        <motion.span layout transition={spring} className={cn("rounded-full bg-white shadow-sm", k)} />
      </button>
      {label && (
        <label htmlFor={id} className="cursor-pointer text-sm text-white/70">
          {label}
        </label>
      )}
    </div>
  );
}

export function Segmented<T extends string>({ value, onChange, options, className }: { value: T; onChange: (v: T) => void; options: { value: T; label: ReactNode }[]; className?: string }) {
  const id = useId();
  return (
    <div className={cn("inline-flex rounded-lg border border-white/[0.08] bg-ink-950 p-0.5", className)}>
      {options.map((o) => (
        <button key={o.value} type="button" onClick={() => onChange(o.value)} className={cn("relative rounded-md px-2.5 py-1 text-xs font-medium transition-colors sm:text-[13px]", value === o.value ? "text-white" : "text-white/50 hover:text-white/80")}>
          {value === o.value && <motion.span layoutId={`seg-${id}`} transition={spring} className="absolute inset-0 rounded-md border border-white/10 bg-ink-700" />}
          <span className="relative whitespace-nowrap">{o.label}</span>
        </button>
      ))}
    </div>
  );
}

/* ---------- Overlays ---------- */

function Portal({ children }: { children: ReactNode }) {
  const mounted = useSyncExternalStore(
    () => () => undefined,
    () => true,
    () => false,
  );
  return mounted ? createPortal(children, document.body) : null;
}

export function Modal({ open, onClose, title, children, wide, footer }: { open: boolean; onClose: () => void; title: ReactNode; children: ReactNode; wide?: boolean; footer?: ReactNode }) {
  useEffect(() => {
    if (!open) return;
    const onKey = (e: KeyboardEvent) => e.key === "Escape" && onClose();
    window.addEventListener("keydown", onKey);
    const prev = document.body.style.overflow;
    document.body.style.overflow = "hidden";
    return () => {
      window.removeEventListener("keydown", onKey);
      document.body.style.overflow = prev;
    };
  }, [open, onClose]);
  return (
    <Portal>
      <AnimatePresence>
        {open && (
          <motion.div className="fixed inset-0 z-[60] flex items-end justify-center sm:items-center sm:p-6" initial={{ opacity: 0 }} animate={{ opacity: 1 }} exit={{ opacity: 0 }}>
            <motion.div className="absolute inset-0 bg-black/70" onClick={onClose} />
            <motion.div
              role="dialog"
              aria-modal
              initial={{ opacity: 0, y: 12, scale: 0.99 }}
              animate={{ opacity: 1, y: 0, scale: 1 }}
              exit={{ opacity: 0, y: 8, scale: 0.99 }}
              transition={{ duration: 0.18, ease }}
              className={cn("relative flex max-h-[92dvh] w-full flex-col overflow-hidden rounded-t-xl border border-white/10 bg-ink-900 shadow-2xl shadow-black/50 sm:rounded-xl", wide ? "sm:max-w-3xl" : "sm:max-w-lg")}
            >
              <div className="flex items-center justify-between border-b border-white/[0.06] px-5 py-4">
                <h2 className="text-[15px] font-semibold text-white">{title}</h2>
                <button onClick={onClose} className="rounded-lg p-1.5 text-white/50 transition hover:bg-white/10 hover:text-white" aria-label="Close">
                  <X className="size-4" />
                </button>
              </div>
              <div className="overflow-y-auto px-5 py-5">{children}</div>
              {footer && <div className="flex justify-end gap-2 border-t border-white/[0.06] px-5 py-3.5">{footer}</div>}
            </motion.div>
          </motion.div>
        )}
      </AnimatePresence>
    </Portal>
  );
}

export function Drawer({ open, onClose, title, children }: { open: boolean; onClose: () => void; title: ReactNode; children: ReactNode }) {
  useEffect(() => {
    if (!open) return;
    const onKey = (e: KeyboardEvent) => e.key === "Escape" && onClose();
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [open, onClose]);
  return (
    <Portal>
      <AnimatePresence>
        {open && (
          <motion.div className="fixed inset-0 z-[60]" initial={{ opacity: 0 }} animate={{ opacity: 1 }} exit={{ opacity: 0 }}>
            <div className="absolute inset-0 bg-black/60" onClick={onClose} />
            <motion.aside
              initial={{ x: "100%" }}
              animate={{ x: 0 }}
              exit={{ x: "100%" }}
              transition={{ duration: 0.24, ease }}
              className="absolute inset-y-0 right-0 flex w-full max-w-md flex-col border-l border-white/10 bg-ink-900 shadow-2xl shadow-black/50"
            >
              <div className="flex items-center justify-between border-b border-white/[0.06] px-5 py-4">
                <h2 className="text-[15px] font-semibold text-white">{title}</h2>
                <button onClick={onClose} className="rounded-lg p-1.5 text-white/50 hover:bg-white/10 hover:text-white" aria-label="Close">
                  <X className="size-4" />
                </button>
              </div>
              <div className="flex-1 overflow-y-auto p-5">{children}</div>
            </motion.aside>
          </motion.div>
        )}
      </AnimatePresence>
    </Portal>
  );
}

/* ---------- Motion helpers ---------- */

export function CountUp({ value, format = (n) => Math.round(n).toLocaleString("en-NG"), className }: { value: number; format?: (n: number) => string; className?: string }) {
  const ref = useRef<HTMLSpanElement>(null);
  const inView = useInView(ref, { once: true });
  const mv = useMotionValue(0);
  const sp = useSpring(mv, { stiffness: 120, damping: 26, mass: 0.6 });
  useEffect(() => {
    if (inView) mv.set(value);
  }, [inView, value, mv]);
  useEffect(() => sp.on("change", (v) => ref.current && (ref.current.textContent = format(v))), [sp, format]);
  return (
    <span ref={ref} className={cn("tabular-nums", className)}>
      {format(0)}
    </span>
  );
}

export const listContainer = { hidden: {}, show: { transition: { staggerChildren: 0.025 } } };
export const listItem = { hidden: { opacity: 0, y: 4 }, show: { opacity: 1, y: 0, transition: { duration: 0.25, ease } } };

export function Stagger({ children, className }: { children: ReactNode; className?: string }) {
  return (
    <motion.div variants={listContainer} initial="hidden" animate="show" className={className}>
      {children}
    </motion.div>
  );
}

export function StaggerItem({ children, className, ...rest }: HTMLMotionProps<"div">) {
  return (
    <motion.div variants={listItem} className={className} {...rest}>
      {children}
    </motion.div>
  );
}
