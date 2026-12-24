"use client";
import { Welcome } from "./desktop-settings";
import clsx from "clsx";
import Link from "next/link";
import { usePathname } from "next/navigation";
import {
  PanelLeft,
  Menu,
  X,
  Sparkles,
  Clapperboard,
  FolderOpen,
  History,
  Settings,
  Cpu,
  Bot,
  ChevronRight,
  ListVideo,
} from "lucide-react";
import { useState, useEffect, type ReactNode } from "react";
import { useApi } from "@/lib/hooks";
import type { SystemInfo, Job } from "@/lib/api";
import { FeedbackProvider } from "./feedback";

const nav = [
  { href: "/", label: "Quick Clip", icon: Sparkles },
  { href: "/agent", label: "Automatic Agent", icon: Bot },
  { href: "/clips", label: "My Clips", icon: Clapperboard },
  { href: "/projects", label: "Projects", icon: FolderOpen },
  { href: "/history", label: "History", icon: History },
  { href: "/settings", label: "Settings", icon: Settings },
];

export function AppShell({ children }: { children: ReactNode }) {
  const path = usePathname();
  const [mini, setMini] = useState(false);
  const [open, setOpen] = useState(false);
  const { data: hw, error } = useApi<SystemInfo>("/system", 30000);
  const { data: jobs, error: offline } = useApi<Job[]>("/jobs?active=true", 5000);
  const current =
    nav.find((n) => path === n.href || (n.href !== "/" && path.startsWith(n.href)))?.label ??
    (path.startsWith("/results")
      ? "Clip results"
      : path === "/queue"
        ? "Processing queue"
        : path === "/library"
          ? "Clip library"
          : path === "/autopilot"
            ? "Autopilot"
            : "New project");
  const gpu = hw?.gpu_names
    .find((x) => x.includes("NVIDIA"))
    ?.replace(" Laptop GPU", "")
    .replace("GeForce ", "");
  useEffect(() => {
    const t = setTimeout(() => setMini(localStorage.getItem("scout.mini") === "yes"), 0);
    const escape = (event: KeyboardEvent) => {
      if (event.key === "Escape") setOpen(false);
    };
    document.addEventListener("keydown", escape);
    return () => {
      clearTimeout(t);
      document.removeEventListener("keydown", escape);
    };
  }, []);
  return (
    <FeedbackProvider>
      <Welcome />
      <div className="flex min-h-dvh">
        {open && (
          <button
            className="fixed inset-0 z-30 bg-black/60 md:hidden"
            aria-label="Dismiss menu"
            onClick={() => setOpen(false)}
          />
        )}
        <aside className={clsx("sc-nav", mini && "compact", open && "expanded")}>
          <Link className="sc-brand" href="/" aria-label="ClipScout AI" onClick={() => setOpen(false)}>
            <span className="sc-mark" aria-hidden />
            <span>
              ClipScout <b>AI</b>
            </span>
          </Link>
          <button
            className="absolute right-4 top-6 md:hidden"
            onClick={() => setOpen(false)}
            aria-label="Close menu"
          >
            <X size={19} />
          </button>
          <nav>
            {nav.map(({ href, label, icon: Icon }) => (
              <Link
                key={href}
                href={href}
                title={label}
                aria-current={current === label ? "page" : undefined}
                onClick={() => setOpen(false)}
              >
                <Icon size={19} strokeWidth={1.8} />
                <span>{label}</span>
              </Link>
            ))}
          </nav>
          <div className="mt-auto">
            {!!jobs?.length && (
              <Link
                className="sc-queue"
                href="/queue"
                title="Processing queue"
                onClick={() => setOpen(false)}
              >
                <ListVideo size={18} />
                <span>
                  {jobs.length} active {jobs.length === 1 ? "job" : "jobs"}
                </span>
              </Link>
            )}
            <div className="sc-machine" title={gpu || "Local processing"}>
              <Cpu size={19} />
              <span>
                Local processing<small>{hw ? gpu || "CPU" : "This computer"}</small>
              </span>
            </div>
          </div>
        </aside>
        <main className="min-w-0 flex-1">
          <header className="sc-top">
            <button
              className="hidden md:inline-flex"
              onClick={() => {
                localStorage.setItem("scout.mini", mini ? "no" : "yes");
                setMini(!mini);
              }}
              aria-label={mini ? "Expand sidebar" : "Collapse sidebar"}
            >
              <PanelLeft size={18} />
            </button>
            <button className="md:hidden" onClick={() => setOpen(true)} aria-label="Open menu">
              <Menu size={20} />
            </button>
            <span className="hidden sm:inline">Workspace</span>
            <ChevronRight className="hidden sm:block" size={14} />
            <strong>{current}</strong>
            <Link
              href="/settings"
              className="ml-auto flex items-center gap-2 text-xs"
              title="Processing settings"
            >
              <i
                className={clsx(
                  "size-2 rounded-full",
                  offline || error ? "bg-bad" : hw ? "bg-ok" : "bg-ink-500",
                )}
              />
              {offline || error ? "Offline" : hw ? "System ready" : "Connecting"}
            </Link>
          </header>
          {children}
        </main>
      </div>
    </FeedbackProvider>
  );
}

export function Page({ children, wide }: { children: ReactNode; wide?: boolean }) {
  return (
    <div className={clsx("mx-auto px-4 py-7 sm:px-8", wide ? "max-w-[1600px]" : "max-w-[1280px]")}>
      {children}
    </div>
  );
}
