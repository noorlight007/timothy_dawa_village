import { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Link, useNavigate, useParams } from "react-router-dom";
import { ArrowLeft, Pause, Pencil, Play, Trash2, Upload, Users } from "lucide-react";
import { apiRequest } from "../api/client";
import type { Room } from "../types";
import { ConfirmDialog } from "../components/ConfirmDialog";
import { RoomFormModal } from "../components/RoomFormModal";
import { AvailabilityBadge, floorLabel } from "../components/StatusBadge";

export function RoomDetailPage() {
  const { id } = useParams<{ id: string }>();
  const navigate = useNavigate();
  const queryClient = useQueryClient();
  const [editOpen, setEditOpen] = useState(false);
  const [deleteOpen, setDeleteOpen] = useState(false);
  const [actionError, setActionError] = useState("");
  const [uploading, setUploading] = useState(false);

  const removeImageMutation = useMutation({
    mutationFn: (imageUrl: string) =>
      apiRequest<Room>(`/api/v1/rooms/${id}/remove-image/`, {
        method: "POST",
        body: JSON.stringify({ image_url: imageUrl }),
      }),
    onSuccess: (updated) => {
      setActionError("");
      queryClient.setQueryData(["room", id], updated);
      queryClient.invalidateQueries({ queryKey: ["rooms"] });
    },
    onError: (err) => setActionError(err instanceof Error ? err.message : "Could not remove photo."),
  });

  const handleQuickUpload = async (fileList: FileList | null) => {
    if (!fileList || fileList.length === 0 || !id) return;
    setUploading(true);
    setActionError("");
    try {
      // One photo per request keeps each upload under Vercel's 4.5 MB body limit.
      for (const file of Array.from(fileList)) {
        if (file.size > 4 * 1024 * 1024) throw new Error(`"${file.name}" exceeds the 4 MB limit.`);
        const formData = new FormData();
        formData.append("images", file);
        const updated = await apiRequest<Room>(`/api/v1/rooms/${id}/upload-image/`, {
          method: "POST",
          body: formData,
        });
        queryClient.setQueryData(["room", id], updated);
      }
      queryClient.invalidateQueries({ queryKey: ["rooms"] });
    } catch (err) {
      setActionError(err instanceof Error ? err.message : "Could not upload images.");
    } finally {
      setUploading(false);
    }
  };

  const { data: room, isLoading, error } = useQuery({
    queryKey: ["room", id],
    queryFn: () => apiRequest<Room>(`/api/v1/rooms/${id}/`),
    enabled: Boolean(id),
  });

  const toggleAvailability = useMutation({
    mutationFn: () =>
      apiRequest<Room>(`/api/v1/rooms/${id}/availability/`, {
        method: "PATCH",
        body: JSON.stringify({
          availability_status: room?.availability_status === "open" ? "paused" : "open",
        }),
      }),
    onSuccess: (updated) => {
      setActionError("");
      queryClient.setQueryData(["room", id], updated);
      queryClient.invalidateQueries({ queryKey: ["rooms"] });
      queryClient.invalidateQueries({ queryKey: ["dashboard-stats"] });
    },
    onError: (err) => setActionError(err instanceof Error ? err.message : "Could not update availability."),
  });

  const deleteMutation = useMutation({
    mutationFn: () => apiRequest(`/api/v1/rooms/${id}/`, { method: "DELETE" }),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ["rooms"] });
      queryClient.invalidateQueries({ queryKey: ["dashboard-stats"] });
      navigate("/rooms");
    },
    onError: (err) => {
      setDeleteOpen(false);
      setActionError(err instanceof Error ? err.message : "Could not delete room.");
    },
  });

  if (isLoading) return <div className="py-12 text-sm text-[var(--color-ink-muted)]">Loading suite...</div>;
  if (error || !room) {
    return (
      <div className="rounded-xl border border-[var(--color-border)] bg-white p-6 text-sm text-[var(--color-danger)]">
        Room not found. <Link to="/rooms" className="underline">Return to rooms</Link>
      </div>
    );
  }

  return (
    <div className="space-y-6">
      <Link
        to="/rooms"
        className="inline-flex items-center gap-1.5 text-sm font-medium text-[var(--color-ink-muted)] hover:text-[var(--color-brand)]"
      >
        <ArrowLeft className="h-4 w-4" />
        Back to rooms
      </Link>

      {actionError && (
        <div className="rounded-lg bg-[var(--color-danger-soft)] px-4 py-3 text-sm text-[var(--color-danger)]">
          {actionError}
        </div>
      )}

      <div className="flex flex-wrap items-start justify-between gap-4">
        <div>
          <div className="flex items-center gap-3">
            <h1 className="font-display text-3xl sm:text-4xl font-medium text-[var(--color-ink)]">
              {room.room_name}
            </h1>
            <AvailabilityBadge status={room.availability_status} />
          </div>
          <p className="mt-1 text-sm text-[var(--color-ink-muted)]">{floorLabel(room.floor)}</p>
        </div>

        <div className="flex flex-wrap items-center gap-2">
          <button
            type="button"
            onClick={() => toggleAvailability.mutate()}
            className="inline-flex items-center gap-1.5 rounded-lg border border-[var(--color-border)] bg-white px-4 py-2 text-sm font-medium text-[var(--color-ink)] hover:bg-[var(--color-surface-muted)]"
          >
            {room.availability_status === "open" ? (
              <>
                <Pause className="h-4 w-4" />
                Pause availability
              </>
            ) : (
              <>
                <Play className="h-4 w-4" />
                Open availability
              </>
            )}
          </button>
          <button
            type="button"
            onClick={() => setEditOpen(true)}
            className="inline-flex items-center gap-1.5 rounded-lg bg-[var(--color-brand)] px-4 py-2 text-sm font-medium text-white hover:bg-[var(--color-brand-hover)]"
          >
            <Pencil className="h-4 w-4" />
            Edit
          </button>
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
        <div className="lg:col-span-2 rounded-xl border border-[var(--color-border)] bg-white p-6 space-y-4">
          <h2 className="font-display text-xl font-medium text-[var(--color-ink)]">Overview</h2>
          <p className="text-sm leading-relaxed text-[var(--color-ink-muted)]">
            {room.description || "No description added yet. Edit this room to describe its amenities."}
          </p>

          <div className="pt-4 border-t border-[var(--color-border)]">
            <div className="mb-3 flex flex-wrap items-center justify-between gap-2">
              <h3 className="text-sm font-medium text-[var(--color-ink)]">
                Photos ({room.images.length})
              </h3>
              <label className="inline-flex cursor-pointer items-center gap-1.5 rounded-lg border border-[var(--color-border)] bg-white px-3 py-1.5 text-xs font-medium text-[var(--color-ink)] hover:bg-[var(--color-surface-muted)]">
                <Upload className="h-3.5 w-3.5" />
                <span>{uploading ? "Uploading..." : "Add photos"}</span>
                <input
                  type="file"
                  multiple
                  accept="image/jpeg,image/png,image/webp"
                  className="sr-only"
                  disabled={uploading}
                  onChange={(e) => {
                    handleQuickUpload(e.target.files);
                    e.currentTarget.value = "";
                  }}
                />
              </label>
            </div>
            {room.images.length === 0 ? (
              <p className="text-sm text-[var(--color-ink-muted)]">
                No custom room photos uploaded yet. Upload multiple images here or inside Edit.
              </p>
            ) : (
              <div className="grid gap-3 sm:grid-cols-2">
                {room.images.map((src, idx) => (
                  <div
                    key={`${src}-${idx}`}
                    className="group relative overflow-hidden rounded-lg border border-[var(--color-border)] bg-[var(--color-canvas)]"
                  >
                    <a href={src} target="_blank" rel="noreferrer">
                      <img
                        src={src}
                        alt={`${room.room_name} photo ${idx + 1}`}
                        className="aspect-[4/3] w-full object-cover transition group-hover:scale-[1.02]"
                      />
                    </a>
                    <button
                      type="button"
                      disabled={removeImageMutation.isPending}
                      onClick={() => removeImageMutation.mutate(src)}
                      aria-label={`Remove photo ${idx + 1}`}
                      className="absolute right-2 top-2 rounded-full bg-white/95 p-1.5 text-[var(--color-danger)] shadow-sm transition hover:bg-[var(--color-danger-soft)] disabled:opacity-50"
                    >
                      <Trash2 className="h-3.5 w-3.5" />
                    </button>
                  </div>
                ))}
              </div>
            )}
          </div>
        </div>

        <div className="rounded-xl border border-[var(--color-border)] bg-white p-6 space-y-5 h-fit">
          <h2 className="font-display text-xl font-medium text-[var(--color-ink)]">Suite details</h2>
          <dl className="space-y-3 text-sm">
            <div className="flex justify-between">
              <dt className="text-[var(--color-ink-muted)]">Nightly rate</dt>
              <dd className="font-semibold tabular-nums text-[var(--color-ink)]">
                {room.price_per_night ? `$${room.price_per_night}` : "Unset"}
              </dd>
            </div>
            <div className="flex justify-between">
              <dt className="text-[var(--color-ink-muted)]">Floor</dt>
              <dd className="text-[var(--color-ink)]">{floorLabel(room.floor)}</dd>
            </div>
            <div className="flex justify-between">
              <dt className="text-[var(--color-ink-muted)]">Max guests</dt>
              <dd className="inline-flex items-center gap-1 text-[var(--color-ink)]">
                <Users className="h-3.5 w-3.5" />
                {room.max_guests}
              </dd>
            </div>
            <div className="flex justify-between">
              <dt className="text-[var(--color-ink-muted)]">Active bookings</dt>
              <dd className="tabular-nums text-[var(--color-ink)]">{room.active_bookings_count}</dd>
            </div>
          </dl>
        </div>
      </div>

      <RoomFormModal
        open={editOpen}
        room={room}
        onClose={() => setEditOpen(false)}
        onSaved={(updated) => {
          queryClient.setQueryData(["room", id], updated);
          queryClient.invalidateQueries({ queryKey: ["rooms"] });
        }}
      />

      <ConfirmDialog
        open={deleteOpen}
        title={`Delete ${room.room_name}?`}
        message="This permanently removes the suite. Active bookings must be cancelled or deleted first."
        confirmLabel="Delete room"
        loading={deleteMutation.isPending}
        onConfirm={() => deleteMutation.mutate()}
        onClose={() => setDeleteOpen(false)}
      />
    </div>
  );
}
