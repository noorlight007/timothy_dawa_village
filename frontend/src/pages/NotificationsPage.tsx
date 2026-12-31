import { useState } from "react";
import { keepPreviousData, useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Link } from "react-router-dom";
import { Check, CheckCheck } from "lucide-react";
import { apiRequest } from "../api/client";
import type { BookingNotification, PaginatedResponse } from "../types";

const PAGE_SIZE = 20;

export function NotificationsPage() {
  const queryClient = useQueryClient();
  const [unreadOnly, setUnreadOnly] = useState(false);
  const [page, setPage] = useState(1);
  const [actionError, setActionError] = useState("");

  const params = new URLSearchParams({ page: String(page), page_size: String(PAGE_SIZE) });
  if (unreadOnly) params.set("is_read", "false");

  const { data, isLoading, isError } = useQuery({
    queryKey: ["booking-notifications", unreadOnly, page],
    queryFn: () =>
      apiRequest<PaginatedResponse<BookingNotification>>(
        `/api/v1/bookings/notifications/?${params.toString()}`
      ),
    placeholderData: keepPreviousData,
    refetchInterval: 15_000,
  });

  const markRead = useMutation({
    mutationFn: (id: number | "all") =>
      apiRequest(
        id === "all"
          ? "/api/v1/bookings/notifications/mark-all-read/"
          : `/api/v1/bookings/notifications/${id}/mark-read/`,
        { method: "POST" }
      ),
    onSuccess: () => {
      setActionError("");
      // Unread pages shrink once items are read, so the current page may no longer exist.
      if (unreadOnly) setPage(1);
      queryClient.invalidateQueries({ queryKey: ["booking-notifications"] });
      queryClient.invalidateQueries({ queryKey: ["unread-counts"] });
    },
    onError: (err) =>
      setActionError(err instanceof Error ? err.message : "Could not update notifications."),
  });

  const notifications = data?.results ?? [];
  const pageButton =
    "rounded-lg border border-[var(--color-border)] bg-white px-3 py-1.5 text-sm font-medium text-[var(--color-ink)] hover:bg-[var(--color-surface-muted)] disabled:opacity-50";

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-end justify-between gap-4">
        <div>
          <h1 className="font-display text-3xl sm:text-4xl font-medium text-[var(--color-ink)]">
            Notifications
          </h1>
          <p className="mt-1 text-sm text-[var(--color-ink-muted)]">
            New, updated, confirmed, and cancelled bookings.
          </p>
        </div>
        <div className="flex flex-wrap items-center gap-2">
          <select
            aria-label="Filter notifications"
            value={unreadOnly ? "unread" : "all"}
            onChange={(e) => {
              setUnreadOnly(e.target.value === "unread");
              setPage(1);
            }}
            className="rounded-lg border border-[var(--color-border)] bg-white px-3.5 py-2 text-sm font-medium text-[var(--color-ink)] focus:border-[var(--color-brand)] focus:outline-none"
          >
            <option value="all">All</option>
            <option value="unread">Unread</option>
          </select>
          <button
            type="button"
            disabled={markRead.isPending}
            onClick={() => markRead.mutate("all")}
            className="inline-flex items-center gap-1.5 rounded-lg bg-[var(--color-brand)] px-4 py-2 text-sm font-medium text-white transition hover:bg-[var(--color-brand-hover)] disabled:opacity-60"
          >
            <CheckCheck className="h-4 w-4" />
            Mark all read
          </button>
        </div>
      </div>

      {actionError && (
        <div role="alert" className="rounded-lg bg-[var(--color-danger-soft)] px-4 py-3 text-sm text-[var(--color-danger)]">
          {actionError}
        </div>
      )}

      {isLoading ? (
        <div className="py-12 text-sm text-[var(--color-ink-muted)]">Loading notifications...</div>
      ) : isError ? (
        <div className="rounded-xl border border-[var(--color-danger-soft)] bg-white p-6 text-sm text-[var(--color-danger)]">
          Failed to load notifications. Please refresh the page.
        </div>
      ) : notifications.length === 0 ? (
        <div className="rounded-xl border border-[var(--color-border)] bg-white p-10 text-center">
          <p className="text-sm font-medium text-[var(--color-ink)]">
            {unreadOnly ? "You're all caught up" : "No notifications yet"}
          </p>
          <p className="mt-1 text-sm text-[var(--color-ink-muted)]">
            {unreadOnly
              ? "Every booking notification has been read."
              : "Booking activity will appear here."}
          </p>
        </div>
      ) : (
        <ul className="divide-y divide-[var(--color-border)] overflow-hidden rounded-xl border border-[var(--color-border)] bg-white">
          {notifications.map((item) => (
            <li
              key={item.id}
              className={`flex items-start gap-4 px-6 py-4 ${item.is_read ? "" : "bg-[var(--color-brand-soft)]/50"}`}
            >
              <div className="min-w-0 flex-1">
                <div className={`text-sm text-[var(--color-ink)] ${item.is_read ? "" : "font-semibold"}`}>
                  {!item.is_read && <span className="sr-only">Unread: </span>}
                  {item.booking_id ? (
                    <Link
                      to={`/bookings/${item.booking_id}`}
                      onClick={() => !item.is_read && markRead.mutate(item.id)}
                      className="hover:text-[var(--color-brand)] hover:underline"
                    >
                      {item.title}
                    </Link>
                  ) : (
                    item.title
                  )}
                </div>
                <p className="mt-0.5 text-sm text-[var(--color-ink-muted)]">{item.message}</p>
                <time dateTime={item.created_at} className="mt-1 block text-xs tabular-nums text-[var(--color-ink-muted)]">
                  {new Date(item.created_at).toLocaleString([], { dateStyle: "medium", timeStyle: "short" })}
                </time>
              </div>
              {!item.is_read && (
                <button
                  type="button"
                  disabled={markRead.isPending}
                  onClick={() => markRead.mutate(item.id)}
                  className="inline-flex shrink-0 items-center gap-1 rounded-lg px-2.5 py-1.5 text-xs font-medium text-[var(--color-brand)] hover:bg-white disabled:opacity-50"
                >
                  <Check className="h-3.5 w-3.5" />
                  Mark read
                </button>
              )}
            </li>
          ))}
        </ul>
      )}

      {data && data.count > PAGE_SIZE && (
        <div className="flex items-center justify-end gap-3 text-sm text-[var(--color-ink-muted)]">
          <button type="button" disabled={page === 1} onClick={() => setPage(page - 1)} className={pageButton}>
            Previous
          </button>
          <span className="tabular-nums">
            Page {page} of {Math.ceil(data.count / PAGE_SIZE)}
          </span>
          <button type="button" disabled={!data.next} onClick={() => setPage(page + 1)} className={pageButton}>
            Next
          </button>
        </div>
      )}
    </div>
  );
}
