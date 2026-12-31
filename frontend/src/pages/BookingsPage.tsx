import { useEffect, useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Link, useSearchParams } from "react-router-dom";
import { Eye, Pencil, Plus, Search, Trash2 } from "lucide-react";
import { apiRequest } from "../api/client";
import type { Booking, PaginatedResponse } from "../types";
import { BookingFormModal } from "../components/BookingFormModal";
import { ConfirmDialog } from "../components/ConfirmDialog";
import { BookingSourceBadge, BookingStatusBadge } from "../components/StatusBadge";

export function BookingsPage() {
  const queryClient = useQueryClient();
  const [searchParams, setSearchParams] = useSearchParams();
  const [search, setSearch] = useState("");
  const [statusFilter, setStatusFilter] = useState("");
  const [sourceFilter, setSourceFilter] = useState("");
  const [modalOpen, setModalOpen] = useState(false);
  const [editingBooking, setEditingBooking] = useState<Booking | null>(null);
  const [deletingBooking, setDeletingBooking] = useState<Booking | null>(null);
  const [actionError, setActionError] = useState("");

  useEffect(() => {
    if (searchParams.get("new") === "1") {
      setEditingBooking(null);
      setModalOpen(true);
      searchParams.delete("new");
      setSearchParams(searchParams, { replace: true });
    }
  }, [searchParams, setSearchParams]);

  const params = new URLSearchParams({ page_size: "100" });
  if (search.trim()) params.set("search", search.trim());
  if (statusFilter) params.set("status", statusFilter);
  if (sourceFilter) params.set("source", sourceFilter);

  const { data, isLoading } = useQuery({
    queryKey: ["bookings", search, statusFilter, sourceFilter],
    queryFn: () => apiRequest<PaginatedResponse<Booking>>(`/api/v1/bookings/?${params.toString()}`),
  });

  const deleteMutation = useMutation({
    mutationFn: (bookingId: string) => apiRequest(`/api/v1/bookings/${bookingId}/`, { method: "DELETE" }),
    onSuccess: () => {
      setDeletingBooking(null);
      setActionError("");
      queryClient.invalidateQueries({ queryKey: ["bookings"] });
      queryClient.invalidateQueries({ queryKey: ["dashboard-stats"] });
      queryClient.invalidateQueries({ queryKey: ["rooms"] });
    },
    onError: (err) => {
      setDeletingBooking(null);
      setActionError(err instanceof Error ? err.message : "Could not delete booking.");
    },
  });

  const bookings = data?.results ?? [];

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-end justify-between gap-4">
        <div>
          <h1 className="font-display text-3xl sm:text-4xl font-medium text-[var(--color-ink)]">
            Bookings
          </h1>
          <p className="mt-1 text-sm text-[var(--color-ink-muted)]">
            Track WhatsApp and manual reservations, check dates, update stays, or remove entries.
          </p>
        </div>
        <button
          type="button"
          onClick={() => {
            setEditingBooking(null);
            setModalOpen(true);
          }}
          className="inline-flex items-center gap-2 rounded-lg bg-[var(--color-brand)] px-4 py-2 text-sm font-medium text-white transition hover:bg-[var(--color-brand-hover)]"
        >
          <Plus className="h-4 w-4" />
          New booking
        </button>
      </div>

      {actionError && (
        <div className="rounded-lg bg-[var(--color-danger-soft)] px-4 py-3 text-sm text-[var(--color-danger)]">
          {actionError}
        </div>
      )}

      <div className="flex flex-wrap items-center gap-3">
        <div className="relative flex-1 min-w-[220px] max-w-sm">
          <Search className="pointer-events-none absolute left-3 top-1/2 h-4 w-4 -translate-y-1/2 text-[var(--color-ink-muted)]" />
          <input
            type="search"
            value={search}
            onChange={(e) => setSearch(e.target.value)}
            placeholder="Search ID, guest, phone, or room..."
            className="w-full rounded-lg border border-[var(--color-border)] bg-white py-2 pl-9 pr-3 text-sm focus:border-[var(--color-brand)] focus:outline-none"
          />
        </div>
        <select
          aria-label="Filter by status"
          value={statusFilter}
          onChange={(e) => setStatusFilter(e.target.value)}
          className="rounded-lg border border-[var(--color-border)] bg-white px-3 py-2 text-sm focus:border-[var(--color-brand)] focus:outline-none"
        >
          <option value="">All statuses</option>
          <option value="open">Open</option>
          <option value="confirmed">Confirmed</option>
          <option value="cancelled">Cancelled</option>
        </select>
        <select
          aria-label="Filter by source"
          value={sourceFilter}
          onChange={(e) => setSourceFilter(e.target.value)}
          className="rounded-lg border border-[var(--color-border)] bg-white px-3 py-2 text-sm focus:border-[var(--color-brand)] focus:outline-none"
        >
          <option value="">All sources</option>
          <option value="whatsapp">WhatsApp</option>
          <option value="manual">Manual</option>
        </select>
      </div>

      {isLoading ? (
        <div className="py-12 text-sm text-[var(--color-ink-muted)]">Loading bookings...</div>
      ) : bookings.length === 0 ? (
        <div className="rounded-xl border border-[var(--color-border)] bg-white px-6 py-12 text-center">
          <p className="text-sm text-[var(--color-ink-muted)]">
            No bookings found. Create a manual booking to reserve available suites.
          </p>
        </div>
      ) : (
        <div className="overflow-x-auto rounded-xl border border-[var(--color-border)] bg-white">
          <table className="w-full text-left text-sm">
            <thead className="border-b border-[var(--color-border)] bg-[var(--color-canvas)] text-xs font-medium text-[var(--color-ink-muted)]">
              <tr>
                <th scope="col" className="px-6 py-3">ID</th>
                <th scope="col" className="px-6 py-3">Guest</th>
                <th scope="col" className="px-6 py-3">Stay</th>
                <th scope="col" className="px-6 py-3">Rooms</th>
                <th scope="col" className="px-6 py-3">Source</th>
                <th scope="col" className="px-6 py-3">Status</th>
                <th scope="col" className="px-6 py-3 text-right">Total</th>
                <th scope="col" className="px-6 py-3 text-right">Actions</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-[var(--color-border)]">
              {bookings.map((bk) => (
                <tr key={bk.id} className="hover:bg-[var(--color-canvas)]/50">
                  <td className="px-6 py-4 font-medium tabular-nums">
                    <Link to={`/bookings/${bk.id}`} className="text-[var(--color-brand)] hover:underline">
                      {bk.id}
                    </Link>
                  </td>
                  <td className="px-6 py-4">
                    <div className="font-medium text-[var(--color-ink)]">{bk.guest_name}</div>
                    <div className="text-xs text-[var(--color-ink-muted)]">{bk.contact_number}</div>
                  </td>
                  <td className="px-6 py-4 tabular-nums">
                    <div className="text-[var(--color-ink)]">{bk.check_in} to {bk.check_out}</div>
                    <div className="text-xs text-[var(--color-ink-muted)]">
                      {bk.nights} night{bk.nights === 1 ? "" : "s"} · {bk.adults} adult{bk.adults === 1 ? "" : "s"}
                      {bk.children > 0 ? `, ${bk.children} child` : ""}
                    </div>
                  </td>
                  <td className="px-6 py-4 text-[var(--color-ink)]">{bk.room_names.join(", ")}</td>
                  <td className="px-6 py-4"><BookingSourceBadge source={bk.source} /></td>
                  <td className="px-6 py-4"><BookingStatusBadge status={bk.status} /></td>
                  <td className="px-6 py-4 text-right tabular-nums font-medium text-[var(--color-ink)]">
                    {bk.total_price ? `$${bk.total_price}` : "—"}
                  </td>
                  <td className="px-6 py-4">
                    <div className="flex items-center justify-end gap-1.5">
                      <Link
                        to={`/bookings/${bk.id}`}
                        aria-label={`View booking ${bk.id}`}
                        className="rounded-lg p-1.5 text-[var(--color-ink-muted)] hover:bg-[var(--color-surface-muted)] hover:text-[var(--color-ink)]"
                      >
                        <Eye className="h-4 w-4" />
                      </Link>
                      <button
                        type="button"
                        onClick={() => {
                          setEditingBooking(bk);
                          setModalOpen(true);
                        }}
                        aria-label={`Edit booking ${bk.id}`}
                        className="rounded-lg p-1.5 text-[var(--color-ink-muted)] hover:bg-[var(--color-surface-muted)] hover:text-[var(--color-ink)]"
                      >
                        <Pencil className="h-4 w-4" />
                      </button>
                      <button
                        type="button"
                        onClick={() => setDeletingBooking(bk)}
                        aria-label={`Delete booking ${bk.id}`}
                        className="rounded-lg p-1.5 text-[var(--color-danger)] hover:bg-[var(--color-danger-soft)]"
                      >
                        <Trash2 className="h-4 w-4" />
                      </button>
                    </div>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}

      <BookingFormModal
        open={modalOpen}
        booking={editingBooking}
        onClose={() => setModalOpen(false)}
        onSaved={() => {
          queryClient.invalidateQueries({ queryKey: ["bookings"] });
          queryClient.invalidateQueries({ queryKey: ["dashboard-stats"] });
          queryClient.invalidateQueries({ queryKey: ["rooms"] });
        }}
      />

      <ConfirmDialog
        open={Boolean(deletingBooking)}
        title={`Delete booking ${deletingBooking?.id}?`}
        message="This permanently deletes the booking record and frees any occupied room nights immediately."
        confirmLabel="Delete booking"
        loading={deleteMutation.isPending}
        onConfirm={() => deletingBooking && deleteMutation.mutate(deletingBooking.id)}
        onClose={() => setDeletingBooking(null)}
      />
    </div>
  );
}
