"use client";

import { AnimatePresence, motion } from "framer-motion";
import { CornerDownLeft, Plus, Search, Sparkles } from "lucide-react";
import { useRouter } from "next/navigation";
import { useEffect, useMemo, useRef, useState } from "react";
import { ALL_NAV, type NavItem } from "./nav";
import { cn, ease } from "./ui";

type Entry = Pick<NavItem, "href" | "label" | "hint" | "icon" | "keywords"> & { group: string };

const ACTIONS: Entry[] = [
  { href: "/products/new", label: "Add a product", hint: "Create a new catalogue item", icon: Plus, keywords: "new create", group: "Actions" },
  { href: "/ai-settings#test", label: "Test the bot", hint: "Chat with your assistant", icon: Sparkles, keywords: "try preview", group: "Actions" },
];

/** Ctrl/⌘+K quick switcher: type a few letters, press Enter to jump. */
export default function CommandMenu({ open, onOpenChange, isOwner }: { open: boolean; onOpenChange: (v: boolean) => void; isOwner: boolean }) {
  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      if ((e.metaKey || e.ctrlKey) && e.key.toLowerCase() === "k") {
        e.preventDefault();
        onOpenChange(!open);
      }
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [open, onOpenChange]);

  return <AnimatePresence>{open && <Palette key="palette" onClose={() => onOpenChange(false)} isOwner={isOwner} />}</AnimatePresence>;
}

function Palette({ onClose, isOwner }: { onClose: () => void; isOwner: boolean }) {
  const router = useRouter();
  const [query, setQuery] = useState("");
  const [index, setIndex] = useState(0);
  const listRef = useRef<HTMLUListElement>(null);

  const entries = useMemo(() => {
    const pages: Entry[] = ALL_NAV.filter((i) => !i.ownerOnly || isOwner).map((i) => ({ ...i, group: "Go to" }));
    const all = [...pages, ...ACTIONS];
    const q = query.trim().toLowerCase();
    if (!q) return all;
    return all.filter((e) => `${e.label} ${e.hint} ${e.keywords ?? ""}`.toLowerCase().includes(q));
  }, [query, isOwner]);

  const go = (e: Entry | undefined) => {
    if (!e) return;
    onClose();
    router.push(e.href);
  };

  const move = (delta: number) => {
    if (!entries.length) return;
    const next = (index + delta + entries.length) % entries.length;
    setIndex(next);
    listRef.current?.querySelectorAll("[data-entry]")[next]?.scrollIntoView({ block: "nearest" });
  };

  let lastGroup = "";
  return (
    <motion.div className="fixed inset-0 z-[70] flex items-start justify-center px-4 pt-[12vh]" initial={{ opacity: 0 }} animate={{ opacity: 1 }} exit={{ opacity: 0 }} transition={{ duration: 0.12 }}>
      <div className="absolute inset-0 bg-black/60" onClick={onClose} />
      <motion.div
        role="dialog"
        aria-label="Quick switcher"
        initial={{ opacity: 0, y: -6, scale: 0.99 }}
        animate={{ opacity: 1, y: 0, scale: 1 }}
        exit={{ opacity: 0, y: -4, scale: 0.99 }}
        transition={{ duration: 0.16, ease }}
        className="relative w-full max-w-lg overflow-hidden rounded-xl border border-white/10 bg-ink-900 shadow-2xl shadow-black/60"
      >
        <div className="flex items-center gap-2.5 border-b border-white/[0.07] px-4">
          <Search className="size-4 text-white/35" />
          <input
            autoFocus
            value={query}
            onChange={(e) => {
              setQuery(e.target.value);
              setIndex(0);
            }}
            onKeyDown={(e) => {
              if (e.key === "Escape") return onClose();
              if (e.key !== "ArrowDown" && e.key !== "ArrowUp" && e.key !== "Enter") return;
              e.preventDefault();
              if (e.key === "Enter") go(entries[index]);
              else move(e.key === "ArrowDown" ? 1 : -1);
            }}
            placeholder="Where do you want to go?"
            className="h-12 flex-1 bg-transparent text-sm text-white outline-none placeholder:text-white/30"
          />
          <kbd className="rounded border border-white/10 px-1.5 py-0.5 text-[10px] text-white/40">Esc</kbd>
        </div>
        <ul ref={listRef} className="max-h-[min(60vh,420px)] overflow-y-auto p-1.5">
          {entries.length === 0 && <li className="px-3 py-8 text-center text-sm text-white/40">Nothing matches "{query}"</li>}
          {entries.map((e, i) => {
            const header = e.group !== lastGroup ? e.group : null;
            lastGroup = e.group;
            return (
              <li key={e.href + e.label}>
                {header && <p className="px-2.5 pb-1 pt-2 text-[11px] font-medium text-white/30">{header}</p>}
                <button
                  data-entry
                  onMouseMove={() => index !== i && setIndex(i)}
                  onClick={() => go(e)}
                  className={cn("flex w-full items-center gap-3 rounded-md px-2.5 py-2 text-left transition-colors", i === index ? "bg-white/[0.07]" : "")}
                >
                  <e.icon className={cn("size-4 shrink-0", i === index ? "text-white" : "text-white/40")} />
                  <span className="min-w-0 flex-1">
                    <span className="block text-sm text-white">{e.label}</span>
                    <span className="block truncate text-xs text-white/40">{e.hint}</span>
                  </span>
                  {i === index && <CornerDownLeft className="size-3.5 text-white/40" />}
                </button>
              </li>
            );
          })}
        </ul>
        <div className="flex items-center gap-4 border-t border-white/[0.07] px-4 py-2 text-[11px] text-white/35">
          <span><kbd className="font-sans">↑↓</kbd> to move</span>
          <span><kbd className="font-sans">Enter</kbd> to open</span>
          <span className="ml-auto"><kbd className="font-sans">Ctrl K</kbd> anytime</span>
        </div>
      </motion.div>
    </motion.div>
  );
}
