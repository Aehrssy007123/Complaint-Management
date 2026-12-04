"use client";

import * as React from "react";
import Link from "next/link";
import { usePathname, useRouter } from "next/navigation";
import { BarChart3, Inbox, LogOut, Menu, Moon, Sun, Upload, X } from "lucide-react";
import { useTheme, useToast } from "@/components/providers";
import { useCurrentUser, useLogout } from "@/features/auth/use-auth";
import { useComplaintStream } from "@/features/complaints/use-complaint-stream";
import { ApiError } from "@/lib/api-client";
import { cn } from "@/lib/utils";

const navItems = [
  { href: "/complaints", label: "Complaints", icon: Inbox },
  { href: "/analytics", label: "Analytics", icon: BarChart3 },
];

export function AdminShell({ children }: { children: React.ReactNode }) {
  const pathname = usePathname();
  const router = useRouter();
  const { theme, toggleTheme } = useTheme();
  const { pushToast } = useToast();
  const { data: user, isError, error } = useCurrentUser();
  const logoutMutation = useLogout();
  const [mobileOpen, setMobileOpen] = React.useState(false);

  useComplaintStream(Boolean(user));

  React.useEffect(() => {
    if (isError && error instanceof ApiError && error.status === 401) {
      router.replace("/login");
    }
  }, [isError, error, router]);

  async function handleLogout() {
    try {
      await logoutMutation.mutateAsync();
      router.replace("/login");
      router.refresh();
    } catch {
      pushToast("Could not sign out cleanly.", "error");
    }
  }

  const sidebarContent = (
    <div className="flex h-full flex-col justify-between bg-white px-3 py-4 dark:bg-neutral-950">
      <div className="space-y-6">
        <div className="flex items-center justify-between px-2">
          <Link href="/complaints" className="flex items-center gap-2">
            <span className="h-2 w-2 rounded-full bg-accent" aria-hidden="true" />
            <span className="text-sm font-semibold text-neutral-900 dark:text-neutral-100">
              Shoption
            </span>
          </Link>
          <button
            type="button"
            onClick={() => setMobileOpen(false)}
            className="rounded p-1 text-neutral-500 hover:bg-neutral-100 md:hidden dark:hover:bg-neutral-900"
            aria-label="Close navigation"
          >
            <X className="h-4 w-4" />
          </button>
        </div>

        <nav aria-label="Primary" className="space-y-1">
          {navItems.map((item) => {
            const Icon = item.icon;
            const active =
              pathname === item.href || pathname.startsWith(`${item.href}/`);
            return (
              <Link
                key={item.href}
                href={item.href}
                onClick={() => setMobileOpen(false)}
                className={cn(
                  "flex items-center gap-2.5 rounded-md px-2.5 py-2 text-sm font-medium transition-colors",
                  active
                    ? "bg-neutral-100 text-neutral-900 dark:bg-neutral-900 dark:text-neutral-100"
                    : "text-neutral-600 hover:bg-neutral-50 hover:text-neutral-900 dark:text-neutral-400 dark:hover:bg-neutral-900/60 dark:hover:text-neutral-100",
                )}
              >
                <Icon className={cn("h-4 w-4", active ? "text-accent" : "text-neutral-400")} />
                <span>{item.label}</span>
              </Link>
            );
          })}

          <Link
            href="/"
            onClick={() => setMobileOpen(false)}
            className="flex items-center gap-2.5 rounded-md px-2.5 py-2 text-sm font-medium text-neutral-600 transition-colors hover:bg-neutral-50 hover:text-neutral-900 dark:text-neutral-400 dark:hover:bg-neutral-900/60 dark:hover:text-neutral-100"
          >
            <Upload className="h-4 w-4 text-neutral-400" />
            <span>Upload recording</span>
          </Link>
        </nav>
      </div>

      <div className="space-y-2 border-t border-neutral-200 pt-3 dark:border-neutral-800">
        <button
          type="button"
          onClick={toggleTheme}
          className="flex w-full items-center gap-2.5 rounded-md px-2.5 py-1.5 text-xs font-medium text-neutral-600 hover:bg-neutral-50 hover:text-neutral-900 dark:text-neutral-400 dark:hover:bg-neutral-900/60 dark:hover:text-neutral-100"
        >
          {theme === "dark" ? (
            <Sun className="h-3.5 w-3.5 text-neutral-400" />
          ) : (
            <Moon className="h-3.5 w-3.5 text-neutral-400" />
          )}
          <span>{theme === "dark" ? "Light mode" : "Dark mode"}</span>
        </button>

        {user ? (
          <div className="px-2.5 py-1">
            <p className="truncate text-xs font-medium text-neutral-800 dark:text-neutral-200">
              {user.full_name}
            </p>
            <p className="truncate text-[11px] text-neutral-500">{user.email}</p>
          </div>
        ) : null}

        <button
          type="button"
          onClick={handleLogout}
          disabled={logoutMutation.isPending}
          className="flex w-full items-center gap-2.5 rounded-md px-2.5 py-1.5 text-xs font-medium text-neutral-600 hover:bg-neutral-50 hover:text-neutral-900 dark:text-neutral-400 dark:hover:bg-neutral-900/60 dark:hover:text-neutral-100"
        >
          <LogOut className="h-3.5 w-3.5 text-neutral-400" />
          <span>Sign out</span>
        </button>
      </div>
    </div>
  );

  return (
    <div className="flex min-h-screen bg-neutral-50 dark:bg-neutral-950">
      <aside className="hidden w-56 shrink-0 border-r border-neutral-200 md:block dark:border-neutral-800">
        <div className="sticky top-0 h-screen">{sidebarContent}</div>
      </aside>

      {mobileOpen ? (
        <div className="fixed inset-0 z-40 flex md:hidden">
          <div
            className="fixed inset-0 bg-black/30"
            onClick={() => setMobileOpen(false)}
            aria-hidden="true"
          />
          <aside className="relative z-50 w-56 border-r border-neutral-200 dark:border-neutral-800">
            {sidebarContent}
          </aside>
        </div>
      ) : null}

      <div className="flex min-w-0 flex-1 flex-col">
        <header className="flex h-12 items-center justify-between border-b border-neutral-200 bg-white px-4 md:hidden dark:border-neutral-800 dark:bg-neutral-950">
          <div className="flex items-center gap-2">
            <span className="h-2 w-2 rounded-full bg-accent" aria-hidden="true" />
            <span className="text-sm font-semibold">Shoption</span>
          </div>
          <button
            type="button"
            onClick={() => setMobileOpen(true)}
            className="rounded p-1.5 text-neutral-600 hover:bg-neutral-100 dark:text-neutral-300 dark:hover:bg-neutral-900"
            aria-label="Open navigation"
          >
            <Menu className="h-4 w-4" />
          </button>
        </header>

        <main className="mx-auto w-full max-w-7xl flex-1 px-4 py-6 sm:px-6 lg:px-8">
          {children}
        </main>
      </div>
    </div>
  );
}
