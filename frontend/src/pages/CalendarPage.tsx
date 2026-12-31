import { useEffect, useRef, useState } from "react";
import { keepPreviousData, useQuery } from "@tanstack/react-query";
import { Link } from "react-router-dom";
import { ChevronLeft, ChevronRight, Plus } from "lucide-react";
import { apiRequest } from "../api/client";
import { monthRange, shiftMonth, shortDate } from "../api/dates";
import type { ActiveStays, Booking, BookingCalendar, CalendarDay } from "../types";

const STATE_CLASS: Record<CalendarDay["state"], string> = {
  booked: "bg-[var(--color-brand)] text-white hover:bg-[var(--color-brand-hover)]",
  pending: "bg-[var(--color-amber-soft)] text-[var(--color-amber-ink)] hover:brightness-95",
  available: "",
  paused: "bg-[var(--color-surface-muted)]",
};

/** Merge consecutive nights of one booking so each stay renders as a single bar. */
function toSpans(days: CalendarDay[]): (CalendarDay & { length: number })[] {
  const spans: (CalendarDay & { length: number })[] = [];
  for (const day of days) {
    const last = spans[spans.length - 1];
    if (day.booking_id && last?.booking_id === day.booking_id) last.length += 1;
    else spans.push({ ...day, length: 1 });
  }
  return spans;
}

function StayList({ title, count, stays, empty }: {
  title: string;
  count: number;
  stays: Booking[];
  empty: string;
}) {
  return (
    <section className="rounded-xl border border-[var(--color-border)] bg-white p-5">
      <h2 className="flex items-baseline justify-between font-sans text-sm text-[var(--color-ink-muted)]">
        {title}
        <span className="text-2xl font-semibold tabular-nums text-[var(--color-ink)]">{count}</span>
      </h2>
      {stays.length === 0 ? (
        <p className="mt-2 text-xs text-[var(--color-ink-muted)]">{empty}</p>
      ) : (
        <ul className="mt-2 max-h-36 space-y-2 overflow-y-auto">
          {stays.map((stay) => (
            <li key={stay.id} className="text-xs text-[var(--color-ink-muted)]">
              <Link
                to={`/bookings/${stay.id}`}
                className="block truncate text-sm font-medium text-[var(--color-brand)] hover:underline"
              >
                {stay.guest_name}
              </Link>
              {stay.room_names.join(", ")} · {shortDate(stay.check_in)} to {shortDate(stay.check_out)}
            </li>
          ))}
        </ul>
      )}
    </section>
  );
}

