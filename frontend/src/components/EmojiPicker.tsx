import { useEffect, useRef, useState } from "react";
import { Smile } from "lucide-react";

const GROUPS: { label: string; emojis: string[] }[] = [
  {
    label: "Smileys",
    emojis: "😀 😃 😄 😁 😅 😂 🤣 🙂 😉 😊 😇 🥰 😍 😘 😋 😎 🤩 🥳 🤗 🤔 😐 😴 😌 😔 😢 😭 😮 😱 😬 🙄 😡 🤒".split(" "),
  },
  {
    label: "Hands and hearts",
    emojis: "👍 👎 👌 ✌️ 🤞 👋 🙌 👏 🙏 🤝 💪 👉 👈 👆 👇 ☝️ ❤️ 🧡 💛 💚 💙 💜 🤍 💔 💯 ✨ 🎉 🎁".split(" "),
  },
  {
    label: "Stay and travel",
    emojis: "🏡 🏨 🛏️ 🛁 🚿 🔑 🧳 🚗 🚕 ✈️ 🗺️ 📍 🏊 🌴 🌿 🌺 🌞 🌙 ⭐ 🌧️ 🔥 🐘 🦒 🦁".split(" "),
  },
  {
    label: "Food and drink",
    emojis: "🍽️ 🍳 🥐 🍞 🥗 🍛 🍲 🍕 🍗 🐟 🍌 🍍 🥭 🍉 🍰 🎂 ☕ 🍵 🧃 🍷 🍺 🥂".split(" "),
  },
  {
    label: "Symbols",
    emojis: "✅ ❌ ⚠️ ❓ ❗ 📅 ⏰ 📞 💬 📷 📄 💵 💳 🧾 📌 🔔 ➡️ ⬅️".split(" "),
  },
];

/** Button with a popover of emojis. Stays open so several can be picked in a row. */
export function EmojiPicker({ onPick }: { onPick: (emoji: string) => void }) {
  const [open, setOpen] = useState(false);
  const rootRef = useRef<HTMLDivElement>(null);
  const buttonRef = useRef<HTMLButtonElement>(null);

  useEffect(() => {
    if (!open) return;
    const onPointerDown = (e: PointerEvent) => {
      if (!rootRef.current?.contains(e.target as Node)) setOpen(false);
    };
    const onKeyDown = (e: KeyboardEvent) => {
      if (e.key !== "Escape") return;
      setOpen(false);
      buttonRef.current?.focus();
    };
    document.addEventListener("pointerdown", onPointerDown);
    document.addEventListener("keydown", onKeyDown);
    return () => {
      document.removeEventListener("pointerdown", onPointerDown);
      document.removeEventListener("keydown", onKeyDown);
    };
  }, [open]);

  return (
    <div ref={rootRef} className="relative">
      <button
        ref={buttonRef}
        type="button"
        onClick={() => setOpen(!open)}
        aria-label="Add an emoji"
        aria-expanded={open}
        title="Add an emoji"
        className={`rounded-lg border border-[var(--color-border)] p-2 hover:bg-[var(--color-surface-muted)] ${
          open ? "bg-[var(--color-brand-soft)] text-[var(--color-brand)]" : "text-[var(--color-ink-muted)]"
        }`}
      >
        <Smile className="h-4 w-4" />
      </button>
      {open && (
        <div
          role="group"
          aria-label="Emojis"
          className="absolute bottom-full left-0 z-20 mb-2 max-h-72 w-72 max-w-[calc(100vw-6rem)] overflow-y-auto rounded-xl border border-[var(--color-border)] bg-white p-3 shadow-lg"
        >
          {GROUPS.map((group) => (
            <section key={group.label} aria-label={group.label} className="mb-2 last:mb-0">
              <div className="mb-1 text-[11px] font-medium text-[var(--color-ink-muted)]">{group.label}</div>
              <div className="grid grid-cols-[repeat(auto-fill,minmax(2rem,1fr))]">
                {group.emojis.map((emoji) => (
                  <button
                    key={emoji}
                    type="button"
                    onClick={() => onPick(emoji)}
                    className="flex h-8 items-center justify-center rounded-md text-xl leading-none hover:bg-[var(--color-surface-muted)]"
                  >
                    {emoji}
                  </button>
                ))}
              </div>
            </section>
          ))}
        </div>
      )}
    </div>
  );
}
