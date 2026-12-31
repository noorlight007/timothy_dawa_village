import { useState } from "react";
import { keepPreviousData, useQuery } from "@tanstack/react-query";
import { Link } from "react-router-dom";
import { apiRequest } from "../api/client";
import { addDays, shortDate } from "../api/dates";
import type { AvailabilityBoard, AvailabilityBoardRoom, RoomLiveStatus } from "../types";
import { floorLabel } from "./StatusBadge";

const STATUS: Record<RoomLiveStatus, { label: string; className: string }> = {
  available: { label: "Free", className: "bg-[var(--color-brand-soft)] text-[var(--color-brand)]" },
  occupied: { label: "Occupied", className: "bg-[var(--color-brand)] text-white" },
  pending_occupied: {
    label: "Awaiting confirmation",
    className: "bg-[var(--color-amber-soft)] text-[var(--color-amber-ink)]",
  },
  paused: { label: "Paused", className: "bg-[var(--color-surface-muted)] text-[var(--color-ink-muted)]" },
};

const DATE_INPUT =
  "rounded-lg border border-[var(--color-border)] bg-white px-3 py-1.5 text-sm tabular-nums focus:border-[var(--color-brand)] focus:outline-none";

function todayDetail(room: AvailabilityBoardRoom): string {
  if (room.current_stay) {
    const stay = room.current_stay;
    return `${stay.guest_name} · night ${stay.stay_day_number} of ${stay.total_nights} · leaves ${shortDate(stay.check_out)}`;
  }
  if (room.live_status === "paused") return "Not taking bookings";
  return room.free_until ? `Free until ${shortDate(room.free_until)}` : "No upcoming bookings";
}

function rangeDetail(room: AvailabilityBoardRoom): string {
  if (room.is_available_for_requested_dates) return "Free for all selected nights";
  if (room.unavailable_reason === "paused") return "Not taking bookings";
  return room.conflicting_bookings
    .map((stay) => `${stay.guest_name}, ${shortDate(stay.check_in)} to ${shortDate(stay.check_out)}`)
    .join(" · ");
}

export function RoomAvailabilityBoard() {
  const [checkIn, setCheckIn] = useState("");
  const [checkOut, setCheckOut] = useState("");

  const params = new URLSearchParams();
  if (checkIn && checkOut) {
    params.set("check_in", checkIn);
    params.set("check_out", checkOut);
  }
  const query = params.toString();

  const { data, isLoading, isError } = useQuery({
    queryKey: ["rooms", "availability-board", query],
    queryFn: () =>
      apiRequest<AvailabilityBoard>(`/api/v1/rooms/availability/${query ? `?${query}` : ""}`),
    placeholderData: keepPreviousData,
    refetchInterval: 60_000,
  });
  const byRange = Boolean(data?.requested_check_in);

  return (
    <section className="rounded-xl border border-[var(--color-border)] bg-white">
      <div className="flex flex-wrap items-end justify-between gap-4 border-b border-[var(--color-border)] px-6 py-4">
        <div>
          <h2 className="font-display text-xl font-medium text-[var(--color-ink)]">
            Room availability
          </h2>
          {data && (
            <p className="mt-0.5 text-sm text-[var(--color-ink-muted)]">
              {byRange
                ? `${data.summary.rooms_available_for_requested_dates} of ${data.summary.rooms_total} rooms free, ${shortDate(data.requested_check_in!)} to ${shortDate(data.requested_check_out!)}`
                : `Today: ${data.summary.rooms_available_today} free · ${data.summary.rooms_occupied_today} occupied · ${data.summary.rooms_paused} paused`}
            </p>
          )}
        </div>
        <div className="flex flex-wrap items-end gap-3">
          <label className="text-xs font-medium text-[var(--color-ink-muted)]">
            <span className="mb-1 block">Check-in</span>
            <input
              type="date"
              value={checkIn}
              onChange={(e) => {
                const next = e.target.value;
                setCheckIn(next);
                if (next && (!checkOut || checkOut <= next)) setCheckOut(addDays(next, 1));
              }}
              className={DATE_INPUT}
            />
          </label>
          <label className="text-xs font-medium text-[var(--color-ink-muted)]">
            <span className="mb-1 block">Check-out</span>
            <input
              type="date"
              value={checkOut}
              min={checkIn ? addDays(checkIn, 1) : undefined}
              onChange={(e) => setCheckOut(e.target.value)}
              className={DATE_INPUT}
            />
          </label>
          {(checkIn || checkOut) && (
            <button
              type="button"
              onClick={() => {
                setCheckIn("");
                setCheckOut("");
              }}
              className="rounded-lg border border-[var(--color-border)] px-3 py-1.5 text-sm font-medium text-[var(--color-ink)] hover:bg-[var(--color-surface-muted)]"
            >
              Show today
            </button>
          )}
        </div>
      </div>

      {isLoading ? (
        <div className="px-6 py-10 text-sm text-[var(--color-ink-muted)]">Loading rooms...</div>
      ) : isError ? (
        <div role="alert" className="px-6 py-10 text-sm text-[var(--color-danger)]">
          Room availability could not be loaded. Check that check-out is after check-in, then try again.
        </div>
      ) : data?.rooms.length === 0 ? (
        <div className="px-6 py-10 text-sm text-[var(--color-ink-muted)]">
          No rooms yet. <Link to="/rooms" className="underline">Add a room</Link>
        </div>
      ) : (
        <ul className="grid gap-px overflow-hidden rounded-b-xl bg-[var(--color-border)] sm:grid-cols-2 xl:grid-cols-3">
          {data?.rooms.map((room) => {
            const badge = !byRange
              ? STATUS[room.live_status]
              : room.is_available_for_requested_dates
                ? STATUS.available
                : room.unavailable_reason === "paused"
                  ? STATUS.paused
                  : { ...STATUS.occupied, label: "Booked" };
            return (
              <li key={room.id} className="bg-white px-6 py-4">
                <div className="flex items-start justify-between gap-3">
                  <div className="min-w-0">
                    <Link
                      to={`/rooms/${room.id}`}
                      className="text-sm font-medium text-[var(--color-ink)] hover:text-[var(--color-brand)] hover:underline"
                    >
                      {room.room_name}
                    </Link>
                    <div className="text-xs text-[var(--color-ink-muted)]">{floorLabel(room.floor)}</div>
                  </div>
                  <span className={`shrink-0 rounded-full px-2.5 py-0.5 text-xs font-medium ${badge.className}`}>
                    {badge.label}
                  </span>
                </div>
                <p className="mt-2 text-xs text-[var(--color-ink-muted)]">
                  {byRange ? rangeDetail(room) : todayDetail(room)}
                </p>
              </li>
            );
          })}
        </ul>
      )}
    </section>
  );
}
