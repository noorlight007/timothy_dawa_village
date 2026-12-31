import { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Link, useNavigate, useParams } from "react-router-dom";
import { ArrowLeft, Ban, Pencil, Trash2 } from "lucide-react";
import { apiRequest } from "../api/client";
import type { Booking } from "../types";
import { BookingFormModal } from "../components/BookingFormModal";
import { ConfirmDialog } from "../components/ConfirmDialog";
import { BookingSourceBadge, BookingStatusBadge } from "../components/StatusBadge";

export function BookingDetailPage() {
  const { id } = useParams<{ id: string }>();
  const navigate = useNavigate();
  const queryClient = useQueryClient();
  const [editOpen, setEditOpen] = useState(false);
  const [cancelOpen, setCancelOpen] = useState(false);
  const [deleteOpen, setDeleteOpen] = useState(false);

  const { data: booking, isLoading, error } = useQuery({
    queryKey: ["booking", id],
    queryFn: () => apiRequest<Booking>(`/api/v1/bookings/${id}/`),
    enabled: Boolean(id),
  });

  const cancelMutation = useMutation({
    mutationFn: () => apiRequest<Booking>(`/api/v1/bookings/${id}/cancel/`, { method: "POST" }),
    onSuccess: (updated) => {
      setCancelOpen(false);
      queryClient.setQueryData(["booking", id], updated);
      queryClient.invalidateQueries({ queryKey: ["bookings"] });
      queryClient.invalidateQueries({ queryKey: ["dashboard-stats"] });
      queryClient.invalidateQueries({ queryKey: ["rooms"] });
    },
  });

  const deleteMutation = useMutation({
    mutationFn: () => apiRequest(`/api/v1/bookings/${id}/`, { method: "DELETE" }),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ["bookings"] });
      queryClient.invalidateQueries({ queryKey: ["dashboard-stats"] });
      queryClient.invalidateQueries({ queryKey: ["rooms"] });
      navigate("/bookings");
    },
  });

  if (isLoading) return <div className="py-12 text-sm text-[var(--color-ink-muted)]">Loading booking...</div>;
  if (error || !booking) {
    return (
      <div className="rounded-xl border border-[var(--color-border)] bg-white p-6 text-sm text-[var(--color-danger)]">
        Booking not found. <Link to="/bookings" className="underline">Return to bookings</Link>
      </div>
    );
  }

  return (
    <div className="space-y-6">
      <Link
        to="/bookings"
        className="inline-flex items-center gap-1.5 text-sm font-medium text-[var(--color-ink-muted)] hover:text-[var(--color-brand)]"
      >
        <ArrowLeft className="h-4 w-4" />
        Back to bookings
      </Link>

      <div className="flex flex-wrap items-start justify-between gap-4">
        <div>
          <div className="flex flex-wrap items-center gap-3">
            <h1 className="font-display text-3xl sm:text-4xl font-medium text-[var(--color-ink)]">
              Booking {booking.id}
            </h1>
            <BookingStatusBadge status={booking.status} />
            <BookingSourceBadge source={booking.source} />
          </div>
          <p className="mt-1 text-sm text-[var(--color-ink-muted)]">
            {booking.guest_name} · {booking.contact_number}
          </p>
        </div>

        <div className="flex flex-wrap items-center gap-2">
          <button
            type="button"
            onClick={() => setEditOpen(true)}
            className="inline-flex items-center gap-1.5 rounded-lg bg-[var(--color-brand)] px-4 py-2 text-sm font-medium text-white hover:bg-[var(--color-brand-hover)]"
          >
            <Pencil className="h-4 w-4" />
            Edit
          </button>
          {booking.status !== "cancelled" && (
            <button
              type="button"
              onClick={() => setCancelOpen(true)}
              className="inline-flex items-center gap-1.5 rounded-lg border border-[var(--color-border)] bg-white px-4 py-2 text-sm font-medium text-[var(--color-amber-ink)] hover:bg-[var(--color-amber-soft)]"
            >
              <Ban className="h-4 w-4" />
              Cancel stay
            </button>
          )}
          <button
            type="button"
            onClick={() => setDeleteOpen(true)}
            className="inline-flex items-center gap-1.5 rounded-lg border border-[var(--color-danger-soft)] bg-white px-4 py-2 text-sm font-medium text-[var(--color-danger)] hover:bg-[var(--color-danger-soft)]"
          >
            <Trash2 className="h-4 w-4" />
            Delete
          </button>
        </div>
      </div>

      <div className="grid gap-6 lg:grid-cols-3">
        <div className="lg:col-span-2 space-y-6">
          <section className="rounded-xl border border-[var(--color-border)] bg-white p-6">
            <h2 className="font-display text-xl font-medium text-[var(--color-ink)] mb-4">
              Reservation details
            </h2>
            <dl className="grid gap-4 sm:grid-cols-2 text-sm">
              <div>
                <dt className="text-[var(--color-ink-muted)]">Guest name</dt>
                <dd className="mt-0.5 font-medium text-[var(--color-ink)]">{booking.guest_name}</dd>
              </div>
              <div>
                <dt className="text-[var(--color-ink-muted)]">Contact number</dt>
                <dd className="mt-0.5 font-medium text-[var(--color-ink)]">{booking.contact_number}</dd>
              </div>
              <div>
                <dt className="text-[var(--color-ink-muted)]">Check-in</dt>
                <dd className="mt-0.5 font-medium tabular-nums text-[var(--color-ink)]">{booking.check_in}</dd>
              </div>
              <div>
                <dt className="text-[var(--color-ink-muted)]">Check-out</dt>
                <dd className="mt-0.5 font-medium tabular-nums text-[var(--color-ink)]">{booking.check_out}</dd>
              </div>
              <div>
                <dt className="text-[var(--color-ink-muted)]">Duration</dt>
                <dd className="mt-0.5 font-medium text-[var(--color-ink)]">
                  {booking.nights} night{booking.nights === 1 ? "" : "s"}
                </dd>
              </div>
              <div>
                <dt className="text-[var(--color-ink-muted)]">Guests</dt>
                <dd className="mt-0.5 font-medium text-[var(--color-ink)]">
                  {booking.adults} adult{booking.adults === 1 ? "" : "s"}, {booking.children} child
                  {booking.children === 1 ? "" : "ren"}
                </dd>
              </div>
              <div className="sm:col-span-2">
                <dt className="text-[var(--color-ink-muted)]">Reserved suites</dt>
                <dd className="mt-1.5 flex flex-wrap gap-2">
                  {booking.rooms.map((r) => (
                    <Link
                      key={r.id}
                      to={`/rooms/${r.id}`}
                      className="rounded-lg border border-[var(--color-border)] bg-[var(--color-canvas)] px-3 py-1.5 text-xs font-medium text-[var(--color-ink)] hover:border-[var(--color-brand)]"
                    >
                      {r.room_name} {r.price_per_night ? `($${r.price_per_night}/night)` : ""}
                    </Link>
                  ))}
                </dd>
              </div>
            </dl>
          </section>

          <section className="rounded-xl border border-[var(--color-border)] bg-white p-6 space-y-4">
            <h2 className="font-display text-xl font-medium text-[var(--color-ink)]">Guest notes</h2>
            <div className="space-y-3 text-sm">
              <div>
                <div className="text-[var(--color-ink-muted)]">Special requests</div>
                <p className="mt-0.5 text-[var(--color-ink)]">{booking.special_requests || "None"}</p>
              </div>
              <div>
                <div className="text-[var(--color-ink-muted)]">Dining preferences</div>
                <p className="mt-0.5 text-[var(--color-ink)]">{booking.dining_preferences || "None"}</p>
              </div>
              <div>
                <div className="text-[var(--color-ink-muted)]">Allergies / dietary restrictions</div>
                <p className="mt-0.5 text-[var(--color-ink)]">{booking.allergies || "None"}</p>
              </div>
            </div>
          </section>
        </div>

        <aside className="rounded-xl border border-[var(--color-border)] bg-white p-6 space-y-4 h-fit">
          <h2 className="font-display text-xl font-medium text-[var(--color-ink)]">Summary</h2>
          <div className="flex items-baseline justify-between border-b border-[var(--color-border)] pb-4">
            <span className="text-sm text-[var(--color-ink-muted)]">Total price</span>
            <span className="text-2xl font-semibold tabular-nums text-[var(--color-ink)]">
              {booking.total_price ? `$${booking.total_price}` : "Unset"}
            </span>
          </div>
          <dl className="space-y-2.5 text-xs text-[var(--color-ink-muted)]">
            <div className="flex justify-between">
              <dt>Created by</dt>
              <dd className="text-[var(--color-ink)]">
                {booking.created_by_admin_name || (booking.source === "whatsapp" ? "WhatsApp bot" : "System")}
              </dd>
            </div>
            {booking.whatsapp_number && (
              <div className="flex justify-between">
                <dt>WhatsApp sender</dt>
                <dd className="text-[var(--color-ink)]">{booking.whatsapp_number}</dd>
              </div>
            )}
            <div className="flex justify-between">
              <dt>Created at</dt>
              <dd className="text-[var(--color-ink)]">{new Date(booking.created_at).toLocaleString()}</dd>
            </div>
            <div className="flex justify-between">
              <dt>Last updated</dt>
              <dd className="text-[var(--color-ink)]">{new Date(booking.updated_at).toLocaleString()}</dd>
            </div>
          </dl>
        </aside>
      </div>

      <BookingFormModal
        open={editOpen}
        booking={booking}
        onClose={() => setEditOpen(false)}
        onSaved={(updated) => {
          queryClient.setQueryData(["booking", id], updated);
          queryClient.invalidateQueries({ queryKey: ["bookings"] });
          queryClient.invalidateQueries({ queryKey: ["dashboard-stats"] });
        }}
      />

      <ConfirmDialog
        open={cancelOpen}
        title={`Cancel booking ${booking.id}?`}
        message="This marks the booking as cancelled and immediately frees its reserved room nights."
        confirmLabel="Cancel booking"
        destructive={false}
        loading={cancelMutation.isPending}
        onConfirm={() => cancelMutation.mutate()}
        onClose={() => setCancelOpen(false)}
      />

      <ConfirmDialog
        open={deleteOpen}
        title={`Delete booking ${booking.id}?`}
        message="This permanently removes the booking from the database. This action cannot be undone."
        confirmLabel="Delete booking"
        loading={deleteMutation.isPending}
        onConfirm={() => deleteMutation.mutate()}
        onClose={() => setDeleteOpen(false)}
      />
    </div>
  );
}
