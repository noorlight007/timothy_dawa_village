import { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Link } from "react-router-dom";
import { Eye, Pause, Pencil, Play, Plus, Search, Trash2, Users } from "lucide-react";
import { apiRequest } from "../api/client";
import type { PaginatedResponse, Room } from "../types";
import { ConfirmDialog } from "../components/ConfirmDialog";
import { RoomFormModal } from "../components/RoomFormModal";
import { AvailabilityBadge, floorLabel } from "../components/StatusBadge";

export function RoomsPage() {
  const queryClient = useQueryClient();
  const [search, setSearch] = useState("");
  const [floorFilter, setFloorFilter] = useState("");
  const [statusFilter, setStatusFilter] = useState("");
  const [modalOpen, setModalOpen] = useState(false);
  const [editingRoom, setEditingRoom] = useState<Room | null>(null);
  const [deletingRoom, setDeletingRoom] = useState<Room | null>(null);
  const [actionError, setActionError] = useState("");

  const queryParams = new URLSearchParams({ page_size: "100" });
  if (search.trim()) queryParams.set("search", search.trim());
  if (floorFilter) queryParams.set("floor", floorFilter);
  if (statusFilter) queryParams.set("availability_status", statusFilter);

  const { data, isLoading } = useQuery({
    queryKey: ["rooms", search, floorFilter, statusFilter],
    queryFn: () => apiRequest<PaginatedResponse<Room>>(`/api/v1/rooms/?${queryParams.toString()}`),
  });

  const toggleAvailability = useMutation({
    mutationFn: (room: Room) =>
      apiRequest<Room>(`/api/v1/rooms/${room.id}/availability/`, {
        method: "PATCH",
        body: JSON.stringify({
          availability_status: room.availability_status === "open" ? "paused" : "open",
        }),
      }),
    onSuccess: () => {
      setActionError("");
      queryClient.invalidateQueries({ queryKey: ["rooms"] });
      queryClient.invalidateQueries({ queryKey: ["dashboard-stats"] });
    },
    onError: (err) => setActionError(err instanceof Error ? err.message : "Could not update availability."),
  });

  const deleteMutation = useMutation({
    mutationFn: (roomId: number) => apiRequest(`/api/v1/rooms/${roomId}/`, { method: "DELETE" }),
    onSuccess: () => {
      setDeletingRoom(null);
      setActionError("");
      queryClient.invalidateQueries({ queryKey: ["rooms"] });
      queryClient.invalidateQueries({ queryKey: ["dashboard-stats"] });
    },
    onError: (err) => {
      setDeletingRoom(null);
      setActionError(err instanceof Error ? err.message : "Could not delete room.");
    },
  });

  const rooms = data?.results ?? [];

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-end justify-between gap-4">
        <div>
          <h1 className="font-display text-3xl sm:text-4xl font-medium text-[var(--color-ink)]">
            Rooms
          </h1>
          <p className="mt-1 text-sm text-[var(--color-ink-muted)]">
            Create suites, update rates, toggle availability open or paused, and manage photos.
          </p>
        </div>
        <button
          type="button"
          onClick={() => {
            setEditingRoom(null);
            setModalOpen(true);
          }}
          className="inline-flex items-center gap-2 rounded-lg bg-[var(--color-brand)] px-4 py-2 text-sm font-medium text-white transition hover:bg-[var(--color-brand-hover)]"
        >
          <Plus className="h-4 w-4" />
          Add room
        </button>
      </div>

      {actionError && (
        <div className="rounded-lg bg-[var(--color-danger-soft)] px-4 py-3 text-sm text-[var(--color-danger)]">
          {actionError}
        </div>
      )}

      {/* Filters */}
      <div className="flex flex-wrap items-center gap-3">
        <div className="relative flex-1 min-w-[220px] max-w-sm">
          <Search className="pointer-events-none absolute left-3 top-1/2 h-4 w-4 -translate-y-1/2 text-[var(--color-ink-muted)]" />
          <input
            type="search"
            value={search}
            onChange={(e) => setSearch(e.target.value)}
            placeholder="Search rooms..."
            className="w-full rounded-lg border border-[var(--color-border)] bg-white py-2 pl-9 pr-3 text-sm focus:border-[var(--color-brand)] focus:outline-none"
          />
        </div>
        <select
          aria-label="Filter by floor"
          value={floorFilter}
          onChange={(e) => setFloorFilter(e.target.value)}
          className="rounded-lg border border-[var(--color-border)] bg-white px-3 py-2 text-sm focus:border-[var(--color-brand)] focus:outline-none"
        >
          <option value="">All floors</option>
          <option value="ground_floor">Ground floor</option>
          <option value="first_floor">First floor</option>
        </select>
        <select
          aria-label="Filter by availability"
          value={statusFilter}
          onChange={(e) => setStatusFilter(e.target.value)}
          className="rounded-lg border border-[var(--color-border)] bg-white px-3 py-2 text-sm focus:border-[var(--color-brand)] focus:outline-none"
        >
          <option value="">All statuses</option>
          <option value="open">Open</option>
          <option value="paused">Paused</option>
        </select>
      </div>

      {isLoading ? (
        <div className="py-12 text-sm text-[var(--color-ink-muted)]">Loading rooms...</div>
      ) : rooms.length === 0 ? (
        <div className="rounded-xl border border-[var(--color-border)] bg-white px-6 py-12 text-center">
          <p className="text-sm text-[var(--color-ink-muted)]">No rooms match your current filters.</p>
        </div>
      ) : (
        <div className="overflow-x-auto rounded-xl border border-[var(--color-border)] bg-white">
          <table className="w-full text-left text-sm">
            <thead className="border-b border-[var(--color-border)] bg-[var(--color-canvas)] text-xs font-medium text-[var(--color-ink-muted)]">
              <tr>
                <th scope="col" className="px-6 py-3">Suite</th>
                <th scope="col" className="px-6 py-3">Floor</th>
                <th scope="col" className="px-6 py-3">Rate / night</th>
                <th scope="col" className="px-6 py-3">Capacity</th>
                <th scope="col" className="px-6 py-3">Availability</th>
                <th scope="col" className="px-6 py-3">Active stays</th>
                <th scope="col" className="px-6 py-3 text-right">Actions</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-[var(--color-border)]">
              {rooms.map((room) => (
                <tr key={room.id} className="hover:bg-[var(--color-canvas)]/50">
                  <td className="px-6 py-4">
                    <div className="flex items-center gap-3">
                      {room.images?.[0] ? (
                        <Link to={`/rooms/${room.id}`} className="shrink-0">
                          <img
                            src={room.images[0]}
                            alt={room.room_name}
                            className="h-11 w-14 rounded-lg object-cover border border-[var(--color-border)] bg-[var(--color-canvas)]"
                          />
                        </Link>
                      ) : (
                        <div className="flex h-11 w-14 shrink-0 items-center justify-center rounded-lg border border-dashed border-[var(--color-border)] bg-[var(--color-canvas)] text-[10px] text-[var(--color-ink-muted)]">
                          No photo
                        </div>
                      )}
                      <div className="min-w-0">
                        <Link
                          to={`/rooms/${room.id}`}
                          className="font-medium text-[var(--color-ink)] hover:text-[var(--color-brand)] hover:underline"
                        >
                          {room.room_name}
                        </Link>
                        {room.description && (
                          <div className="mt-0.5 max-w-xs truncate text-xs text-[var(--color-ink-muted)]">
                            {room.description}
                          </div>
                        )}
                      </div>
                    </div>
                  </td>
                  <td className="px-6 py-4 text-[var(--color-ink-muted)]">{floorLabel(room.floor)}</td>
                  <td className="px-6 py-4 tabular-nums font-medium text-[var(--color-ink)]">
                    {room.price_per_night ? `$${room.price_per_night}` : "Unset"}
                  </td>
                  <td className="px-6 py-4 text-[var(--color-ink-muted)]">
                    <span className="inline-flex items-center gap-1">
                      <Users className="h-3.5 w-3.5" />
                      {room.max_guests}
                    </span>
                  </td>
                  <td className="px-6 py-4">
                    <AvailabilityBadge status={room.availability_status} />
                  </td>
                  <td className="px-6 py-4 tabular-nums text-[var(--color-ink-muted)]">
                    {room.active_bookings_count}
                  </td>
                  <td className="px-6 py-4">
                    <div className="flex items-center justify-end gap-1.5">
                      <button
                        type="button"
                        onClick={() => toggleAvailability.mutate(room)}
                        title={room.availability_status === "open" ? "Pause room" : "Reopen room"}
                        className="inline-flex items-center gap-1 rounded-lg border border-[var(--color-border)] bg-white px-2.5 py-1.5 text-xs font-medium text-[var(--color-ink)] transition hover:bg-[var(--color-surface-muted)]"
                      >
                        {room.availability_status === "open" ? (
                          <>
                            <Pause className="h-3.5 w-3.5" />
                            Pause
                          </>
                        ) : (
                          <>
                            <Play className="h-3.5 w-3.5" />
                            Open
                          </>
                        )}
                      </button>
                      <Link
                        to={`/rooms/${room.id}`}
                        aria-label={`View ${room.room_name}`}
                        className="rounded-lg p-1.5 text-[var(--color-ink-muted)] hover:bg-[var(--color-surface-muted)] hover:text-[var(--color-ink)]"
                      >
                        <Eye className="h-4 w-4" />
                      </Link>
                      <button
                        type="button"
                        onClick={() => {
                          setEditingRoom(room);
                          setModalOpen(true);
                        }}
                        aria-label={`Edit ${room.room_name}`}
                        className="rounded-lg p-1.5 text-[var(--color-ink-muted)] hover:bg-[var(--color-surface-muted)] hover:text-[var(--color-ink)]"
                      >
                        <Pencil className="h-4 w-4" />
                      </button>
                      <button
                        type="button"
                        onClick={() => setDeletingRoom(room)}
                        aria-label={`Delete ${room.room_name}`}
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

      <RoomFormModal
        open={modalOpen}
        room={editingRoom}
        onClose={() => setModalOpen(false)}
        onSaved={() => {
          queryClient.invalidateQueries({ queryKey: ["rooms"] });
          queryClient.invalidateQueries({ queryKey: ["dashboard-stats"] });
        }}
      />

      <ConfirmDialog
        open={Boolean(deletingRoom)}
        title={`Delete ${deletingRoom?.room_name}?`}
        message="This permanently removes the suite. Rooms with active (non-cancelled) bookings cannot be deleted until those bookings are cancelled or deleted."
        confirmLabel="Delete room"
        loading={deleteMutation.isPending}
        onConfirm={() => deletingRoom && deleteMutation.mutate(deletingRoom.id)}
        onClose={() => setDeletingRoom(null)}
      />
    </div>
  );
}
