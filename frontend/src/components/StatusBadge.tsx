import type { AvailabilityStatus, BookingSource, BookingStatus, Role } from "../types";

export function AvailabilityBadge({ status }: { status: AvailabilityStatus }) {
  const isOpen = status === "open";
  return (
    <span
      className={`inline-flex items-center gap-1.5 rounded-full px-2.5 py-0.5 text-xs font-medium ${
        isOpen
          ? "bg-[var(--color-brand-soft)] text-[var(--color-brand)]"
          : "bg-[var(--color-amber-soft)] text-[var(--color-amber-ink)]"
      }`}
    >
      <span
        className={`h-1.5 w-1.5 rounded-full ${isOpen ? "bg-[var(--color-herb)]" : "bg-[#d97706]"}`}
      />
      {isOpen ? "Open" : "Paused"}
    </span>
  );
}

export function BookingStatusBadge({ status }: { status: BookingStatus }) {
  const styles: Record<BookingStatus, string> = {
    open: "bg-[var(--color-amber-soft)] text-[var(--color-amber-ink)]",
    confirmed: "bg-[var(--color-brand-soft)] text-[var(--color-brand)]",
    cancelled: "bg-[var(--color-danger-soft)] text-[var(--color-danger)]",
  };
  const labels: Record<BookingStatus, string> = {
    open: "Open",
    confirmed: "Confirmed",
    cancelled: "Cancelled",
  };
  return (
    <span className={`inline-flex items-center rounded-full px-2.5 py-0.5 text-xs font-medium ${styles[status]}`}>
      {labels[status]}
    </span>
  );
}

export function BookingSourceBadge({ source }: { source: BookingSource }) {
  return (
    <span className="inline-flex items-center rounded-full bg-[var(--color-surface-muted)] px-2.5 py-0.5 text-xs font-medium text-[var(--color-ink-muted)]">
      {source === "whatsapp" ? "WhatsApp" : "Manual"}
    </span>
  );
}

export function RoleBadge({ role }: { role: Role }) {
  const isOwner = role === "owner";
  return (
    <span
      className={`inline-flex items-center rounded-full px-2.5 py-0.5 text-xs font-medium ${
        isOwner
          ? "bg-[var(--color-brand)] text-white"
          : "bg-[var(--color-surface-muted)] text-[var(--color-ink-muted)]"
      }`}
    >
      {isOwner ? "Owner" : "Admin"}
    </span>
  );
}

export function floorLabel(floor: string): string {
  return floor === "ground_floor" ? "Ground floor" : "First floor";
}
