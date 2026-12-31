import { useEffect, useState, type FormEvent } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Link } from "react-router-dom";
import { apiRequest } from "../api/client";
import { normalizeWhatsAppNumber, templateParameterLabels } from "../api/whatsapp";
import type { PaginatedResponse, WhatsAppTemplate } from "../types";
import { Modal } from "./Modal";

interface SendTemplateModalProps {
  open: boolean;
  /** Fixed recipient. Leave out to ask for a number (new contact). */
  wpNumber?: string | null;
  recipientName?: string;
  initialTemplateId?: number | null;
  onClose: () => void;
  onSent: (wpNumber: string) => void;
}

const FIELD =
  "mt-1.5 w-full rounded-lg border border-[var(--color-border)] bg-white px-3.5 py-2 text-sm focus:border-[var(--color-brand)] focus:outline-none";
const LABEL = "block text-sm font-medium text-[var(--color-ink)]";

export function SendTemplateModal({
  open,
  wpNumber,
  recipientName,
  initialTemplateId,
  onClose,
  onSent,
}: SendTemplateModalProps) {
  const queryClient = useQueryClient();
  const [number, setNumber] = useState("");
  const [templateId, setTemplateId] = useState("");
  const [values, setValues] = useState<string[]>([]);
  const [error, setError] = useState("");

  const { data, isLoading, isError } = useQuery({
    queryKey: ["whatsapp-templates"],
    queryFn: () =>
      apiRequest<PaginatedResponse<WhatsAppTemplate>>("/api/v1/whatsapp/templates/?page_size=100"),
    enabled: open,
  });
  const templates = data?.results ?? [];
  const template = templates.find((t) => String(t.id) === templateId);
  const labels = templateParameterLabels(template?.template_parameters);

  useEffect(() => {
    if (!open) return;
    setNumber("");
    setTemplateId(initialTemplateId ? String(initialTemplateId) : "");
    setValues([]);
    setError("");
  }, [open, initialTemplateId, wpNumber]);

  const sendMutation = useMutation({
    mutationFn: ({ to, tpl }: { to: string; tpl: WhatsAppTemplate }) =>
      apiRequest("/api/v1/whatsapp/templates/send/", {
        method: "POST",
        body: JSON.stringify({
          wp_number: to,
          template_name: tpl.template_name,
          template_language: tpl.template_language,
          template_parameters: labels.map((_, i) => (values[i] ?? "").trim()),
        }),
      }),
    onSuccess: (_, { to }) => {
      queryClient.invalidateQueries({ queryKey: ["whatsapp-messages", to] });
      queryClient.invalidateQueries({ queryKey: ["whatsapp-contacts"] });
      queryClient.invalidateQueries({ queryKey: ["dashboard-stats"] });
      onSent(to);
    },
    onError: (err) => setError(err instanceof Error ? err.message : "Could not send the template."),
  });

  const handleSubmit = (e: FormEvent) => {
    e.preventDefault();
    setError("");
    const to = wpNumber || normalizeWhatsAppNumber(number);
    if (!to) {
      setError("Enter the full number with its country code, for example +256 700 123456.");
      return;
    }
    if (!template) {
      setError("Choose a template to send.");
      return;
    }
    if (labels.some((_, i) => !values[i]?.trim())) {
      setError("Fill in every template value.");
      return;
    }
    sendMutation.mutate({ to, tpl: template });
  };

  return (
    <Modal
      open={open}
      onClose={onClose}
      title={wpNumber ? "Send template" : "New chat"}
      description={
        wpNumber
          ? `To ${recipientName || wpNumber}`
          : "WhatsApp requires an approved template to start a conversation."
      }
      maxWidthClass="max-w-md"
    >
      <form onSubmit={handleSubmit} className="space-y-4">
        {error && (
          <div role="alert" className="break-words rounded-lg bg-[var(--color-danger-soft)] px-4 py-3 text-sm text-[var(--color-danger)]">
            {error}
          </div>
        )}

        {!wpNumber && (
          <div>
            <label htmlFor="tpl-number" className={LABEL}>
              WhatsApp number
            </label>
            <input
              id="tpl-number"
              type="tel"
              required
              autoComplete="off"
              value={number}
              onChange={(e) => setNumber(e.target.value)}
              placeholder="+256 700 123456"
              className={`${FIELD} tabular-nums`}
            />
          </div>
        )}

        <div>
          <label htmlFor="tpl-choice" className={LABEL}>
            Template
          </label>
          <select
            id="tpl-choice"
            required
            disabled={isLoading || templates.length === 0}
            value={templateId}
            onChange={(e) => {
              setTemplateId(e.target.value);
              setValues([]);
            }}
            className={FIELD}
          >
            <option value="">{isLoading ? "Loading templates..." : "Choose a template"}</option>
            {templates.map((t) => (
              <option key={t.id} value={t.id}>
                {t.template_name} ({t.template_language})
              </option>
            ))}
          </select>
          {isError && (
            <p className="mt-1.5 text-xs text-[var(--color-danger)]">
              Templates could not be loaded. Close this window and try again.
            </p>
          )}
          {!isLoading && !isError && templates.length === 0 && (
            <p className="mt-1.5 text-xs text-[var(--color-ink-muted)]">
              No templates saved yet.{" "}
              <Link to="/templates" className="font-medium text-[var(--color-brand)] underline">
                Add a template
              </Link>
            </p>
          )}
        </div>

        {labels.map((label, i) => (
          <div key={`${templateId}-${i}`}>
            <label htmlFor={`tpl-value-${i}`} className={LABEL}>
              {label}
            </label>
            <input
              id={`tpl-value-${i}`}
              required
              value={values[i] ?? ""}
              onChange={(e) => {
                const next = [...values];
                next[i] = e.target.value;
                setValues(next);
              }}
              className={FIELD}
            />
          </div>
        ))}

        <p className="text-xs text-[var(--color-ink-muted)]">
          Sending turns auto-bot off for this guest.
        </p>

        <div className="flex items-center justify-end gap-3 border-t border-[var(--color-border)] pt-4">
          <button
            type="button"
            onClick={onClose}
            className="rounded-lg border border-[var(--color-border)] bg-white px-4 py-2 text-sm font-medium text-[var(--color-ink)] hover:bg-[var(--color-surface-muted)]"
          >
            Cancel
          </button>
          <button
            type="submit"
            disabled={sendMutation.isPending}
            className="rounded-lg bg-[var(--color-brand)] px-4 py-2 text-sm font-medium text-white hover:bg-[var(--color-brand-hover)] disabled:opacity-60"
          >
            {sendMutation.isPending ? "Sending..." : "Send template"}
          </button>
        </div>
      </form>
    </Modal>
  );
}
