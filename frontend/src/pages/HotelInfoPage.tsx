import { useEffect, useState, type FormEvent } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Check, Plus, Trash2 } from "lucide-react";
import { apiRequest } from "../api/client";
import type { HotelProfile, WhatsAppConfig } from "../types";

/** Mirrors the API rule: 2-15 digits with country code, stored as +<digits>. Null when invalid. */
function normalizeWhatsAppNumber(raw: string): string | null {
  const digits = raw.replace(/[\s\-.()+]/g, "");
  return /^[1-9]\d{1,14}$/.test(digits) ? `+${digits}` : null;
}

const invalidNumberMessage = (raw: string) =>
  `"${raw}" is not a valid WhatsApp number. Include the country code, e.g. +256700123456.`;

export function HotelInfoPage() {
  const queryClient = useQueryClient();
  const { data, isLoading } = useQuery({
    queryKey: ["hotel-profile"],
    queryFn: () => apiRequest<HotelProfile>("/api/v1/hotel/"),
  });

  // Numbers that receive alerts right now, including the server fallback when none are saved.
  const { data: config } = useQuery({
    queryKey: ["whatsapp-config"],
    queryFn: () => apiRequest<WhatsAppConfig>("/api/v1/whatsapp/config/"),
  });

  const [villaName, setVillaName] = useState("");
  const [address, setAddress] = useState("");
  const [googleLocation, setGoogleLocation] = useState("");
  const [osmLocation, setOsmLocation] = useState("");
  const [openingHours, setOpeningHours] = useState("");
  const [whatsappNumber, setWhatsappNumber] = useState("");
  const [adminNotifyNumbers, setAdminNotifyNumbers] = useState<string[]>([]);
  const [newNotifyNumber, setNewNotifyNumber] = useState("");
  const [notifyError, setNotifyError] = useState("");
  const [about, setAbout] = useState("");
  const [socialLinks, setSocialLinks] = useState<string[]>([]);
  const [newLink, setNewLink] = useState("");
  const [savedNotice, setSavedNotice] = useState(false);
  const [error, setError] = useState("");

  useEffect(() => {
    if (!data) return;
    setVillaName(data.villa_name);
    setAddress(data.address);
    setGoogleLocation(data.google_location);
    setOsmLocation(data.openstreetmap_location);
    setOpeningHours(data.opening_hours);
    setWhatsappNumber(data.whatsapp_business_number ?? "+256 200 904000");
    setAdminNotifyNumbers(data.admin_notification_numbers ?? []);
    setAbout(data.about);
    setSocialLinks(data.social_links ?? []);
  }, [data]);

  const saveMutation = useMutation({
    mutationFn: (notifyNumbers: string[]) =>
      apiRequest<HotelProfile>("/api/v1/hotel/", {
        method: "PATCH",
        body: JSON.stringify({
          villa_name: villaName.trim(),
          address: address.trim(),
          google_location: googleLocation.trim(),
          openstreetmap_location: osmLocation.trim(),
          opening_hours: openingHours.trim(),
          whatsapp_business_number: whatsappNumber.trim(),
          admin_notification_numbers: notifyNumbers,
          about: about.trim(),
          social_links: socialLinks.map((s) => s.trim()).filter(Boolean),
        }),
      }),
    onSuccess: (updated) => {
      queryClient.setQueryData(["hotel-profile"], updated);
      queryClient.invalidateQueries({ queryKey: ["whatsapp-config"] });
      setError("");
      setSavedNotice(true);
      setTimeout(() => setSavedNotice(false), 3000);
    },
    onError: (err) => {
      setSavedNotice(false);
      setError(err instanceof Error ? err.message : "Could not save hotel info.");
    },
  });

  const addNotifyNumber = () => {
    const trimmed = newNotifyNumber.trim();
    if (!trimmed) return;
    const normalized = normalizeWhatsAppNumber(trimmed);
    if (!normalized) {
      setNotifyError(invalidNumberMessage(trimmed));
      return;
    }
    setAdminNotifyNumbers((prev) => (prev.includes(normalized) ? prev : [...prev, normalized]));
    setNewNotifyNumber("");
    setNotifyError("");
  };

  const addLink = () => {
    const trimmed = newLink.trim();
    if (!trimmed) return;
    setSocialLinks((prev) => [...prev, trimmed]);
    setNewLink("");
  };

  const handleSubmit = (e: FormEvent) => {
    e.preventDefault();
    // Include a number typed but not yet added, so saving never drops it silently.
    const entries = [...adminNotifyNumbers, newNotifyNumber].map((s) => s.trim()).filter(Boolean);
    const invalid = entries.find((entry) => !normalizeWhatsAppNumber(entry));
    if (invalid) {
      setNotifyError(invalidNumberMessage(invalid));
      document.getElementById("new-notify-number")?.scrollIntoView({ block: "center" });
      return;
    }
    setNotifyError("");
    const numbers = [...new Set(entries.map((entry) => normalizeWhatsAppNumber(entry) as string))];
    setAdminNotifyNumbers(numbers);
    setNewNotifyNumber("");
    saveMutation.mutate(numbers);
  };

  if (isLoading) {
    return <div className="py-12 text-sm text-[var(--color-ink-muted)]">Loading hotel profile...</div>;
  }

  return (
    <div className="space-y-6 max-w-3xl">
      <div>
        <h1 className="font-display text-3xl sm:text-4xl font-medium text-[var(--color-ink)]">
          Hotel info
        </h1>
        <p className="mt-1 text-sm text-[var(--color-ink-muted)]">
          These details power the WhatsApp AI concierge responses in real time.
        </p>
      </div>

      <form onSubmit={handleSubmit} className="space-y-6 rounded-xl border border-[var(--color-border)] bg-white p-6">
        {error && (
          <div className="rounded-lg bg-[var(--color-danger-soft)] px-4 py-3 text-sm text-[var(--color-danger)]">
            {error}
          </div>
        )}
        {savedNotice && (
          <div className="flex items-center gap-2 rounded-lg bg-[var(--color-brand-soft)] px-4 py-3 text-sm font-medium text-[var(--color-brand)]">
            <Check className="h-4 w-4" />
            Saved changes
          </div>
        )}

        <div className="grid gap-4 sm:grid-cols-2">
          <div>
            <label htmlFor="villa-name" className="block text-sm font-medium text-[var(--color-ink)]">
              Villa name
            </label>
            <input
              id="villa-name"
              required
              value={villaName}
              onChange={(e) => setVillaName(e.target.value)}
              className="mt-1.5 w-full rounded-lg border border-[var(--color-border)] bg-white px-3.5 py-2 text-sm focus:border-[var(--color-brand)] focus:outline-none"
            />
          </div>
          <div>
            <label htmlFor="opening-hours" className="block text-sm font-medium text-[var(--color-ink)]">
              Opening hours
            </label>
            <input
              id="opening-hours"
              value={openingHours}
              onChange={(e) => setOpeningHours(e.target.value)}
              placeholder="Monday-Saturday, 9:00 AM-5:00 PM"
              className="mt-1.5 w-full rounded-lg border border-[var(--color-border)] bg-white px-3.5 py-2 text-sm focus:border-[var(--color-brand)] focus:outline-none"
            />
          </div>
        </div>

        <div>
          <label htmlFor="whatsapp-number" className="block text-sm font-medium text-[var(--color-ink)]">
            WhatsApp Business number
          </label>
          <input
            id="whatsapp-number"
            value={whatsappNumber}
            onChange={(e) => setWhatsappNumber(e.target.value)}
            placeholder="+256 200 904000"
            className="mt-1.5 w-full rounded-lg border border-[var(--color-border)] bg-white px-3.5 py-2 text-sm tabular-nums focus:border-[var(--color-brand)] focus:outline-none"
          />
          <p className="mt-1 text-xs text-[var(--color-ink-muted)]">
            Shown on the WhatsApp Inbox page and shared by the AI concierge.
          </p>
        </div>

        <div className="space-y-3 rounded-lg border border-[var(--color-border)] bg-[var(--color-canvas)] p-4">
          <div>
            <label
              htmlFor="new-notify-number"
              className="block text-sm font-medium text-[var(--color-ink)]"
            >
              Admin WhatsApp notification numbers
            </label>
            <p className="mt-0.5 text-xs text-[var(--color-ink-muted)]">
              All numbers here receive WhatsApp template alerts for new bookings and admin-connect requests.
            </p>
          </div>

          <div className="flex gap-2">
            <input
              id="new-notify-number"
              type="tel"
              maxLength={32}
              value={newNotifyNumber}
              onChange={(e) => {
                setNewNotifyNumber(e.target.value);
                setNotifyError("");
              }}
              aria-invalid={Boolean(notifyError)}
              aria-describedby={notifyError ? "notify-number-error" : undefined}
              onKeyDown={(e) => {
                if (e.key === "Enter") {
                  e.preventDefault();
                  addNotifyNumber();
                }
              }}
              placeholder="+256700123456"
              className="min-w-0 flex-1 rounded-lg border border-[var(--color-border)] bg-white px-3.5 py-2 text-sm tabular-nums focus:border-[var(--color-brand)] focus:outline-none"
            />
            <button
              type="button"
              onClick={addNotifyNumber}
              className="inline-flex items-center gap-1.5 rounded-lg border border-[var(--color-border)] bg-white px-4 py-2 text-sm font-medium text-[var(--color-ink)] hover:bg-[var(--color-surface-muted)]"
            >
              <Plus className="h-4 w-4" />
              Add number
            </button>
          </div>

          {notifyError && (
            <p id="notify-number-error" role="alert" className="text-xs text-[var(--color-danger)]">
              {notifyError}
            </p>
          )}

          {adminNotifyNumbers.length === 0 ? (
            <p className="text-xs text-[var(--color-ink-muted)]">
              {data?.admin_notification_numbers?.length
                ? "All numbers removed. Save changes to use the server's default numbers, if any are set."
                : config?.admin_notification_numbers?.length
                  ? `No numbers saved. Alerts currently go to the server defaults: ${config.admin_notification_numbers.join(", ")}.`
                  : "No numbers saved. Add one to start receiving WhatsApp alerts."}
            </p>
          ) : (
            <div className="space-y-2">
              {adminNotifyNumbers.map((num, index) => (
                <div key={index} className="flex items-center gap-2">
                  <input
                    type="tel"
                    maxLength={32}
                    aria-label={`Admin WhatsApp number ${index + 1}`}
                    value={num}
                    onChange={(e) => {
                      const next = [...adminNotifyNumbers];
                      next[index] = e.target.value;
                      setAdminNotifyNumbers(next);
                      setNotifyError("");
                    }}
                    className="flex-1 rounded-lg border border-[var(--color-border)] bg-white px-3 py-1.5 text-sm tabular-nums text-[var(--color-ink)] focus:border-[var(--color-brand)] focus:outline-none"
                  />
                  <button
                    type="button"
                    onClick={() => {
                      setAdminNotifyNumbers((prev) => prev.filter((_, i) => i !== index));
                      setNotifyError("");
                    }}
                    aria-label={`Remove admin WhatsApp number ${index + 1}`}
                    className="rounded-lg p-1.5 text-[var(--color-danger)] hover:bg-[var(--color-danger-soft)]"
                  >
                    <Trash2 className="h-4 w-4" />
                  </button>
                </div>
              ))}
            </div>
          )}
        </div>

        <div>
          <label htmlFor="hotel-address" className="block text-sm font-medium text-[var(--color-ink)]">
            Address
          </label>
          <input
            id="hotel-address"
            value={address}
            onChange={(e) => setAddress(e.target.value)}
            className="mt-1.5 w-full rounded-lg border border-[var(--color-border)] bg-white px-3.5 py-2 text-sm focus:border-[var(--color-brand)] focus:outline-none"
          />
        </div>

        <div className="grid gap-4 sm:grid-cols-2">
          <div>
            <label htmlFor="google-loc" className="block text-sm font-medium text-[var(--color-ink)]">
              Google location
            </label>
            <input
              id="google-loc"
              value={googleLocation}
              onChange={(e) => setGoogleLocation(e.target.value)}
              placeholder="https://maps.app.goo.gl/..."
              className="mt-1.5 w-full rounded-lg border border-[var(--color-border)] bg-white px-3.5 py-2 text-sm focus:border-[var(--color-brand)] focus:outline-none"
            />
          </div>
          <div>
            <label htmlFor="osm-loc" className="block text-sm font-medium text-[var(--color-ink)]">
              OpenStreetMap location
            </label>
            <input
              id="osm-loc"
              value={osmLocation}
              onChange={(e) => setOsmLocation(e.target.value)}
              placeholder="https://www.openstreetmap.org/..."
              className="mt-1.5 w-full rounded-lg border border-[var(--color-border)] bg-white px-3.5 py-2 text-sm focus:border-[var(--color-brand)] focus:outline-none"
            />
          </div>
        </div>

        <div>
          <label htmlFor="hotel-about" className="block text-sm font-medium text-[var(--color-ink)]">
            About
          </label>
          <textarea
            id="hotel-about"
            rows={5}
            value={about}
            onChange={(e) => setAbout(e.target.value)}
            className="mt-1.5 w-full rounded-lg border border-[var(--color-border)] bg-white px-3.5 py-2 text-sm leading-relaxed focus:border-[var(--color-brand)] focus:outline-none"
          />
        </div>

        <div className="space-y-3">
          <div className="text-sm font-medium text-[var(--color-ink)]">Website and social links</div>

          <div className="flex gap-2">
            <input
              type="text"
              value={newLink}
              onChange={(e) => setNewLink(e.target.value)}
              onKeyDown={(e) => {
                if (e.key === "Enter") {
                  e.preventDefault();
                  addLink();
                }
              }}
              placeholder="Add website or social profile URL"
              className="flex-1 rounded-lg border border-[var(--color-border)] bg-white px-3.5 py-2 text-sm focus:border-[var(--color-brand)] focus:outline-none"
            />
            <button
              type="button"
              onClick={addLink}
              className="inline-flex items-center gap-1.5 rounded-lg border border-[var(--color-border)] bg-white px-4 py-2 text-sm font-medium text-[var(--color-ink)] hover:bg-[var(--color-surface-muted)]"
            >
              <Plus className="h-4 w-4" />
              Add link
            </button>
          </div>

          <div className="space-y-2 max-h-72 overflow-y-auto pr-1">
            {socialLinks.map((link, index) => (
              <div key={index} className="flex items-center gap-2">
                <input
                  type="text"
                  aria-label={`Social link ${index + 1}`}
                  value={link}
                  onChange={(e) => {
                    const next = [...socialLinks];
                    next[index] = e.target.value;
                    setSocialLinks(next);
                  }}
                  className="flex-1 rounded-lg border border-[var(--color-border)] bg-[var(--color-canvas)] px-3 py-1.5 text-sm text-[var(--color-ink)] focus:border-[var(--color-brand)] focus:bg-white focus:outline-none"
                />
                <button
                  type="button"
                  onClick={() => setSocialLinks((prev) => prev.filter((_, i) => i !== index))}
                  aria-label={`Remove link ${index + 1}`}
                  className="rounded-lg p-1.5 text-[var(--color-danger)] hover:bg-[var(--color-danger-soft)]"
                >
                  <Trash2 className="h-4 w-4" />
                </button>
              </div>
            ))}
          </div>
        </div>

        <div className="flex items-center justify-end border-t border-[var(--color-border)] pt-4">
          <button
            type="submit"
            disabled={saveMutation.isPending}
            className="rounded-lg bg-[var(--color-brand)] px-5 py-2.5 text-sm font-medium text-white transition hover:bg-[var(--color-brand-hover)] disabled:opacity-60"
          >
            {saveMutation.isPending ? "Saving..." : "Save changes"}
          </button>
        </div>
      </form>
    </div>
  );
}
