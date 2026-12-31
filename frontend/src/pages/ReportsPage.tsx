import { useState } from "react";
import { useQuery } from "@tanstack/react-query";
import { Link } from "react-router-dom";
import {
  BarChart3,
  BedDouble,
  CalendarRange,
  DollarSign,
  Download,
  Printer,
  TrendingUp,
} from "lucide-react";
import { apiRequest, getAccessToken } from "../api/client";
import type { DashboardReport } from "../types";
import { AvailabilityBadge, floorLabel } from "../components/StatusBadge";

const RANGE_OPTIONS = [
  { value: "30", label: "Last 30 days" },
  { value: "90", label: "Last 90 days" },
  { value: "365", label: "Last 12 months" },
  { value: "all", label: "All time" },
];

function money(val: string | number): string {
  return `$${Number(val || 0).toLocaleString("en-US", {
    minimumFractionDigits: 2,
    maximumFractionDigits: 2,
  })}`;
}

export function ReportsPage() {
  const [days, setDays] = useState("30");
  const [exportStatus, setExportStatus] = useState("");
  const [exportSource, setExportSource] = useState("");
  const [exporting, setExporting] = useState(false);
  const [exportError, setExportError] = useState("");

  const { data, isLoading, error } = useQuery({
    queryKey: ["dashboard-reports", days],
    queryFn: () => apiRequest<DashboardReport>(`/api/v1/dashboard/reports/?days=${days}`),
  });

  const handleDownloadCsv = async () => {
    setExporting(true);
    setExportError("");
    try {
      const token = getAccessToken();
      const params = new URLSearchParams({ days });
      if (exportStatus) params.set("status", exportStatus);
      if (exportSource) params.set("source", exportSource);
      const res = await fetch(`/api/v1/dashboard/reports/export/?${params.toString()}`, {
        headers: token ? { Authorization: `Bearer ${token}` } : {},
      });
      if (!res.ok) throw new Error(`Export failed (${res.status})`);
      const blob = await res.blob();
      const url = URL.createObjectURL(blob);
      const a = document.createElement("a");
      a.href = url;
      a.download = `${["dawa-village-analytics", `${days}d`, exportStatus, exportSource].filter(Boolean).join("-")}.csv`;
      document.body.appendChild(a);
      a.click();
      a.remove();
      URL.revokeObjectURL(url);
    } catch (err) {
      setExportError(err instanceof Error ? err.message : "Could not export analytics CSV.");
    } finally {
      setExporting(false);
    }
  };

  if (isLoading) {
    return <div className="py-12 text-sm text-[var(--color-ink-muted)]">Loading analytics...</div>;
  }

  if (error || !data) {
    return (
      <div className="rounded-xl border border-[var(--color-danger-soft)] bg-white p-6 text-sm text-[var(--color-danger)]">
        Failed to load analytics. Please refresh the page.
      </div>
    );
  }

  const maxTrendRevenue = Math.max(...data.trend.map((p) => Number(p.revenue)), 1);
  const totalSourceCount = Math.max(
    data.by_source.reduce((sum, s) => sum + s.count, 0),
    1
  );

  return (
    <div className="space-y-6">
      {/* Header */}
      <div className="flex flex-wrap items-end justify-between gap-4 print:hidden">
        <div>
          <h1 className="font-display text-3xl sm:text-4xl font-medium text-[var(--color-ink)]">
            Analytics & income
          </h1>
          <p className="mt-1 text-sm text-[var(--color-ink-muted)]">
            Track revenue, occupancy, booking channels, and export ready-to-share analytics.
          </p>
        </div>

        <div className="flex flex-wrap items-center gap-2">
          <select
            aria-label="Analytics period"
            value={days}
            onChange={(e) => setDays(e.target.value)}
            className="rounded-lg border border-[var(--color-border)] bg-white px-3.5 py-2 text-sm font-medium text-[var(--color-ink)] focus:border-[var(--color-brand)] focus:outline-none"
          >
            {RANGE_OPTIONS.map((opt) => (
              <option key={opt.value} value={opt.value}>
                {opt.label}
              </option>
            ))}
          </select>

          <button
            type="button"
            onClick={() => window.print()}
            className="inline-flex items-center gap-1.5 rounded-lg border border-[var(--color-border)] bg-white px-3.5 py-2 text-sm font-medium text-[var(--color-ink)] hover:bg-[var(--color-surface-muted)]"
          >
            <Printer className="h-4 w-4" />
            Print / PDF
          </button>

          <select
            aria-label="Bookings to export by status"
            value={exportStatus}
            onChange={(e) => setExportStatus(e.target.value)}
            className="rounded-lg border border-[var(--color-border)] bg-white px-3.5 py-2 text-sm font-medium text-[var(--color-ink)] focus:border-[var(--color-brand)] focus:outline-none"
          >
            <option value="">Export: all statuses</option>
            <option value="open">Export: open</option>
            <option value="confirmed">Export: confirmed</option>
            <option value="cancelled">Export: cancelled</option>
          </select>
          <select
            aria-label="Bookings to export by source"
            value={exportSource}
            onChange={(e) => setExportSource(e.target.value)}
            className="rounded-lg border border-[var(--color-border)] bg-white px-3.5 py-2 text-sm font-medium text-[var(--color-ink)] focus:border-[var(--color-brand)] focus:outline-none"
          >
            <option value="">Export: all sources</option>
            <option value="manual">Export: manual</option>
            <option value="whatsapp">Export: WhatsApp</option>
          </select>

          <button
            type="button"
            disabled={exporting}
            onClick={handleDownloadCsv}
            className="inline-flex items-center gap-1.5 rounded-lg bg-[var(--color-brand)] px-4 py-2 text-sm font-medium text-white transition hover:bg-[var(--color-brand-hover)] disabled:opacity-60"
          >
            <Download className="h-4 w-4" />
            {exporting ? "Exporting..." : "Export CSV"}
          </button>
        </div>
      </div>

      {/* Print-only title */}
      <div className="hidden print:block border-b pb-3">
        <h1 className="font-display text-2xl font-semibold">Dawa Village — Financial & Booking Analytics</h1>
        <p className="text-sm text-[var(--color-ink-muted)]">
          Period: {data.range_label} {data.start_date ? `(${data.start_date} to ${data.end_date})` : `(up to ${data.end_date})`}
        </p>
      </div>

      {exportError && (
        <div className="rounded-lg bg-[var(--color-danger-soft)] px-4 py-3 text-sm text-[var(--color-danger)]">
          {exportError}
        </div>
      )}

      {/* KPI Grid */}
      <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
        <div className="rounded-xl border border-[var(--color-border)] bg-white p-5">
          <div className="flex items-center justify-between text-sm text-[var(--color-ink-muted)]">
            <span>Total income</span>
            <DollarSign className="h-4 w-4 text-[var(--color-brand)]" />
          </div>
          <div className="mt-3 text-3xl font-semibold tabular-nums text-[var(--color-ink)]">
            {money(data.total_revenue)}
          </div>
          <div className="mt-1 text-xs text-[var(--color-ink-muted)]">
            {money(data.confirmed_revenue)} confirmed · {money(data.open_revenue)} open
          </div>
        </div>

        <div className="rounded-xl border border-[var(--color-border)] bg-white p-5">
          <div className="flex items-center justify-between text-sm text-[var(--color-ink-muted)]">
            <span>Bookings</span>
            <CalendarRange className="h-4 w-4 text-[var(--color-brand)]" />
          </div>
          <div className="mt-3 text-3xl font-semibold tabular-nums text-[var(--color-ink)]">
            {data.bookings_total}
          </div>
          <div className="mt-1 text-xs text-[var(--color-ink-muted)]">
            {data.bookings_confirmed} confirmed · {data.bookings_open} open · {data.bookings_cancelled} cancelled
          </div>
        </div>

        <div className="rounded-xl border border-[var(--color-border)] bg-white p-5">
          <div className="flex items-center justify-between text-sm text-[var(--color-ink-muted)]">
            <span>Occupancy rate</span>
            <BedDouble className="h-4 w-4 text-[var(--color-brand)]" />
          </div>
          <div className="mt-3 text-3xl font-semibold tabular-nums text-[var(--color-ink)]">
            {data.occupancy_rate}%
          </div>
          <div className="mt-1 text-xs text-[var(--color-ink-muted)]">
            {data.total_room_nights} room-nights booked
          </div>
        </div>

        <div className="rounded-xl border border-[var(--color-border)] bg-white p-5">
          <div className="flex items-center justify-between text-sm text-[var(--color-ink-muted)]">
            <span>Avg booking value</span>
            <TrendingUp className="h-4 w-4 text-[var(--color-brand)]" />
          </div>
          <div className="mt-3 text-3xl font-semibold tabular-nums text-[var(--color-ink)]">
            {money(data.average_booking_value)}
          </div>
          <div className="mt-1 text-xs text-[var(--color-ink-muted)]">
            Avg stay {data.average_nights} nights · Cancel rate {data.cancellation_rate}%
          </div>
        </div>
      </div>

      {/* Trend & Source Row */}
      <div className="grid gap-6 lg:grid-cols-3">
        {/* Revenue & Bookings Trend */}
        <section className="lg:col-span-2 rounded-xl border border-[var(--color-border)] bg-white p-6">
          <div className="flex items-center justify-between gap-2 mb-5">
            <div>
              <h2 className="font-display text-xl font-medium text-[var(--color-ink)]">
                Income & booking trend
              </h2>
              <p className="text-xs text-[var(--color-ink-muted)]">{data.range_label} (excluding cancelled revenue)</p>
            </div>
            <BarChart3 className="h-5 w-5 text-[var(--color-brand)]" />
          </div>

          {data.trend.length === 0 ? (
            <div className="flex h-52 items-center justify-center rounded-lg border border-dashed border-[var(--color-border)] text-sm text-[var(--color-ink-muted)]">
              No bookings in this period yet. Income bars will appear automatically as guests book.
            </div>
          ) : (
            <div className="flex h-56 items-end gap-2 sm:gap-3 overflow-x-auto pb-2 pt-6">
              {data.trend.map((point) => {
                const rev = Number(point.revenue);
                const pct = Math.max((rev / maxTrendRevenue) * 100, point.bookings > 0 ? 8 : 0);
                return (
                  <div
                    key={point.period}
                    className="group flex min-w-[44px] flex-1 flex-col items-center justify-end h-full"
                    title={`${point.period}: ${money(rev)} · ${point.bookings} bookings (${point.cancelled} cancelled)`}
                  >
                    <div className="mb-1 text-[10px] font-medium tabular-nums text-[var(--color-ink-muted)] opacity-0 transition group-hover:opacity-100 whitespace-nowrap">
                      {money(rev)}
                    </div>
                    <div
                      className="w-full max-w-[48px] rounded-t-md bg-[var(--color-brand)] transition-all group-hover:bg-[var(--color-brand-hover)]"
                      style={{ height: `${pct}%` }}
                    />
                    <div className="mt-2 truncate text-[11px] text-[var(--color-ink-muted)]">
                      {point.period}
                    </div>
                  </div>
                );
              })}
            </div>
          )}
        </section>

        {/* Source Breakdown */}
        <section className="rounded-xl border border-[var(--color-border)] bg-white p-6 space-y-5">
          <div>
            <h2 className="font-display text-xl font-medium text-[var(--color-ink)]">
              Booking channels
            </h2>
            <p className="text-xs text-[var(--color-ink-muted)]">WhatsApp AI vs Manual desk</p>
          </div>

          <div className="space-y-4">
            {data.by_source.map((item) => {
              const pct = data.bookings_total ? Math.round((item.count / totalSourceCount) * 100) : 0;
              return (
                <div key={item.source} className="space-y-1.5">
                  <div className="flex items-center justify-between text-sm">
                    <span className="font-medium capitalize text-[var(--color-ink)]">
                      {item.source === "whatsapp" ? "WhatsApp AI" : "Manual"}
                    </span>
                    <span className="tabular-nums text-xs text-[var(--color-ink-muted)]">
                      {item.count} ({pct}%) · {money(item.revenue)}
                    </span>
                  </div>
                  <div className="h-2.5 w-full overflow-hidden rounded-full bg-[var(--color-surface-muted)]">
                    <div
                      className={`h-full rounded-full ${
                        item.source === "whatsapp" ? "bg-[var(--color-brand)]" : "bg-[#52796f]"
                      }`}
                      style={{ width: `${pct}%` }}
                    />
                  </div>
                </div>
              );
            })}
          </div>

          <div className="border-t border-[var(--color-border)] pt-4 space-y-2 text-xs text-[var(--color-ink-muted)]">
            <div className="flex justify-between">
              <span>Confirmed bookings</span>
              <span className="font-medium tabular-nums text-[var(--color-ink)]">{data.bookings_confirmed}</span>
            </div>
            <div className="flex justify-between">
              <span>Open / pending</span>
              <span className="font-medium tabular-nums text-[var(--color-ink)]">{data.bookings_open}</span>
            </div>
            <div className="flex justify-between">
              <span>Cancelled</span>
              <span className="font-medium tabular-nums text-[var(--color-danger)]">{data.bookings_cancelled}</span>
            </div>
          </div>
        </section>
      </div>

      {/* Room Performance Table */}
      <section className="rounded-xl border border-[var(--color-border)] bg-white">
        <div className="flex items-center justify-between border-b border-[var(--color-border)] px-6 py-4">
          <h2 className="font-display text-xl font-medium text-[var(--color-ink)]">
            Room performance
          </h2>
          <Link to="/rooms" className="text-sm font-medium text-[var(--color-brand)] hover:underline print:hidden">
            Manage rooms
          </Link>
        </div>

        <div className="overflow-x-auto">
          <table className="w-full text-left text-sm">
            <thead className="border-b border-[var(--color-border)] bg-[var(--color-canvas)] text-xs font-medium text-[var(--color-ink-muted)]">
              <tr>
                <th scope="col" className="px-6 py-3">Suite</th>
                <th scope="col" className="px-6 py-3">Floor</th>
                <th scope="col" className="px-6 py-3">Status</th>
                <th scope="col" className="px-6 py-3 text-right">Bookings</th>
                <th scope="col" className="px-6 py-3 text-right">Nights</th>
                <th scope="col" className="px-6 py-3 text-right">Estimated income</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-[var(--color-border)]">
              {data.room_performance.map((room) => (
                <tr key={room.room_id} className="hover:bg-[var(--color-canvas)]/60">
                  <td className="px-6 py-3.5 font-medium">
                    <Link to={`/rooms/${room.room_id}`} className="text-[var(--color-brand)] hover:underline">
                      {room.room_name}
                    </Link>
                  </td>
                  <td className="px-6 py-3.5 text-[var(--color-ink-muted)]">{floorLabel(room.floor)}</td>
                  <td className="px-6 py-3.5"><AvailabilityBadge status={room.availability_status} /></td>
                  <td className="px-6 py-3.5 text-right tabular-nums text-[var(--color-ink)]">{room.bookings_count}</td>
                  <td className="px-6 py-3.5 text-right tabular-nums text-[var(--color-ink)]">{room.nights_booked}</td>
                  <td className="px-6 py-3.5 text-right font-medium tabular-nums text-[var(--color-ink)]">
                    {money(room.revenue)}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </section>
    </div>
  );
}
