import type { WhatsAppMediaType } from "../types";

// Mirrors ALLOWED_MEDIA in backend/apps/whatsapp/services/whatsapp_api.py.
const MEDIA_BY_EXTENSION: Record<string, { kind: WhatsAppMediaType; mime: string }> = {
  jpg: { kind: "image", mime: "image/jpeg" },
  jpeg: { kind: "image", mime: "image/jpeg" },
  png: { kind: "image", mime: "image/png" },
  mp4: { kind: "video", mime: "video/mp4" },
  "3gp": { kind: "video", mime: "video/3gpp" },
  aac: { kind: "audio", mime: "audio/aac" },
  mp3: { kind: "audio", mime: "audio/mpeg" },
  m4a: { kind: "audio", mime: "audio/mp4" },
  ogg: { kind: "audio", mime: "audio/ogg" },
  amr: { kind: "audio", mime: "audio/amr" },
  pdf: { kind: "document", mime: "application/pdf" },
  doc: { kind: "document", mime: "application/msword" },
  docx: {
    kind: "document",
    mime: "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
  },
  xls: { kind: "document", mime: "application/vnd.ms-excel" },
  xlsx: {
    kind: "document",
    mime: "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
  },
  ppt: { kind: "document", mime: "application/vnd.ms-powerpoint" },
  pptx: {
    kind: "document",
    mime: "application/vnd.openxmlformats-officedocument.presentationml.presentation",
  },
  txt: { kind: "document", mime: "text/plain" },
};

export const MEDIA_ACCEPT = Object.keys(MEDIA_BY_EXTENSION)
  .map((ext) => `.${ext}`)
  .join(",");

// Vercel rejects request bodies over 4.5 MB, below WhatsApp's own limits.
const MAX_MEDIA_BYTES = 4 * 1024 * 1024;

export interface Attachment {
  file: File;
  kind: WhatsAppMediaType;
}

function extensionOf(name: string): string {
  return name.split(".").pop()?.toLowerCase() ?? "";
}

export function prepareAttachment(file: File): Attachment {
  const match = MEDIA_BY_EXTENSION[extensionOf(file.name)];
  if (!match) {
    throw new Error("WhatsApp does not accept this file type. Use JPG, PNG, MP4, MP3, PDF or an Office file.");
  }
  if (file.size > MAX_MEDIA_BYTES) {
    throw new Error("This file is larger than 4 MB. Choose a smaller file.");
  }
  // Browsers report some types differently (e.g. audio/x-m4a) and the API matches them exactly.
  return { file: new File([file], file.name, { type: match.mime }), kind: match.kind };
}

/** Split stored message content into its text and the media link the backend appends to it. */
export function parseMessageContent(content: string): {
  text: string;
  media: { url: string; kind: WhatsAppMediaType } | null;
} {
  const match = content.match(/https?:\/\/\S+\/whatsapp_media\/\S+$/);
  if (!match) return { text: content, media: null };
  const kind = MEDIA_BY_EXTENSION[extensionOf(match[0])]?.kind ?? "document";
  return { text: content.slice(0, match.index).trim(), media: { url: match[0], kind } };
}

/** Same rule as the backend: digits only, country code first. Returns null when invalid. */
export function normalizeWhatsAppNumber(raw: string): string | null {
  const cleaned = raw.replace(/[\s().-]/g, "").replace(/^\++/, "");
  return /^[1-9]\d{6,14}$/.test(cleaned) ? cleaned : null;
}

/** template_parameters is free-form JSON, so accept strings or objects carrying a name. */
export function templateParameterLabels(parameters: unknown): string[] {
  if (!Array.isArray(parameters)) return [];
  return parameters.map((param, index) => {
    if (typeof param === "string" && param.trim()) return param;
    if (param && typeof param === "object") {
      const { name, label } = param as Record<string, unknown>;
      if (typeof label === "string" && label) return label;
      if (typeof name === "string" && name) return name;
    }
    return `Value ${index + 1}`;
  });
}
