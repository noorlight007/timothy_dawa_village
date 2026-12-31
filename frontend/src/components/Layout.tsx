import { useState } from "react";
import { useQuery } from "@tanstack/react-query";
import { NavLink, Outlet, useNavigate } from "react-router-dom";
import {
  BarChart3,
  BedDouble,
  Bell,
  BookOpen,
  Building2,
  CalendarCheck2,
  CalendarDays,
  FileText,
  LayoutDashboard,
  LogOut,
  Menu,
  MessageCircle,
  ShieldCheck,
  UserCircle2,
  X,
} from "lucide-react";
import { apiRequest } from "../api/client";
import { useAuth } from "../auth/AuthContext";
import type { UnreadCounts } from "../types";
import { Logo } from "./Logo";
import { RoleBadge } from "./StatusBadge";

const NAV_ITEMS = [
  { to: "/", label: "Dashboard", icon: LayoutDashboard, end: true },
  { to: "/rooms", label: "Rooms", icon: BedDouble },
  { to: "/bookings", label: "Bookings", icon: CalendarCheck2 },
  { to: "/calendar", label: "Calendar", icon: CalendarDays },
  { to: "/notifications", label: "Notifications", icon: Bell },
  { to: "/reports", label: "Analytics", icon: BarChart3 },
  { to: "/whatsapp", label: "Chats", icon: MessageCircle },
  { to: "/templates", label: "Templates", icon: FileText },
  { to: "/hotel-info", label: "Hotel info", icon: Building2 },
  { to: "/admins", label: "Admins", icon: ShieldCheck },
];

export function Layout() {
  const { user, logout } = useAuth();
  const navigate = useNavigate();
  const [sidebarOpen, setSidebarOpen] = useState(false);

  const { data: counts } = useQuery({
    queryKey: ["unread-counts"],
    queryFn: () => apiRequest<UnreadCounts>("/api/v1/whatsapp/total-unread-messages/"),
    refetchInterval: 15_000,
  });
  const badges: Record<string, { count: number; label: string }> = {
    "/whatsapp": { count: counts?.total_unread_messages ?? 0, label: "unread messages" },
    "/notifications": {
      count: counts?.unread_booking_notifications ?? 0,
      label: "unread notifications",
    },
  };

  const handleLogout = async () => {
    await logout();
    navigate("/login");
  };

  const navContent = (
    <div className="flex h-full flex-col bg-white border-r border-[var(--color-border)]">
      <div className="flex items-center justify-between px-5 py-6 border-b border-[var(--color-border)]">
        <div className="flex items-center gap-3">
          <Logo className="h-9 w-9" />
          <div>
            <div className="font-display text-lg font-medium leading-tight text-[var(--color-ink)]">
              Dawa Village
            </div>
            <div className="text-xs text-[var(--color-ink-muted)]">Kampala villa console</div>
          </div>
        </div>
        <button
          type="button"
          onClick={() => setSidebarOpen(false)}
          aria-label="Close navigation"
          className="rounded-lg p-1 text-[var(--color-ink-muted)] lg:hidden hover:bg-[var(--color-surface-muted)]"
        >
          <X className="h-5 w-5" />
        </button>
      </div>

      <nav aria-label="Main navigation" className="flex-1 space-y-1 px-3 py-4 overflow-y-auto">
        {NAV_ITEMS.map(({ to, label, icon: Icon, end }) => (
          <NavLink
            key={to}
            to={to}
            end={end}
            onClick={() => setSidebarOpen(false)}
            className={({ isActive }) =>
              `flex items-center gap-3 rounded-lg px-3 py-2.5 text-sm font-medium transition ${
                isActive
                  ? "bg-[var(--color-brand-soft)] text-[var(--color-brand)]"
                  : "text-[var(--color-ink-muted)] hover:bg-[var(--color-surface-muted)] hover:text-[var(--color-ink)]"
              }`
            }
          >
            <Icon className="h-4 w-4 shrink-0" />
            {label}
            {badges[to]?.count > 0 && (
              <span
                aria-label={`${badges[to].count} ${badges[to].label}`}
                className="ml-auto inline-flex h-5 min-w-5 items-center justify-center rounded-full bg-[var(--color-brand)] px-1.5 text-[11px] font-semibold tabular-nums text-white"
              >
                {badges[to].count > 99 ? "99+" : badges[to].count}
              </span>
            )}
          </NavLink>
        ))}

        <div className="pt-4 mt-4 border-t border-[var(--color-border)]">
          <a
            href="/api/docs/"
            target="_blank"
            rel="noreferrer"
            className="flex items-center gap-3 rounded-lg px-3 py-2.5 text-sm font-medium text-[var(--color-ink-muted)] transition hover:bg-[var(--color-surface-muted)] hover:text-[var(--color-ink)]"
          >
            <BookOpen className="h-4 w-4 shrink-0" />
            API docs
          </a>
        </div>
      </nav>

      <div className="border-t border-[var(--color-border)] p-4 space-y-3">
        {user && (
          <div className="flex items-center justify-between gap-2">
            <div className="min-w-0">
              <div className="truncate text-sm font-medium text-[var(--color-ink)]">{user.name}</div>
              <div className="truncate text-xs text-[var(--color-ink-muted)]">{user.email}</div>
            </div>
            <RoleBadge role={user.role} />
          </div>
        )}
        <div className="flex items-center gap-2">
          <NavLink
            to="/profile"
            onClick={() => setSidebarOpen(false)}
            className="flex flex-1 items-center justify-center gap-2 rounded-lg border border-[var(--color-border)] px-3 py-2 text-xs font-medium text-[var(--color-ink)] transition hover:bg-[var(--color-surface-muted)]"
          >
            <UserCircle2 className="h-4 w-4" />
            Account
          </NavLink>
          <button
            type="button"
            onClick={handleLogout}
            className="flex flex-1 items-center justify-center gap-2 rounded-lg border border-[var(--color-border)] px-3 py-2 text-xs font-medium text-[var(--color-danger)] transition hover:bg-[var(--color-danger-soft)]"
          >
            <LogOut className="h-4 w-4" />
            Log out
          </button>
        </div>
      </div>
    </div>
  );

  return (
    <div className="flex min-h-screen bg-[var(--color-canvas)]">
      {/* Desktop sidebar */}
      <aside className="hidden w-64 shrink-0 lg:block sticky top-0 h-screen">{navContent}</aside>

      {/* Mobile drawer */}
      {sidebarOpen && (
        <div className="fixed inset-0 z-40 flex lg:hidden">
          <div
            className="fixed inset-0 bg-[#0f221b]/40"
            onClick={() => setSidebarOpen(false)}
            aria-hidden="true"
          />
          <aside className="relative z-50 w-72 max-w-[85vw] h-full">{navContent}</aside>
        </div>
      )}

      <div className="flex min-w-0 flex-1 flex-col">
        <header className="sticky top-0 z-20 flex items-center justify-between border-b border-[var(--color-border)] bg-white/95 px-4 py-3 backdrop-blur lg:hidden">
          <button
            type="button"
            onClick={() => setSidebarOpen(true)}
            aria-label="Open navigation"
            className="rounded-lg p-2 text-[var(--color-ink)] hover:bg-[var(--color-surface-muted)]"
          >
            <Menu className="h-5 w-5" />
          </button>
          <span className="font-display text-lg font-medium text-[var(--color-ink)]">Dawa Village</span>
          <div className="w-9" />
        </header>

        <main className="flex-1 px-4 py-6 sm:px-8 sm:py-8 max-w-7xl w-full mx-auto">
          <Outlet />
        </main>
      </div>
    </div>
  );
}
