import { useEffect, useState, type FormEvent } from "react";
import { Check } from "lucide-react";
import { apiRequest } from "../api/client";
import { useAuth } from "../auth/AuthContext";
import type { AdminUser } from "../types";
import { RoleBadge } from "../components/StatusBadge";

export function ProfilePage() {
  const { user, refreshUser } = useAuth();
  const [name, setName] = useState("");
  const [email, setEmail] = useState("");
  const [currentPassword, setCurrentPassword] = useState("");
  const [newPassword, setNewPassword] = useState("");
  const [saving, setSaving] = useState(false);
  const [savedNotice, setSavedNotice] = useState(false);
  const [error, setError] = useState("");

  useEffect(() => {
    if (!user) return;
    setName(user.name);
    setEmail(user.email);
  }, [user]);

  const handleSubmit = async (e: FormEvent) => {
    e.preventDefault();
    setSaving(true);
    setError("");
    setSavedNotice(false);
    try {
      const payload: Record<string, string> = {
        name: name.trim(),
        email: email.trim(),
      };
      if (newPassword) {
        payload.current_password = currentPassword;
        payload.password = newPassword;
      }
      await apiRequest<AdminUser>("/api/v1/auth/me/", {
        method: "PATCH",
        body: JSON.stringify(payload),
      });
      await refreshUser();
      setCurrentPassword("");
      setNewPassword("");
      setSavedNotice(true);
      setTimeout(() => setSavedNotice(false), 3000);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not update profile.");
    } finally {
      setSaving(false);
    }
  };

  return (
    <div className="space-y-6 max-w-xl">
      <div className="flex items-center justify-between gap-4">
        <div>
          <h1 className="font-display text-3xl sm:text-4xl font-medium text-[var(--color-ink)]">
            Account
          </h1>
          <p className="mt-1 text-sm text-[var(--color-ink-muted)]">
            Update your own name, email address, or password.
          </p>
        </div>
        {user && <RoleBadge role={user.role} />}
      </div>

      <form onSubmit={handleSubmit} className="space-y-5 rounded-xl border border-[var(--color-border)] bg-white p-6">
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

        <div>
          <label htmlFor="prof-name" className="block text-sm font-medium text-[var(--color-ink)]">
            Name
          </label>
          <input
            id="prof-name"
            required
            autoComplete="name"
            value={name}
            onChange={(e) => setName(e.target.value)}
            className="mt-1.5 w-full rounded-lg border border-[var(--color-border)] bg-white px-3.5 py-2 text-sm focus:border-[var(--color-brand)] focus:outline-none"
          />
        </div>

        <div>
          <label htmlFor="prof-email" className="block text-sm font-medium text-[var(--color-ink)]">
            Email address
          </label>
          <input
            id="prof-email"
            type="email"
            required
            autoComplete="email"
            value={email}
            onChange={(e) => setEmail(e.target.value)}
            className="mt-1.5 w-full rounded-lg border border-[var(--color-border)] bg-white px-3.5 py-2 text-sm focus:border-[var(--color-brand)] focus:outline-none"
          />
        </div>

        <div className="border-t border-[var(--color-border)] pt-5 space-y-4">
          <div>
            <h2 className="text-sm font-medium text-[var(--color-ink)]">Change password</h2>
            <p className="text-xs text-[var(--color-ink-muted)] mt-0.5">
              Leave blank to keep your current password.
            </p>
          </div>
          <div>
            <label htmlFor="prof-cur-pw" className="block text-sm font-medium text-[var(--color-ink)]">
              Current password
            </label>
            <input
              id="prof-cur-pw"
              type="password"
              autoComplete="current-password"
              value={currentPassword}
              onChange={(e) => setCurrentPassword(e.target.value)}
              className="mt-1.5 w-full rounded-lg border border-[var(--color-border)] bg-white px-3.5 py-2 text-sm focus:border-[var(--color-brand)] focus:outline-none"
            />
          </div>
          <div>
            <label htmlFor="prof-new-pw" className="block text-sm font-medium text-[var(--color-ink)]">
              New password
            </label>
            <input
              id="prof-new-pw"
              type="password"
              minLength={8}
              autoComplete="new-password"
              value={newPassword}
              onChange={(e) => setNewPassword(e.target.value)}
              placeholder="At least 8 characters"
              className="mt-1.5 w-full rounded-lg border border-[var(--color-border)] bg-white px-3.5 py-2 text-sm focus:border-[var(--color-brand)] focus:outline-none"
            />
          </div>
        </div>

        <div className="flex justify-end pt-2 border-t border-[var(--color-border)]">
          <button
            type="submit"
            disabled={saving}
            className="rounded-lg bg-[var(--color-brand)] px-5 py-2.5 text-sm font-medium text-white transition hover:bg-[var(--color-brand-hover)] disabled:opacity-60"
          >
            {saving ? "Saving..." : "Save changes"}
          </button>
        </div>
      </form>
    </div>
  );
}
