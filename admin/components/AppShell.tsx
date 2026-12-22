"use client";

import { AnimatePresence, LayoutGroup, motion } from "framer-motion";
import { LogOut, Menu, Search, X } from "lucide-react";
import Link from "next/link";
import { usePathname, useRouter } from "next/navigation";
import { useEffect, useState, type ReactNode } from "react";
import useSWR from "swr";
import { api, ApiError } from "@/lib/api";
import { useAuth } from "@/lib/auth";
import CommandMenu from "./CommandMenu";
import Logo from "./Logo";
import { ALL_NAV, NAV, isActive } from "./nav";
import { cn, spring } from "./ui";

const MOBILE_TABS = ["/", "/rates", "/products", "/conversations"];
const TAB_LABELS: Record<string, string> = { "/": "Home", "/rates": "Rates", "/conversations": "Chats" };

type DashLite = { cards: { pending_approvals: number }; rates_missing: string[] };

export default function AppShell({ children }: { children: ReactNode }) {
  const { status, user, isOwner, isLoading, isValidating, error, mutate: retryAuth } = useAuth();
  const router = useRouter();
  const pathname = usePathname();
  // The menu belongs to the page it was opened on, so navigating closes it.
  const [menuPath, setMenuPath] = useState<string | null>(null);
  const menuOpen = menuPath === pathname;
  const setMenuOpen = (open: boolean) => setMenuPath(open ? pathname : null);
  const [paletteOpen, setPaletteOpen] = useState(false);
  const { data: dash } = useSWR<DashLite>(user ? "/api/dashboard" : null, { refreshInterval: 20_000 });

  useEffect(() => {
    if (isLoading || !status) return;
    if (status.setup_required) router.replace("/setup");
    else if (!status.user) router.replace("/login");
  }, [status, isLoading, router]);

  if (!user) return <Splash error={status ? undefined : error} retrying={isValidating} onRetry={() => retryAuth()} />;

  const badges = { approvals: dash?.cards.pending_approvals ?? 0, rates: dash?.rates_missing.length ? 1 : 0 };
  const groups = NAV.map((g) => ({ ...g, items: g.items.filter((i) => !i.ownerOnly || isOwner) })).filter((g) => g.items.length);

  async function logout() {
    await api("/api/auth/logout", { method: "POST" }).catch(() => undefined);
    window.location.replace("/login"); // full reload clears all cached data
  }

  const nav = (
    <LayoutGroup id="nav">
      <nav className="flex flex-col gap-5">
        {groups.map((g) => (
          <div key={g.group}>
            <p className="mb-1 px-2.5 text-[11px] font-medium text-white/30">{g.group}</p>
            <ul className="flex flex-col gap-px">
              {g.items.map((item) => {
                const active = isActive(pathname, item.href);
                const count = item.badge ? badges[item.badge] : 0;
                return (
                  <li key={item.href}>
                    <Link
                      href={item.href}
                      className={cn("group relative flex h-8 items-center gap-2.5 rounded-md px-2.5 text-[13px] transition-colors duration-150", active ? "font-medium text-white" : "text-white/55 hover:bg-white/[0.04] hover:text-white/90")}
                    >
                      {active && <motion.span layoutId="nav-pill" transition={{ type: "spring", stiffness: 500, damping: 40 }} className="absolute inset-0 rounded-md bg-white/[0.07]" />}
                      <item.icon className={cn("relative size-4", active ? "text-white" : "text-white/40 group-hover:text-white/70")} strokeWidth={active ? 2 : 1.75} />
                      <span className="relative flex-1 truncate">{item.label}</span>
                      {count > 0 && (
                        <span className="relative grid min-w-5 place-items-center">
                          {item.badge === "rates" ? (
                            <span className="size-1.5 rounded-full bg-rose-500" title="Today's rates missing" />
                          ) : (
                            <motion.span key={count} initial={{ scale: 0.4 }} animate={{ scale: 1 }} transition={spring} className="rounded px-1.5 text-[11px] font-medium tabular-nums text-white/70 ring-1 ring-inset ring-white/15">
                              {count}
                            </motion.span>
                          )}
                        </span>
                      )}
                    </Link>
                  </li>
                );
              })}
            </ul>
          </div>
        ))}
      </nav>
    </LayoutGroup>
  );

  const searchButton = (
    <button
      onClick={() => setPaletteOpen(true)}
      className="mb-5 flex h-8 w-full items-center gap-2 rounded-md border border-white/[0.08] bg-ink-950 px-2.5 text-[13px] text-white/40 transition-colors hover:border-white/15 hover:text-white/70"
    >
      <Search className="size-3.5" />
      <span className="flex-1 text-left">Jump to…</span>
      <kbd className="rounded border border-white/10 px-1 text-[10px] text-white/35">Ctrl K</kbd>
    </button>
  );
  const shopName = status?.business_name || "Your shop";

  const profile = (
    <div className="flex items-center gap-2.5 rounded-lg px-1.5 py-1.5">
      <div className="grid size-7 place-items-center rounded-full bg-ink-700 text-xs font-medium text-white/80 ring-1 ring-white/10">{user.name.slice(0, 1).toUpperCase()}</div>
      <div className="min-w-0 flex-1 leading-tight">
        <p className="truncate text-[13px] text-white/90">{user.name}</p>
        <p className="text-[11px] capitalize text-white/35">{user.role}</p>
      </div>
      <button onClick={logout} className="rounded-md p-1.5 text-white/35 transition-colors hover:bg-white/[0.06] hover:text-white" aria-label="Sign out" title="Sign out">
        <LogOut className="size-[15px]" />
      </button>
    </div>
  );

  return (
    <div className="relative min-h-dvh">
      {/* Desktop sidebar */}
      <aside className="fixed inset-y-0 left-0 z-40 hidden w-60 flex-col border-r border-white/[0.06] bg-ink-900 px-3 py-4 lg:flex">
        <Link href="/" className="mb-6 flex items-center gap-2.5 rounded-md px-1.5 py-1">
          <Logo size={28} />
          <div className="min-w-0 leading-tight">
            <p className="truncate text-[13px] font-semibold text-white">{shopName}</p>
            <p className="text-[11px] text-white/35">Sales console</p>
          </div>
        </Link>
        {searchButton}
        <div className="-mr-1 flex-1 overflow-y-auto pr-1">{nav}</div>
        <div className="border-t border-white/[0.06] pt-3">{profile}</div>
      </aside>

      {/* Mobile top bar */}
      <header className="sticky top-0 z-40 flex h-14 items-center justify-between border-b border-white/[0.06] bg-ink-950/90 px-4 lg:hidden">
        <Link href="/" className="flex items-center gap-2.5">
          <Logo size={26} />
          <span className="text-sm font-semibold text-white">{shopName}</span>
        </Link>
        <div className="flex items-center gap-1">
          <button onClick={() => setPaletteOpen(true)} className="rounded-md p-2 text-white/60 hover:bg-white/[0.06]" aria-label="Search pages">
            <Search className="size-[18px]" />
          </button>
          <button onClick={() => setMenuOpen(true)} className="rounded-md p-2 text-white/60 hover:bg-white/[0.06]" aria-label="Menu">
            <Menu className="size-5" />
          </button>
        </div>
      </header>

      {/* Mobile menu sheet */}
      <AnimatePresence>
        {menuOpen && (
          <motion.div className="fixed inset-0 z-50 lg:hidden" initial={{ opacity: 0 }} animate={{ opacity: 1 }} exit={{ opacity: 0 }}>
            <div className="absolute inset-0 bg-black/60" onClick={() => setMenuOpen(false)} />
            <motion.div
              initial={{ x: "-100%" }}
              animate={{ x: 0 }}
              exit={{ x: "-100%" }}
              transition={{ duration: 0.22, ease: [0.22, 1, 0.36, 1] }}
              className="absolute inset-y-0 left-0 flex w-[80%] max-w-[17rem] flex-col border-r border-white/[0.08] bg-ink-900 px-3 py-4"
            >
              <div className="mb-5 flex items-center justify-between px-1.5">
                <div className="flex items-center gap-2.5">
                  <Logo size={26} />
                  <span className="text-sm font-semibold text-white">{shopName}</span>
                </div>
                <button onClick={() => setMenuOpen(false)} className="rounded-md p-1.5 text-white/50 hover:bg-white/[0.06]" aria-label="Close menu">
                  <X className="size-4" />
                </button>
              </div>
              <div className="flex-1 overflow-y-auto">{nav}</div>
              <div className="border-t border-white/[0.06] pt-3">{profile}</div>
            </motion.div>
          </motion.div>
        )}
      </AnimatePresence>

      <main className="relative px-4 pb-24 pt-6 sm:px-6 lg:ml-60 lg:px-10 lg:pb-12 lg:pt-8">
        <div className="mx-auto max-w-6xl">{children}</div>
      </main>

      <CommandMenu open={paletteOpen} onOpenChange={setPaletteOpen} isOwner={isOwner} />

      {/* Mobile bottom tabs — the owner mostly uses a phone */}
      <nav className="fixed inset-x-0 bottom-0 z-40 border-t border-white/[0.07] bg-ink-900/95 px-2 pt-1 lg:hidden" style={{ paddingBottom: "max(0.25rem, env(safe-area-inset-bottom))" }}>
        <LayoutGroup id="tabs">
          <ul className="grid grid-cols-5">
            {MOBILE_TABS.map((href) => {
              const item = ALL_NAV.find((i) => i.href === href)!;
              const active = isActive(pathname, href);
              return (
                <li key={href}>
                  <Link href={href} className={cn("relative flex flex-col items-center gap-1 py-2 text-[10px] font-medium transition-colors", active ? "text-white" : "text-white/40")}>
                    {active && <motion.span layoutId="tab-pill" transition={spring} className="absolute inset-x-5 top-0 h-0.5 rounded-full bg-white" />}
                    <item.icon className="relative size-5" strokeWidth={active ? 2 : 1.75} />
                    <span className="relative">{TAB_LABELS[href] ?? item.label}</span>
                    {item.badge === "rates" && badges.rates > 0 && <span className="absolute right-3 top-1.5 size-2 rounded-full bg-rose-500" />}
                  </Link>
                </li>
              );
            })}
            <li>
              <button onClick={() => setMenuOpen(true)} className="relative flex w-full flex-col items-center gap-1 py-2 text-[10px] font-medium text-white/40">
                <Menu className="size-5" />
                <span>More</span>
                {badges.approvals > 0 && <span className="absolute right-4 top-1 grid min-w-4 place-items-center rounded-full bg-rose-500 px-1 text-[9px] font-semibold text-white">{badges.approvals}</span>}
              </button>
            </li>
          </ul>
        </LayoutGroup>
      </nav>
    </div>
  );
}

