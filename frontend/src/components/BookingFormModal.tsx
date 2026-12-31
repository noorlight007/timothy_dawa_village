import { useEffect, useMemo, useState, type FormEvent } from "react";
import { apiRequest } from "../api/client";
import type { Booking, BookingStatus, Room } from "../types";
import { Modal } from "./Modal";
import { floorLabel } from "./StatusBadge";

interface BookingFormModalProps {
  open: boolean;
  booking?: Booking | null;
  onClose: () => void;
  onSaved: (booking: Booking) => void;
}

function addDays(base: string, days: number): string {
  const d = new Date(base);
  d.setDate(d.getDate() + days);
  return d.toISOString().slice(0, 10);
}

function todayISO(): string {
  return new Date().toISOString().slice(0, 10);
}

export function BookingFormModal({ open, booking, onClose, onSaved }: BookingFormModalProps) {
  const isEdit = Boolean(booking);
  const [guestName, setGuestName] = useState("");
  const [contactNumber, setContactNumber] = useState("");
  const [checkIn, setCheckIn] = useState(addDays(todayISO(), 1));
  const [checkOut, setCheckOut] = useState(addDays(todayISO(), 3));
  const [adults, setAdults] = useState("2");
  const [children, setChildren] = useState("0");
  const [status, setStatus] = useState<BookingStatus>("open");
  const [selectedRoomIds, setSelectedRoomIds] = useState<number[]>([]);
  const [availableRooms, setAvailableRooms] = useState<Room[]>([]);
  const [loadingRooms, setLoadingRooms] = useState(false);
  const [roomsError, setRoomsError] = useState("");
  const [specialRequests, setSpecialRequests] = useState("");
  const [diningPreferences, setDiningPreferences] = useState("");
  const [allergies, setAllergies] = useState("");
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState("");

  useEffect(() => {
    if (!open) return;
    setError("");
    if (booking) {
      setGuestName(booking.guest_name);
      setContactNumber(booking.contact_number);
      setCheckIn(booking.check_in);
      setCheckOut(booking.check_out);
      setAdults(String(booking.adults));
      setChildren(String(booking.children));
      setStatus(booking.status);
      setSelectedRoomIds(booking.room_ids);
      setSpecialRequests(booking.special_requests);
      setDiningPreferences(booking.dining_preferences);
      setAllergies(booking.allergies);
    } else {
      const start = addDays(todayISO(), 1);
      setGuestName("");
      setContactNumber("");
      setCheckIn(start);
      setCheckOut(addDays(start, 2));
      setAdults("2");
      setChildren("0");
      setStatus("open");
      setSelectedRoomIds([]);
      setSpecialRequests("");
      setDiningPreferences("");
      setAllergies("");
    }
  }, [open, booking]);

  useEffect(() => {
    if (!open || !checkIn || !checkOut) return;
    if (checkOut <= checkIn) {
      setAvailableRooms([]);
      setRoomsError("Check-out date must be after check-in date.");
      return;
    }

    let cancelled = false;
    setLoadingRooms(true);
    setRoomsError("");

    const params = new URLSearchParams({ check_in: checkIn, check_out: checkOut });
    if (booking?.id) params.set("exclude_booking_id", booking.id);

    apiRequest<Room[]>(`/api/v1/bookings/available-rooms/?${params.toString()}`)
      .then((rooms) => {
        if (!cancelled) {
          setAvailableRooms(rooms);
          setSelectedRoomIds((prev) => prev.filter((id) => rooms.some((r) => r.id === id)));
        }
      })
      .catch((err) => {
        if (!cancelled) {
          setAvailableRooms([]);
          setRoomsError(err instanceof Error ? err.message : "Could not check room availability.");
        }
      })
      .finally(() => {
        if (!cancelled) setLoadingRooms(false);
      });

    return () => {
      cancelled = true;
    };
  }, [open, checkIn, checkOut, booking?.id]);

  const nights = useMemo(() => {
    if (!checkIn || !checkOut || checkOut <= checkIn) return 0;
    const diff = new Date(checkOut).getTime() - new Date(checkIn).getTime();
    return Math.round(diff / (1000 * 60 * 60 * 24));
  }, [checkIn, checkOut]);

  const estimatedTotal = useMemo(() => {
    if (nights <= 0 || selectedRoomIds.length === 0) return null;
    const chosen = availableRooms.filter((r) => selectedRoomIds.includes(r.id));
    if (chosen.some((r) => r.price_per_night === null)) return null;
    const perNight = chosen.reduce((sum, r) => sum + Number(r.price_per_night), 0);
    return (perNight * nights).toFixed(2);
  }, [availableRooms, nights, selectedRoomIds]);

  const toggleRoom = (roomId: number) => {
    setSelectedRoomIds((prev) =>
      prev.includes(roomId) ? prev.filter((id) => id !== roomId) : [...prev, roomId]
    );
  };

  const handleSubmit = async (e: FormEvent) => {
    e.preventDefault();
    if (selectedRoomIds.length === 0 && status !== "cancelled") {
      setError("Select at least one available room.");
      return;
    }
    setSaving(true);
    setError("");
    try {
      const payload = {
        guest_name: guestName.trim(),
        contact_number: contactNumber.trim(),
        check_in: checkIn,
        check_out: checkOut,
        adults: Number(adults),
        children: Number(children) || 0,
        status,
        room_ids: selectedRoomIds.length > 0 ? selectedRoomIds : booking?.room_ids,
        special_requests: specialRequests.trim(),
        dining_preferences: diningPreferences.trim(),
        allergies: allergies.trim(),
      };

      const saved =
        isEdit && booking
          ? await apiRequest<Booking>(`/api/v1/bookings/${booking.id}/`, {
              method: "PATCH",
              body: JSON.stringify(payload),
            })
          : await apiRequest<Booking>("/api/v1/bookings/", {
              method: "POST",
              body: JSON.stringify(payload),
            });

      onSaved(saved);
      onClose();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not save booking.");
    } finally {
      setSaving(false);
    }
  };

  return (
    <Modal
      open={open}
      onClose={onClose}
      title={isEdit ? `Edit booking ${booking?.id}` : "Create manual booking"}
      description="Availability is verified live against PostgreSQL to prevent double bookings."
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
            <label htmlFor="bk-guest" className="block text-sm font-medium text-[var(--color-ink)]">
              Guest name
            </label>
            <input
              id="bk-guest"
              required
              autoFocus
              value={guestName}
              onChange={(e) => setGuestName(e.target.value)}
              placeholder="Full name"
              className="mt-1.5 w-full rounded-lg border border-[var(--color-border)] bg-white px-3.5 py-2 text-sm focus:border-[var(--color-brand)] focus:outline-none"
            />
          </div>

          <div>
            <label htmlFor="bk-contact" className="block text-sm font-medium text-[var(--color-ink)]">
              Contact number
            </label>
            <input
              id="bk-contact"
              required
              value={contactNumber}
              onChange={(e) => setContactNumber(e.target.value)}
              placeholder="e.g. 256700123456"
              className="mt-1.5 w-full rounded-lg border border-[var(--color-border)] bg-white px-3.5 py-2 text-sm focus:border-[var(--color-brand)] focus:outline-none"
            />
          </div>

          <div>
            <label htmlFor="bk-checkin" className="block text-sm font-medium text-[var(--color-ink)]">
              Check-in date
            </label>
            <input
              id="bk-checkin"
              type="date"
              required
              value={checkIn}
              onChange={(e) => setCheckIn(e.target.value)}
              className="mt-1.5 w-full rounded-lg border border-[var(--color-border)] bg-white px-3.5 py-2 text-sm focus:border-[var(--color-brand)] focus:outline-none"
            />
          </div>

          <div>
            <label htmlFor="bk-checkout" className="block text-sm font-medium text-[var(--color-ink)]">
              Check-out date
            </label>
            <input
              id="bk-checkout"
              type="date"
              required
              value={checkOut}
              onChange={(e) => setCheckOut(e.target.value)}
              className="mt-1.5 w-full rounded-lg border border-[var(--color-border)] bg-white px-3.5 py-2 text-sm focus:border-[var(--color-brand)] focus:outline-none"
            />
          </div>

          <div>
            <label htmlFor="bk-adults" className="block text-sm font-medium text-[var(--color-ink)]">
              Adults
            </label>
            <input
              id="bk-adults"
              type="number"
              min="1"
              required
              value={adults}
              onChange={(e) => setAdults(e.target.value)}
              className="mt-1.5 w-full rounded-lg border border-[var(--color-border)] bg-white px-3.5 py-2 text-sm focus:border-[var(--color-brand)] focus:outline-none"
            />
          </div>

          <div>
            <label htmlFor="bk-children" className="block text-sm font-medium text-[var(--color-ink)]">
              Children
            </label>
            <input
              id="bk-children"
              type="number"
              min="0"
              value={children}
              onChange={(e) => setChildren(e.target.value)}
              className="mt-1.5 w-full rounded-lg border border-[var(--color-border)] bg-white px-3.5 py-2 text-sm focus:border-[var(--color-brand)] focus:outline-none"
            />
          </div>
        </div>

        <div>
          <div className="flex items-center justify-between">
            <span className="text-sm font-medium text-[var(--color-ink)]">
              Available open rooms {nights > 0 && `(${nights} night${nights === 1 ? "" : "s"})`}
            </span>
            {estimatedTotal !== null && (
              <span className="text-sm font-semibold tabular-nums text-[var(--color-brand)]">
                Estimated total: ${estimatedTotal}
              </span>
            )}
          </div>

          {loadingRooms ? (
            <p className="mt-2 text-sm text-[var(--color-ink-muted)]">Checking room availability...</p>
          ) : roomsError ? (
            <p className="mt-2 text-sm text-[var(--color-danger)]">{roomsError}</p>
          ) : availableRooms.length === 0 ? (
            <p className="mt-2 rounded-lg bg-[var(--color-amber-soft)] px-3 py-2 text-sm text-[var(--color-amber-ink)]">
              No open rooms are free for these dates. Try different check-in or check-out dates.
            </p>
          ) : (
            <div className="mt-2 grid gap-2 sm:grid-cols-2">
              {availableRooms.map((r) => {
                const checked = selectedRoomIds.includes(r.id);
                return (
                  <label
                    key={r.id}
                    className={`flex cursor-pointer items-center justify-between gap-3 rounded-lg border p-3 transition ${
                      checked
                        ? "border-[var(--color-brand)] bg-[var(--color-brand-soft)]"
                        : "border-[var(--color-border)] bg-white hover:bg-[var(--color-surface-muted)]"
                    }`}
                  >
                    <div className="flex items-center gap-2.5">
                      <input
                        type="checkbox"
                        checked={checked}
                        onChange={() => toggleRoom(r.id)}
                        className="h-4 w-4 accent-[var(--color-brand)]"
                      />
                      <div>
                        <div className="text-sm font-medium text-[var(--color-ink)]">{r.room_name}</div>
                        <div className="text-xs text-[var(--color-ink-muted)]">
                          {floorLabel(r.floor)} · up to {r.max_guests} guests
                        </div>
                      </div>
                    </div>
                    <div className="text-sm font-medium tabular-nums text-[var(--color-ink)]">
                      {r.price_per_night ? `$${r.price_per_night}` : "—"}
                    </div>
                  </label>
                );
              })}
            </div>
          )}
        </div>

        <div className="grid gap-4 sm:grid-cols-2">
          <div>
            <label htmlFor="bk-status" className="block text-sm font-medium text-[var(--color-ink)]">
              Status
            </label>
            <select
              id="bk-status"
              value={status}
              onChange={(e) => setStatus(e.target.value as BookingStatus)}
              className="mt-1.5 w-full rounded-lg border border-[var(--color-border)] bg-white px-3.5 py-2 text-sm focus:border-[var(--color-brand)] focus:outline-none"
            >
              <option value="open">Open</option>
              <option value="confirmed">Confirmed</option>
              <option value="cancelled">Cancelled</option>
            </select>
          </div>
          <div>
            <label htmlFor="bk-dining" className="block text-sm font-medium text-[var(--color-ink)]">
              Dining preferences
            </label>
            <input
              id="bk-dining"
              value={diningPreferences}
              onChange={(e) => setDiningPreferences(e.target.value)}
              placeholder="Optional"
              className="mt-1.5 w-full rounded-lg border border-[var(--color-border)] bg-white px-3.5 py-2 text-sm focus:border-[var(--color-brand)] focus:outline-none"
            />
          </div>
        </div>

        <div className="grid gap-4 sm:grid-cols-2">
          <div>
            <label htmlFor="bk-special" className="block text-sm font-medium text-[var(--color-ink)]">
              Special requests
            </label>
            <textarea
              id="bk-special"
              rows={2}
              value={specialRequests}
              onChange={(e) => setSpecialRequests(e.target.value)}
              placeholder="Optional"
              className="mt-1.5 w-full rounded-lg border border-[var(--color-border)] bg-white px-3.5 py-2 text-sm focus:border-[var(--color-brand)] focus:outline-none"
            />
          </div>
          <div>
            <label htmlFor="bk-allergies" className="block text-sm font-medium text-[var(--color-ink)]">
              Allergies
            </label>
            <textarea
              id="bk-allergies"
              rows={2}
              value={allergies}
              onChange={(e) => setAllergies(e.target.value)}
              placeholder="Optional"
              className="mt-1.5 w-full rounded-lg border border-[var(--color-border)] bg-white px-3.5 py-2 text-sm focus:border-[var(--color-brand)] focus:outline-none"
            />
          </div>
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
            {saving ? "Saving..." : isEdit ? "Save changes" : "Create booking"}
          </button>
        </div>
      </form>
    </Modal>
  );
}
