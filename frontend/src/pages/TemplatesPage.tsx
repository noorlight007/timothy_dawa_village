import { useState, type FormEvent } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useNavigate } from "react-router-dom";
import { Plus, Send } from "lucide-react";
import { apiRequest } from "../api/client";
import { templateParameterLabels } from "../api/whatsapp";
import { Modal } from "../components/Modal";
import { SendTemplateModal } from "../components/SendTemplateModal";
import type { PaginatedResponse, WhatsAppTemplate } from "../types";

const FIELD =
  "mt-1.5 w-full rounded-lg border border-[var(--color-border)] bg-white px-3.5 py-2 text-sm focus:border-[var(--color-brand)] focus:outline-none";
const LABEL = "block text-sm font-medium text-[var(--color-ink)]";

export function TemplatesPage() {
  const queryClient = useQueryClient();
  const navigate = useNavigate();
  const [modalOpen, setModalOpen] = useState(false);
  const [sendingId, setSendingId] = useState<number | null>(null);
  const [name, setName] = useState("");
  const [language, setLanguage] = useState("en");
  const [parameters, setParameters] = useState("");
  const [formError, setFormError] = useState("");

  const { data, isLoading, isError } = useQuery({
    queryKey: ["whatsapp-templates"],
    queryFn: () =>
      apiRequest<PaginatedResponse<WhatsAppTemplate>>("/api/v1/whatsapp/templates/?page_size=100"),
  });
  const templates = data?.results ?? [];

  const createMutation = useMutation({
    mutationFn: () =>
      apiRequest<WhatsAppTemplate>("/api/v1/whatsapp/templates/", {
        method: "POST",
        body: JSON.stringify({
          template_name: name.trim(),
          template_language: language.trim(),
          template_parameters: parameters
            .split("\n")
            .map((line) => line.trim())
            .filter(Boolean),
        }),
      }),
    onSuccess: () => {
      setModalOpen(false);
      setName("");
      setLanguage("en");
      setParameters("");
      queryClient.invalidateQueries({ queryKey: ["whatsapp-templates"] });
    },
    onError: (err) => setFormError(err instanceof Error ? err.message : "Could not save the template."),
  });

  const handleSubmit = (e: FormEvent) => {
    e.preventDefault();
    setFormError("");
    createMutation.mutate();
  };

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-end justify-between gap-4">
        <div>
          <h1 className="font-display text-3xl sm:text-4xl font-medium text-[var(--color-ink)]">
            Message templates
          </h1>
          <p className="mt-1 text-sm text-[var(--color-ink-muted)]">
            Approved WhatsApp templates for new contacts and chats older than 24 hours.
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
          Add template
        </button>
      </div>

      {isLoading ? (
        <div className="py-12 text-sm text-[var(--color-ink-muted)]">Loading templates...</div>
      ) : isError ? (
        <div className="rounded-xl border border-[var(--color-danger-soft)] bg-white p-6 text-sm text-[var(--color-danger)]">
          Failed to load templates. Please refresh the page.
        </div>
      ) : templates.length === 0 ? (
        <div className="rounded-xl border border-[var(--color-border)] bg-white p-10 text-center">
          <p className="text-sm font-medium text-[var(--color-ink)]">No templates yet</p>
          <p className="mt-1 text-sm text-[var(--color-ink-muted)]">
            Add one that Meta has already approved to start messaging new contacts.
          </p>
        </div>
      ) : (
        <div className="overflow-x-auto rounded-xl border border-[var(--color-border)] bg-white">
          <table className="w-full text-left text-sm">
            <thead className="border-b border-[var(--color-border)] bg-[var(--color-canvas)] text-xs font-medium text-[var(--color-ink-muted)]">
              <tr>
                <th scope="col" className="px-6 py-3">Name</th>
                <th scope="col" className="px-6 py-3">Language</th>
                <th scope="col" className="px-6 py-3">Values</th>
                <th scope="col" className="px-6 py-3 text-right">Actions</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-[var(--color-border)]">
              {templates.map((t) => (
                <tr key={t.id} className="hover:bg-[var(--color-canvas)]/50">
                  <td className="px-6 py-4 font-medium text-[var(--color-ink)]">{t.template_name}</td>
                  <td className="px-6 py-4 text-[var(--color-ink-muted)]">{t.template_language}</td>
                  <td className="px-6 py-4 text-[var(--color-ink-muted)]">
                    {templateParameterLabels(t.template_parameters).join(", ") || "None"}
                  </td>
                  <td className="px-6 py-4 text-right">
                    <button
                      type="button"
                      onClick={() => setSendingId(t.id)}
                      className="inline-flex items-center gap-1 rounded-lg px-2.5 py-1.5 text-xs font-medium text-[var(--color-brand)] hover:bg-[var(--color-brand-soft)]"
                    >
                      <Send className="h-3.5 w-3.5" />
                      Send
                    </button>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}

      <Modal
        open={modalOpen}
        onClose={() => setModalOpen(false)}
        title="Add template"
        description="The name and language must match a template already approved in Meta Business Manager."
        maxWidthClass="max-w-md"
      >
        <form onSubmit={handleSubmit} className="space-y-4">
          {formError && (
            <div role="alert" className="rounded-lg bg-[var(--color-danger-soft)] px-4 py-3 text-sm text-[var(--color-danger)]">
              {formError}
            </div>
          )}
          <div>
            <label htmlFor="new-tpl-name" className={LABEL}>Template name</label>
            <input
              id="new-tpl-name"
              required
              maxLength={150}
              value={name}
              onChange={(e) => setName(e.target.value)}
              placeholder="booking_follow_up"
              className={FIELD}
            />
          </div>
          <div>
            <label htmlFor="new-tpl-language" className={LABEL}>Language code</label>
            <input
              id="new-tpl-language"
              required
              maxLength={32}
              value={language}
              onChange={(e) => setLanguage(e.target.value)}
              placeholder="en"
              className={FIELD}
            />
          </div>
          <div>
            <label htmlFor="new-tpl-params" className={LABEL}>Values to fill in (optional)</label>
            <textarea
              id="new-tpl-params"
              rows={3}
              value={parameters}
              onChange={(e) => setParameters(e.target.value)}
              placeholder={"Guest name\nCheck-in date"}
              className={FIELD}
            />
            <p className="mt-1.5 text-xs text-[var(--color-ink-muted)]">
              One per line, in the order of {"{{1}}"}, {"{{2}}"} in the template.
            </p>
          </div>
          <div className="flex items-center justify-end gap-3 border-t border-[var(--color-border)] pt-4">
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
              {createMutation.isPending ? "Saving..." : "Save template"}
            </button>
          </div>
        </form>
      </Modal>

      <SendTemplateModal
        open={sendingId !== null}
        initialTemplateId={sendingId}
        onClose={() => setSendingId(null)}
        onSent={(wpNumber) => navigate(`/whatsapp?contact=${wpNumber}`)}
      />
    </div>
  );
}