function Splash({ error, retrying, onRetry }: { error?: unknown; retrying?: boolean; onRetry?: () => void }) {
  // After a few seconds of waiting, explain why (a sleeping free server takes ~1 minute to wake).
  const [slow, setSlow] = useState(false);
  useEffect(() => {
    const t = setTimeout(() => setSlow(true), 6000);
    return () => clearTimeout(t);
  }, []);
  const code = error instanceof ApiError ? error.status : 0;
  const problem = !error ? null
    : code === 404 ? "The dashboard can't find the backend. On Vercel, check that BACKEND_URL is set to your Render address, then redeploy without the build cache."
    : code === 502 || code === 503 || code === 504 || code === 0 ? "The backend isn't answering yet. If it's on a free plan it may still be waking up."
    : `The backend returned an error (${code}).`;
  return (
    <div className="grid min-h-dvh place-items-center px-4">
      <motion.div initial={{ opacity: 0 }} animate={{ opacity: 1 }} transition={{ duration: 0.3, delay: 0.15 }} className="flex max-w-sm flex-col items-center gap-4 text-center">
        <Logo size={36} />
        {(!problem || retrying) && (
          <div className="h-0.5 w-20 overflow-hidden rounded-full bg-white/[0.08]">
            <motion.div className="h-full w-1/2 rounded-full bg-white/50" animate={{ x: ["-100%", "200%"] }} transition={{ duration: 1.1, repeat: Infinity, ease: "easeInOut" }} />
          </div>
        )}
        {problem ? (
          <>
            <p className="text-sm text-white/70">{problem}</p>
            <button onClick={onRetry} className="rounded-lg border border-white/15 px-4 py-2 text-sm text-white hover:bg-white/[0.06]">{retrying ? "Trying again…" : "Try again"}</button>
          </>
        ) : slow ? (
          <p className="text-sm text-white/50">Connecting to the server… this can take up to a minute the first time.</p>
        ) : null}
      </motion.div>
    </div>
  );
}
