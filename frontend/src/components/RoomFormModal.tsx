import { useEffect, useMemo, useState, type FormEvent } from "react";
import { Plus, Trash2, Upload } from "lucide-react";
import { apiRequest } from "../api/client";
import type { AvailabilityStatus, Floor, Room } from "../types";
import { Modal } from "./Modal";

const MAX_FILE_SIZE_BYTES = 4 * 1024 * 1024;
const ALLOWED_MIME = new Set(["image/jpeg", "image/png", "image/webp"]);

interface PendingImage {
  id: string;
  file: File;
  previewUrl: string;
}

interface RoomFormModalProps {
  open: boolean;
  room?: Room | null;
  onClose: () => void;
  onSaved: (room: Room) => void;
}

export function RoomFormModal({ open, room, onClose, onSaved }: RoomFormModalProps) {
  const isEdit = Boolean(room);
  const [roomName, setRoomName] = useState("");
  const [floor, setFloor] = useState<Floor>("ground_floor");
  const [pricePerNight, setPricePerNight] = useState("");
  const [maxGuests, setMaxGuests] = useState("2");
  const [description, setDescription] = useState("");
  const [availabilityStatus, setAvailabilityStatus] = useState<AvailabilityStatus>("open");
  const [images, setImages] = useState<string[]>([]);
  const [newImageUrl, setNewImageUrl] = useState("");
  const [pendingFiles, setPendingFiles] = useState<PendingImage[]>([]);
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState("");

  useEffect(() => {
    if (!open) return;
    setError("");
    setNewImageUrl("");
    setPendingFiles((prev) => {
      prev.forEach((p) => URL.revokeObjectURL(p.previewUrl));
      return [];
    });
    if (room) {
      setRoomName(room.room_name);
      setFloor(room.floor);
      setPricePerNight(room.price_per_night ?? "");
      setMaxGuests(String(room.max_guests));
      setDescription(room.description);
      setAvailabilityStatus(room.availability_status);
      setImages(room.images ?? []);
    } else {
      setRoomName("");
      setFloor("ground_floor");
      setPricePerNight("");
      setMaxGuests("2");
      setDescription("");
      setAvailabilityStatus("open");
      setImages([]);
    }
  }, [open, room]);

  useEffect(() => {
    return () => {
      pendingFiles.forEach((p) => URL.revokeObjectURL(p.previewUrl));
    };
  }, [pendingFiles]);

  const totalPhotos = useMemo(() => images.length + pendingFiles.length, [images.length, pendingFiles.length]);

  const handleFilesSelected = (fileList: FileList | null) => {
    if (!fileList || fileList.length === 0) return;
    const errors: string[] = [];
    const added: PendingImage[] = [];

    for (const file of Array.from(fileList)) {
      if (!ALLOWED_MIME.has(file.type)) {
        errors.push(`"${file.name}" is not a supported format (JPG, PNG, or WebP).`);
        continue;
      }
      if (file.size > MAX_FILE_SIZE_BYTES) {
        errors.push(`"${file.name}" exceeds the 4 MB limit.`);
        continue;
      }
      added.push({
        id: `${file.name}-${file.size}-${Date.now()}-${Math.random()}`,
        file,
        previewUrl: URL.createObjectURL(file),
      });
    }

    if (errors.length > 0) setError(errors.join(" "));
    else setError("");

    if (added.length > 0) {
      setPendingFiles((prev) => [...prev, ...added]);
    }
  };

  const removePendingFile = (id: string) => {
    setPendingFiles((prev) => {
      const target = prev.find((p) => p.id === id);
      if (target) URL.revokeObjectURL(target.previewUrl);
      return prev.filter((p) => p.id !== id);
    });
  };

  const addImageUrl = () => {
    const trimmed = newImageUrl.trim();
    if (!trimmed) return;
    if (!images.includes(trimmed)) {
      setImages((prev) => [...prev, trimmed]);
    }
    setNewImageUrl("");
  };

  const handleSubmit = async (e: FormEvent) => {
    e.preventDefault();
    setSaving(true);
    setError("");
    try {
      const payload = {
        room_name: roomName.trim(),
        floor,
        price_per_night: pricePerNight === "" ? null : pricePerNight,
        max_guests: Number(maxGuests) || 1,
        description: description.trim(),
        availability_status: availabilityStatus,
        images,
      };
      let saved = isEdit && room
        ? await apiRequest<Room>(`/api/v1/rooms/${room.id}/`, {
            method: "PATCH",
            body: JSON.stringify(payload),
          })
        : await apiRequest<Room>("/api/v1/rooms/", {
            method: "POST",
            body: JSON.stringify(payload),
          });

      // One photo per request keeps each upload under Vercel's 4.5 MB body limit.
      for (const item of pendingFiles) {
        const formData = new FormData();
        formData.append("images", item.file);
        saved = await apiRequest<Room>(`/api/v1/rooms/${saved.id}/upload-image/`, {
          method: "POST",
          body: formData,
        });
        setPendingFiles((prev) => prev.filter((p) => p.id !== item.id));
      }

      onSaved(saved);
      onClose();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not save room.");
    } finally {
      setSaving(false);
    }
  };

  return (
    <Modal
      open={open}
      onClose={onClose}
      title={isEdit ? `Edit ${room?.room_name}` : "Add new room"}
      description="Configure suite details, nightly rate, availability, and multiple photos with live preview."
      maxWidthClass="max-w-2xl"
    >
      <form onSubmit={handleSubmit} className="space-y-5">
        {error && (
          <div className="rounded-lg bg-[var(--color-danger-soft)] px-4 py-3 text-sm text-[var(--color-danger)]">
            {error}
          </div>
        )}

        <div className="grid gap-4 sm:grid-cols-2">
          <div>
            <label htmlFor="room-name" className="block text-sm font-medium text-[var(--color-ink)]">
              Room name
            </label>
            <input
              id="room-name"
              required
              autoFocus
              value={roomName}
              onChange={(e) => setRoomName(e.target.value)}
              placeholder="e.g. Rosemary"
              className="mt-1.5 w-full rounded-lg border border-[var(--color-border)] bg-white px-3.5 py-2 text-sm text-[var(--color-ink)] focus:border-[var(--color-brand)] focus:outline-none"
            />
          </div>

          <div>
            <label htmlFor="room-floor" className="block text-sm font-medium text-[var(--color-ink)]">
              Floor
            </label>
            <select
              id="room-floor"
              value={floor}
              onChange={(e) => setFloor(e.target.value as Floor)}
              className="mt-1.5 w-full rounded-lg border border-[var(--color-border)] bg-white px-3.5 py-2 text-sm text-[var(--color-ink)] focus:border-[var(--color-brand)] focus:outline-none"
            >
              <option value="ground_floor">Ground floor</option>
              <option value="first_floor">First floor</option>
            </select>
          </div>

          <div>
            <label htmlFor="room-price" className="block text-sm font-medium text-[var(--color-ink)]">
              Price per night (USD)
            </label>
            <input
              id="room-price"
              type="number"
              min="0"
              step="0.01"
              value={pricePerNight}
              onChange={(e) => setPricePerNight(e.target.value)}
              placeholder="150.00"
              className="mt-1.5 w-full rounded-lg border border-[var(--color-border)] bg-white px-3.5 py-2 text-sm text-[var(--color-ink)] focus:border-[var(--color-brand)] focus:outline-none"
            />
          </div>

          <div>
            <label htmlFor="room-guests" className="block text-sm font-medium text-[var(--color-ink)]">
              Max guests
            </label>
            <input
              id="room-guests"
              type="number"
              min="1"
              required
              value={maxGuests}
              onChange={(e) => setMaxGuests(e.target.value)}
              className="mt-1.5 w-full rounded-lg border border-[var(--color-border)] bg-white px-3.5 py-2 text-sm text-[var(--color-ink)] focus:border-[var(--color-brand)] focus:outline-none"
            />
          </div>
        </div>

        <div>
          <label htmlFor="room-status" className="block text-sm font-medium text-[var(--color-ink)]">
            Availability
          </label>
          <select
            id="room-status"
            value={availabilityStatus}
            onChange={(e) => setAvailabilityStatus(e.target.value as AvailabilityStatus)}
            className="mt-1.5 w-full rounded-lg border border-[var(--color-border)] bg-white px-3.5 py-2 text-sm text-[var(--color-ink)] focus:border-[var(--color-brand)] focus:outline-none"
          >
            <option value="open">Open — accepting bookings</option>
            <option value="paused">Paused — hidden from new bookings</option>
          </select>
        </div>

        <div>
          <label htmlFor="room-desc" className="block text-sm font-medium text-[var(--color-ink)]">
            Description
          </label>
          <textarea
            id="room-desc"
            rows={3}
            value={description}
            onChange={(e) => setDescription(e.target.value)}
            placeholder="Describe the suite, view, amenities, and smart-home features."
            className="mt-1.5 w-full rounded-lg border border-[var(--color-border)] bg-white px-3.5 py-2 text-sm text-[var(--color-ink)] focus:border-[var(--color-brand)] focus:outline-none"
          />
        </div>

        <div className="space-y-3 rounded-lg border border-[var(--color-border)] bg-[var(--color-canvas)] p-4">
          <div className="flex items-center justify-between">
            <span className="text-sm font-medium text-[var(--color-ink)]">Photos</span>
            <span className="text-xs tabular-nums text-[var(--color-ink-muted)]">
              {totalPhotos} {totalPhotos === 1 ? "photo" : "photos"} selected
            </span>
          </div>

          <label className="flex cursor-pointer items-center justify-center gap-2 rounded-lg border border-dashed border-[var(--color-border)] bg-white px-4 py-3 text-sm text-[var(--color-ink-muted)] transition hover:border-[var(--color-brand)] hover:text-[var(--color-brand)]">
            <Upload className="h-4 w-4" />
            <span>Select one or multiple images (JPG, PNG, WebP · max 5 MB each)</span>
            <input
              type="file"
              multiple
              accept="image/jpeg,image/png,image/webp"
              className="sr-only"
              onChange={(e) => {
                handleFilesSelected(e.target.files);
                e.currentTarget.value = "";
              }}
            />
          </label>

          <div className="flex gap-2">
            <input
              type="text"
              value={newImageUrl}
              onChange={(e) => setNewImageUrl(e.target.value)}
              onKeyDown={(e) => {
                if (e.key === "Enter") {
                  e.preventDefault();
                  addImageUrl();
                }
              }}
              placeholder="Or paste an image URL"
              className="flex-1 rounded-lg border border-[var(--color-border)] bg-white px-3 py-2 text-sm focus:border-[var(--color-brand)] focus:outline-none"
            />
            <button
              type="button"
              onClick={addImageUrl}
              className="inline-flex items-center gap-1 rounded-lg border border-[var(--color-border)] bg-white px-3 py-2 text-sm font-medium text-[var(--color-ink)] hover:bg-[var(--color-surface-muted)]"
            >
              <Plus className="h-4 w-4" />
              Add
            </button>
          </div>

          {(images.length > 0 || pendingFiles.length > 0) && (
            <div className="grid grid-cols-2 gap-3 sm:grid-cols-3 pt-1">
              {images.map((url, idx) => (
                <div
                  key={`${url}-${idx}`}
                  className="group relative overflow-hidden rounded-lg border border-[var(--color-border)] bg-white"
                >
                  <img
                    src={url}
                    alt={`Room preview ${idx + 1}`}
                    className="aspect-[4/3] w-full object-cover"
                  />
                  <span className="absolute left-1.5 top-1.5 rounded bg-black/60 px-1.5 py-0.5 text-[10px] font-medium text-white">
                    Saved
                  </span>
                  <button
                    type="button"
                    onClick={() => setImages((prev) => prev.filter((_, i) => i !== idx))}
                    aria-label={`Remove saved image ${idx + 1}`}
                    className="absolute right-1.5 top-1.5 rounded-full bg-white/95 p-1 text-[var(--color-danger)] shadow-sm transition hover:bg-[var(--color-danger-soft)]"
                  >
                    <Trash2 className="h-3.5 w-3.5" />
                  </button>
                </div>
              ))}

              {pendingFiles.map((item) => (
                <div
                  key={item.id}
                  className="group relative overflow-hidden rounded-lg border border-[var(--color-brand)] bg-white"
                >
                  <img
                    src={item.previewUrl}
                    alt={item.file.name}
                    className="aspect-[4/3] w-full object-cover"
                  />
                  <span className="absolute left-1.5 top-1.5 rounded bg-[var(--color-brand)] px-1.5 py-0.5 text-[10px] font-medium text-white">
                    New
                  </span>
                  <button
                    type="button"
                    onClick={() => removePendingFile(item.id)}
                    aria-label={`Remove ${item.file.name}`}
                    className="absolute right-1.5 top-1.5 rounded-full bg-white/95 p-1 text-[var(--color-danger)] shadow-sm transition hover:bg-[var(--color-danger-soft)]"
                  >
                    <Trash2 className="h-3.5 w-3.5" />
                  </button>
                  <div className="truncate border-t border-[var(--color-border)] px-2 py-1 text-[10px] text-[var(--color-ink-muted)]">
                    {item.file.name}
                  </div>
                </div>
              ))}
            </div>
          )}
        </div>

        <div className="flex items-center justify-end gap-3 pt-2 border-t border-[var(--color-border)]">
          <button
            type="button"
            onClick={onClose}
            className="rounded-lg border border-[var(--color-border)] bg-white px-4 py-2 text-sm font-medium text-[var(--color-ink)] hover:bg-[var(--color-surface-muted)]"
          >
            Cancel
          </button>
          <button
            type="submit"
            disabled={saving}
            className="rounded-lg bg-[var(--color-brand)] px-5 py-2 text-sm font-medium text-white transition hover:bg-[var(--color-brand-hover)] disabled:opacity-60"
          >
            {saving ? "Saving..." : isEdit ? "Save changes" : "Create room"}
          </button>
        </div>
      </form>
    </Modal>
  );
}
