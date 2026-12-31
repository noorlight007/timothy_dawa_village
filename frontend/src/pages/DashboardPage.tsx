import { useQuery } from "@tanstack/react-query";
import { Link } from "react-router-dom";
import { BedDouble, CalendarCheck2, DollarSign, MessageCircle, Plus } from "lucide-react";
import { apiRequest } from "../api/client";
import type { DashboardStats } from "../types";
import { RoomAvailabilityBoard } from "../components/RoomAvailabilityBoard";
import { BookingSourceBadge, BookingStatusBadge } from "../components/StatusBadge";

export function DashboardPage() {
  const { data, isLoading, error } = useQuery({
    queryKey: ["dashboard-stats"],
    queryFn: () => apiRequest<DashboardStats>("/api/v1/dashboard/stats/"),
  });

  if (isLoading) {
    return <div className="py-12 text-sm text-[var(--color-ink-muted)]">Loading dashboard...</div>;
  }

  if (error || !data) {
    return (
      <div className="rounded-xl border border-[var(--color-danger-soft)] bg-white p-6 text-sm text-[var(--color-danger)]">
        Failed to load dashboard summary. Please refresh the page.
      </div>
    );
  }

  return (
    <div className="space-y-8">
      <div className="flex flex-wrap items-end justify-between gap-4">
        <div>
          <h1 className="font-display text-3xl sm:text-4xl font-medium text-[var(--color-ink)]">
            Villa overview
          </h1>
          <p className="mt-1 text-sm text-[var(--color-ink-muted)]">
            Live room inventory, active bookings, and WhatsApp concierge activity.
          </p>
        </div>
        <div className="flex flex-wrap items-center gap-3">
          <Link
            to="/reports"
            className="rounded-lg border border-[var(--color-border)] bg-white px-4 py-2 text-sm font-medium text-[var(--color-ink)] transition hover:bg-[var(--color-surface-muted)]"
          >
            Analytics & income
          </Link>
          <Link
            to="/rooms"
            className="rounded-lg border border-[var(--color-border)] bg-white px-4 py-2 text-sm font-medium text-[var(--color-ink)] transition hover:bg-[var(--color-surface-muted)]"
          >
            Manage rooms
          </Link>
          <Link
            to="/bookings?new=1"
            className="inline-flex items-center gap-2 rounded-lg bg-[var(--color-brand)] px-4 py-2 text-sm font-medium text-white transition hover:bg-[var(--color-brand-hover)]"
          >
            <Plus className="h-4 w-4" />
            New booking
          </Link>
        </div>
      </div>

      {/* KPI metrics */}
      <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
        <div className="rounded-xl border border-[var(--color-border)] bg-white p-5">
          <div className="flex items-center justify-between text-sm text-[var(--color-ink-muted)]">
            <span>Rooms</span>
            <BedDouble className="h-4 w-4 text-[var(--color-brand)]" />
          </div>
          <div className="mt-3 text-3xl font-semibold tabular-nums text-[var(--color-ink)]">
            {data.rooms_total}
          </div>
          <div className="mt-1 text-xs text-[var(--color-ink-muted)]">
            {data.rooms_open} open · {data.rooms_paused} paused
          </div>
        </div>

        <div className="rounded-xl border border-[var(--color-border)] bg-white p-5">
          <div className="flex items-center justify-between text-sm text-[var(--color-ink-muted)]">
            <span>Bookings</span>
            <CalendarCheck2 className="h-4 w-4 text-[var(--color-brand)]" />
          </div>
          <div className="mt-3 text-3xl font-semibold tabular-nums text-[var(--color-ink)]">
            {data.bookings_total}
          </div>
          <div className="mt-1 text-xs text-[var(--color-ink-muted)]">
            {data.bookings_open} open · {data.bookings_confirmed} confirmed · {data.bookings_cancelled} cancelled
          </div>
        </div>

        <div className="rounded-xl border border-[var(--color-border)] bg-white p-5">
          <div className="flex items-center justify-between text-sm text-[var(--color-ink-muted)]">
            <span>Active revenue</span>
            <DollarSign className="h-4 w-4 text-[var(--color-brand)]" />
          </div>
          <div className="mt-3 text-3xl font-semibold tabular-nums text-[var(--color-ink)]">
            ${Number(data.total_revenue).toLocaleString("en-US", { minimumFractionDigits: 2 })}
          </div>
          <div className="mt-1 text-xs text-[var(--color-ink-muted)]">
            Excludes cancelled bookings
          </div>
        </div>

        <Link
          to="/whatsapp"
          className="rounded-xl border border-[var(--color-border)] bg-white p-5 transition hover:border-[var(--color-brand)]"
        >
          <div className="flex items-center justify-between text-sm text-[var(--color-ink-muted)]">
            <span>WhatsApp guests</span>
            <MessageCircle className="h-4 w-4 text-[var(--color-brand)]" />
          </div>
          <div className="mt-3 text-3xl font-semibold tabular-nums text-[var(--color-ink)]">
            {data.whatsapp_contacts}
          </div>
          <div className="mt-1 text-xs text-[var(--color-ink-muted)]">
            {data.unread_messages} unread messages · Open inbox
          </div>
        </Link>
      </div>

      <RoomAvailabilityBoard />

      {/* Upcoming check-ins */}
      <section className="rounded-xl border border-[var(--color-border)] bg-white">
        <div className="flex items-center justify-between border-b border-[var(--color-border)] px-6 py-4">
          <h2 className="font-display text-xl font-medium text-[var(--color-ink)]">
            Upcoming check-ins
          </h2>
          <Link to="/bookings" className="text-sm font-medium text-[var(--color-brand)] hover:underline">
            View all bookings
          </Link>
        </div>
        {data.upcoming_check_ins.length === 0 ? (
          <div className="px-6 py-10 text-center text-sm text-[var(--color-ink-muted)]">
            No upcoming check-ins scheduled yet. Create a manual booking or wait for WhatsApp inquiries.
          </div>
        ) : (
          <div className="overflow-x-auto">
            <table className="w-full text-left text-sm">
              <thead className="border-b border-[var(--color-border)] bg-[var(--color-canvas)] text-xs font-medium text-[var(--color-ink-muted)]">
                <tr>
                  <th scope="col" className="px-6 py-3">Booking</th>
                  <th scope="col" className="px-6 py-3">Guest</th>
                  <th scope="col" className="px-6 py-3">Check-in</th>
                  <th scope="col" className="px-6 py-3">Rooms</th>
                  <th scope="col" className="px-6 py-3">Status</th>
                  <th scope="col" className="px-6 py-3 text-right">Total</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-[var(--color-border)]">
                {data.upcoming_check_ins.map((bk) => (
                  <tr key={bk.id} className="hover:bg-[var(--color-canvas)]/60">
                    <td className="px-6 py-3.5 font-medium">
                      <Link to={`/bookings/${bk.id}`} className="text-[var(--color-brand)] hover:underline">
                        {bk.id}
                      </Link>
                    </td>
                    <td className="px-6 py-3.5 text-[var(--color-ink)]">{bk.guest_name}</td>
                    <td className="px-6 py-3.5 tabular-nums text-[var(--color-ink-muted)]">{bk.check_in}</td>
                    <td className="px-6 py-3.5 text-[var(--color-ink)]">{bk.room_names.join(", ")}</td>
                    <td className="px-6 py-3.5"><BookingStatusBadge status={bk.status} /></td>
                    <td className="px-6 py-3.5 text-right tabular-nums text-[var(--color-ink)]">
                      {bk.total_price ? `$${bk.total_price}` : "—"}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </section>

      {/* Recent bookings */}
      <section className="rounded-xl border border-[var(--color-border)] bg-white">
        <div className="border-b border-[var(--color-border)] px-6 py-4">
          <h2 className="font-display text-xl font-medium text-[var(--color-ink)]">
            Recent bookings
          </h2>
        </div>
        {data.recent_bookings.length === 0 ? (
          <div className="px-6 py-10 text-center text-sm text-[var(--color-ink-muted)]">
            No bookings recorded yet.
          </div>
        ) : (
          <div className="overflow-x-auto">
            <table className="w-full text-left text-sm">
              <thead className="border-b border-[var(--color-border)] bg-[var(--color-canvas)] text-xs font-medium text-[var(--color-ink-muted)]">
                <tr>
                  <th scope="col" className="px-6 py-3">Booking</th>
                  <th scope="col" className="px-6 py-3">Guest</th>
                  <th scope="col" className="px-6 py-3">Dates</th>
                  <th scope="col" className="px-6 py-3">Source</th>
                  <th scope="col" className="px-6 py-3">Status</th>
                  <th scope="col" className="px-6 py-3 text-right">Total</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-[var(--color-border)]">
                {data.recent_bookings.map((bk) => (
                  <tr key={bk.id} className="hover:bg-[var(--color-canvas)]/60">
                    <td className="px-6 py-3.5 font-medium">
                      <Link to={`/bookings/${bk.id}`} className="text-[var(--color-brand)] hover:underline">
                        {bk.id}
                      </Link>
                    </td>
                    <td className="px-6 py-3.5">
                      <div className="text-[var(--color-ink)]">{bk.guest_name}</div>
                      <div className="text-xs text-[var(--color-ink-muted)]">{bk.contact_number}</div>
                    </td>
                    <td className="px-6 py-3.5 tabular-nums text-[var(--color-ink-muted)]">
                      {bk.check_in} to {bk.check_out}
                    </td>
                    <td className="px-6 py-3.5"><BookingSourceBadge source={bk.source} /></td>
                    <td className="px-6 py-3.5"><BookingStatusBadge status={bk.status} /></td>
                    <td className="px-6 py-3.5 text-right tabular-nums text-[var(--color-ink)]">
                      {bk.total_price ? `$${bk.total_price}` : "—"}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </section>
    </div>
  );
}
