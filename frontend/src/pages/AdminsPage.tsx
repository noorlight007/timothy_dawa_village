import { useState, type FormEvent } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Plus, Trash2 } from "lucide-react";
import { apiRequest } from "../api/client";
import { useAuth } from "../auth/AuthContext";
import type { AdminUser, PaginatedResponse } from "../types";
import { ConfirmDialog } from "../components/ConfirmDialog";
import { Modal } from "../components/Modal";
import { RoleBadge } from "../components/StatusBadge";

export function AdminsPage() {
  const { user: currentUser } = useAuth();
  const queryClient = useQueryClient();
  const [modalOpen, setModalOpen] = useState(false);
  const [deletingAdmin, setDeletingAdmin] = useState<AdminUser | null>(null);
  const [name, setName] = useState("");
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [formError, setFormError] = useState("");
  const [actionError, setActionError] = useState("");

  const { data, isLoading } = useQuery({
    queryKey: ["admins"],
    queryFn: () => apiRequest<PaginatedResponse<AdminUser>>("/api/v1/admins/?page_size=100"),
  });

  const createMutation = useMutation({
    mutationFn: () =>
      apiRequest<AdminUser>("/api/v1/admins/", {
        method: "POST",
        body: JSON.stringify({ name: name.trim(), email: email.trim(), password }),
      }),
    onSuccess: () => {
      setModalOpen(false);
      setName("");
      setEmail("");
      setPassword("");
      setFormError("");
      queryClient.invalidateQueries({ queryKey: ["admins"] });
    },
    onError: (err) => setFormError(err instanceof Error ? err.message : "Could not add admin."),
  });

  const deleteMutation = useMutation({
    mutationFn: (id: number) => apiRequest(`/api/v1/admins/${id}/`, { method: "DELETE" }),
    onSuccess: () => {
      setDeletingAdmin(null);
      setActionError("");
      queryClient.invalidateQueries({ queryKey: ["admins"] });
    },
    onError: (err) => {
      setDeletingAdmin(null);
      setActionError(err instanceof Error ? err.message : "Could not delete admin.");
    },
  });

  const handleSubmit = (e: FormEvent) => {
    e.preventDefault();
    setFormError("");
    createMutation.mutate();
  };

  const admins = data?.results ?? [];
  const isOwner = currentUser?.role === "owner";

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-end justify-between gap-4">
        <div>
          <h1 className="font-display text-3xl sm:text-4xl font-medium text-[var(--color-ink)]">
            Admins
          </h1>
          <p className="mt-1 text-sm text-[var(--color-ink-muted)]">
            There is one owner account. Only the owner can remove admins, and each user updates their own profile.
          </p>
        </div>
        <button
          type="button"
          onClick={() => {
            setFormError("");
            setModalOpen(true);
          }}
          className="inline-flex items-center gap-2 rounded-lg bg-[var(--color-brand)] px-4 py-2 text-sm font-medium text-white transition hover:bg-[var(--color-brand-hover)]"
        >
          <Plus className="h-4 w-4" />
          Add admin
        </button>
      </div>

      {actionError && (
        <div className="rounded-lg bg-[var(--color-danger-soft)] px-4 py-3 text-sm text-[var(--color-danger)]">
          {actionError}
        </div>
      )}

      {isLoading ? (
        <div className="py-12 text-sm text-[var(--color-ink-muted)]">Loading team...</div>
      ) : (
        <div className="overflow-x-auto rounded-xl border border-[var(--color-border)] bg-white">
          <table className="w-full text-left text-sm">
            <thead className="border-b border-[var(--color-border)] bg-[var(--color-canvas)] text-xs font-medium text-[var(--color-ink-muted)]">
              <tr>
                <th scope="col" className="px-6 py-3">Name</th>
                <th scope="col" className="px-6 py-3">Email</th>
                <th scope="col" className="px-6 py-3">Role</th>
                <th scope="col" className="px-6 py-3">Added</th>
                {isOwner && <th scope="col" className="px-6 py-3 text-right">Actions</th>}
              </tr>
            </thead>
            <tbody className="divide-y divide-[var(--color-border)]">
              {admins.map((member) => (
                <tr key={member.id} className="hover:bg-[var(--color-canvas)]/50">
                  <td className="px-6 py-4 font-medium text-[var(--color-ink)]">
                    {member.name}
                    {member.id === currentUser?.id && (
                      <span className="ml-2 text-xs font-normal text-[var(--color-ink-muted)]">(You)</span>
                    )}
                  </td>
                  <td className="px-6 py-4 text-[var(--color-ink-muted)]">{member.email}</td>
                  <td className="px-6 py-4"><RoleBadge role={member.role} /></td>
                  <td className="px-6 py-4 tabular-nums text-[var(--color-ink-muted)]">
                    {new Date(member.created_at).toLocaleDateString()}
                  </td>
                  {isOwner && (
                    <td className="px-6 py-4 text-right">
                      {member.role === "admin" ? (
                        <button
                          type="button"
                          onClick={() => setDeletingAdmin(member)}
                          className="inline-flex items-center gap-1 rounded-lg px-2.5 py-1.5 text-xs font-medium text-[var(--color-danger)] hover:bg-[var(--color-danger-soft)]"
                        >
                          <Trash2 className="h-3.5 w-3.5" />
                          Delete
                        </button>
                      ) : (
                        <span className="text-xs text-[var(--color-ink-muted)]">Protected</span>
                      )}
                    </td>
                  )}
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}

      <Modal
        open={modalOpen}
        onClose={() => setModalOpen(false)}
        title="Add new admin"
        description="Admins have full access to manage rooms, bookings, hotel info, and add other admins."
        maxWidthClass="max-w-md"
      >
        <form onSubmit={handleSubmit} className="space-y-4">
          {formError && (
            <div className="rounded-lg bg-[var(--color-danger-soft)] px-4 py-3 text-sm text-[var(--color-danger)]">
              {formError}
            </div>
          )}
          <div>
            <label htmlFor="adm-name" className="block text-sm font-medium text-[var(--color-ink)]">
              Full name
            </label>
            <input
              id="adm-name"
              required
              autoFocus
              autoComplete="name"
              value={name}
              onChange={(e) => setName(e.target.value)}
              placeholder="Jane Doe"
              className="mt-1.5 w-full rounded-lg border border-[var(--color-border)] bg-white px-3.5 py-2 text-sm focus:border-[var(--color-brand)] focus:outline-none"
            />
          </div>
          <div>
            <label htmlFor="adm-email" className="block text-sm font-medium text-[var(--color-ink)]">
              Email address
            </label>
            <input
              id="adm-email"
              type="email"
              required
              autoComplete="email"
              value={email}
              onChange={(e) => setEmail(e.target.value)}
              placeholder="jane@dawavillage.com"
              className="mt-1.5 w-full rounded-lg border border-[var(--color-border)] bg-white px-3.5 py-2 text-sm focus:border-[var(--color-brand)] focus:outline-none"
            />
          </div>
          <div>
            <label htmlFor="adm-password" className="block text-sm font-medium text-[var(--color-ink)]">
              Password
            </label>
            <input
              id="adm-password"
              type="password"
              required
              minLength={8}
              autoComplete="new-password"
              value={password}
              onChange={(e) => setPassword(e.target.value)}
              placeholder="At least 8 characters"
              className="mt-1.5 w-full rounded-lg border border-[var(--color-border)] bg-white px-3.5 py-2 text-sm focus:border-[var(--color-brand)] focus:outline-none"
            />
          </div>
          <div className="flex items-center justify-end gap-3 pt-2 border-t border-[var(--color-border)]">
            <button
              type="button"
              onClick={() => setModalOpen(false)}
              className="rounded-lg border border-[var(--color-border)] bg-white px-4 py-2 text-sm font-medium text-[var(--color-ink)] hover:bg-[var(--color-surface-muted)]"
            >
              Cancel
            </button>
            <button
              type="submit"
              disabled={createMutation.isPending}
              className="rounded-lg bg-[var(--color-brand)] px-4 py-2 text-sm font-medium text-white hover:bg-[var(--color-brand-hover)] disabled:opacity-60"
            >
              {createMutation.isPending ? "Adding..." : "Add admin"}
            </button>
          </div>
        </form>
      </Modal>

      <ConfirmDialog
        open={Boolean(deletingAdmin)}
        title={`Remove ${deletingAdmin?.name}?`}
        message="This admin will immediately lose access to the Dawa Village dashboard."
        confirmLabel="Remove admin"
        loading={deleteMutation.isPending}
        onConfirm={() => deletingAdmin && deleteMutation.mutate(deletingAdmin.id)}
        onClose={() => setDeletingAdmin(null)}
      />
    </div>
  );
}