export function CalendarPage() {
  const [month, setMonth] = useState(() => {
    const now = new Date();
    return `${now.getFullYear()}-${String(now.getMonth() + 1).padStart(2, "0")}`;
  });
  const [floor, setFloor] = useState("");
  const { start, end } = monthRange(month);
  const params = new URLSearchParams({ start_date: start, end_date: end });
  if (floor) params.set("floor", floor);

  const { data: calendar, isLoading, isError } = useQuery({
    queryKey: ["bookings", "calendar", month, floor],
    queryFn: () => apiRequest<BookingCalendar>(`/api/v1/bookings/calendar/?${params.toString()}`),
    placeholderData: keepPreviousData,
    refetchInterval: 60_000,
  });
  const { data: stays } = useQuery({
    queryKey: ["bookings", "active-stays"],
    queryFn: () => apiRequest<ActiveStays>("/api/v1/bookings/active-stays/"),
    refetchInterval: 60_000,
  });

  const days = calendar?.rooms[0]?.days ?? [];

  // Bring today into view, since a full month is wider than most screens.
  const scrollRef = useRef<HTMLDivElement>(null);
  const firstDate = days[0]?.date;
  useEffect(() => {
    const box = scrollRef.current;
    if (!box) return;
    const today = box.querySelector<HTMLElement>("[data-today]");
    box.scrollLeft = today ? today.offsetLeft - box.clientWidth / 2 : 0;
  }, [firstDate]);
  const monthLabel = new Date(`${start}T00:00:00Z`).toLocaleDateString([], {
    month: "long",
    year: "numeric",
    timeZone: "UTC",
  });
  const iconButton =
    "rounded-lg border border-[var(--color-border)] bg-white p-2 text-[var(--color-ink)] hover:bg-[var(--color-surface-muted)]";

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-end justify-between gap-4">
        <div>
          <h1 className="font-display text-3xl sm:text-4xl font-medium text-[var(--color-ink)]">Calendar</h1>
          <p className="mt-1 text-sm text-[var(--color-ink-muted)]">
            See who is staying today and which rooms are booked each night.
          </p>
        </div>
        <Link
          to="/bookings?new=1"
          className="inline-flex items-center gap-2 rounded-lg bg-[var(--color-brand)] px-4 py-2 text-sm font-medium text-white transition hover:bg-[var(--color-brand-hover)]"
        >
          <Plus className="h-4 w-4" />
          New booking
        </Link>
      </div>

      {stays && (
        <div className="grid gap-4 sm:grid-cols-2 xl:grid-cols-4">
          <StayList title="In house" count={stays.in_house_count} stays={stays.in_house_stays} empty="No guests staying tonight." />
          <StayList title="Arriving today" count={stays.checking_in_today_count} stays={stays.checking_in_today} empty="No arrivals today." />
          <StayList title="Leaving today" count={stays.checking_out_today_count} stays={stays.checking_out_today} empty="No departures today." />
          <StayList title="Awaiting confirmation" count={stays.pending_confirmation_count} stays={stays.pending_stays} empty="Every booking is confirmed." />
        </div>
      )}

      <section className="rounded-xl border border-[var(--color-border)] bg-white">
        <div className="flex flex-wrap items-center justify-between gap-4 border-b border-[var(--color-border)] px-6 py-4">
          <div className="flex items-center gap-2">
            <button type="button" aria-label="Previous month" onClick={() => setMonth(shiftMonth(month, -1))} className={iconButton}>
              <ChevronLeft className="h-4 w-4" />
            </button>
            <h2 aria-live="polite" className="min-w-44 text-center font-display text-xl font-medium text-[var(--color-ink)]">
              {monthLabel}
            </h2>
            <button type="button" aria-label="Next month" onClick={() => setMonth(shiftMonth(month, 1))} className={iconButton}>
              <ChevronRight className="h-4 w-4" />
            </button>
          </div>
          <div className="flex flex-wrap items-center gap-4 text-xs text-[var(--color-ink-muted)]">
            <span className="inline-flex items-center gap-1.5">
              <span className="h-3 w-3 rounded bg-[var(--color-brand)]" /> Confirmed
            </span>
            <span className="inline-flex items-center gap-1.5">
              <span className="h-3 w-3 rounded border border-[var(--color-amber-ink)]/30 bg-[var(--color-amber-soft)]" /> Open
            </span>
            <span className="inline-flex items-center gap-1.5">
              <span className="h-3 w-3 rounded border border-[var(--color-border)] bg-[var(--color-surface-muted)]" /> Paused
            </span>
            <select
              aria-label="Filter by floor"
              value={floor}
              onChange={(e) => setFloor(e.target.value)}
              className="rounded-lg border border-[var(--color-border)] bg-white px-3 py-2 text-sm text-[var(--color-ink)] focus:border-[var(--color-brand)] focus:outline-none"
            >
              <option value="">All floors</option>
              <option value="ground_floor">Ground floor</option>
              <option value="first_floor">First floor</option>
            </select>
          </div>
        </div>

        {isLoading ? (
          <div className="px-6 py-10 text-sm text-[var(--color-ink-muted)]">Loading calendar...</div>
        ) : isError || !calendar ? (
          <div role="alert" className="px-6 py-10 text-sm text-[var(--color-danger)]">
            The calendar could not be loaded. Please refresh the page.
          </div>
        ) : calendar.rooms.length === 0 ? (
          <div className="px-6 py-10 text-sm text-[var(--color-ink-muted)]">No rooms to show.</div>
        ) : (
          <>
            <div ref={scrollRef} className="relative overflow-x-auto">
              <table className="w-full table-fixed border-collapse text-xs" style={{ minWidth: 128 + days.length * 34 }}>
                <thead className="bg-[var(--color-canvas)] text-[var(--color-ink-muted)]">
                  <tr>
                    <th scope="col" className="sticky left-0 z-10 w-32 bg-[var(--color-canvas)] px-4 py-2 text-left font-medium">
                      Room
                    </th>
                    {days.map((day) => {
                      const isToday = day.date === calendar.today;
                      return (
                        <th
                          key={day.date}
                          scope="col"
                          data-today={isToday || undefined}
                          aria-label={shortDate(day.date)}
                          className="px-0 py-2 text-center font-medium tabular-nums"
                        >
                          <span
                            className={`inline-flex h-6 w-6 items-center justify-center rounded-full ${
                              isToday ? "bg-[var(--color-ink)] text-white" : ""
                            }`}
                          >
                            {Number(day.date.slice(8))}
                          </span>
                        </th>
                      );
                    })}
                  </tr>
                </thead>
                <tbody>
                  {calendar.rooms.map((room) => (
                    <tr key={room.room_id} className="border-t border-[var(--color-border)]">
                      <th scope="row" className="sticky left-0 z-10 truncate bg-white px-4 py-2 text-left text-sm font-medium">
                        <Link to={`/rooms/${room.room_id}`} className="text-[var(--color-ink)] hover:underline">
                          {room.room_name}
                        </Link>
                      </th>
                      {toSpans(room.days).map((span) => (
                        <td
                          key={span.date}
                          colSpan={span.length}
                          className={`h-11 border-l border-[var(--color-border)] p-0.5 ${
                            span.state === "paused" ? STATE_CLASS.paused : ""
                          }`}
                        >
                          {span.booking_id ? (
                            <Link
                              to={`/bookings/${span.booking_id}`}
                              title={`${span.guest_name}, ${span.state === "pending" ? "open" : "confirmed"}`}
                              className={`flex h-9 items-center overflow-hidden rounded-md px-2 font-medium ${STATE_CLASS[span.state]}`}
                            >
                              <span className="truncate">{span.guest_name}</span>
                            </Link>
                          ) : (
                            <span className="sr-only">{span.state === "paused" ? "Paused" : "Free"}</span>
                          )}
                        </td>
                      ))}
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
            <p className="border-t border-[var(--color-border)] px-6 py-3 text-sm text-[var(--color-ink-muted)]">
              {calendar.summary.occupancy_rate}% occupied · {calendar.summary.confirmed_bookings} confirmed ·{" "}
              {calendar.summary.pending_bookings} open · {calendar.summary.available_room_nights} free room nights
            </p>
          </>
        )}
      </section>
    </div>
  );
}
