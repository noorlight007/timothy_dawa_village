import { useState, type FormEvent } from "react";
import { Eye, EyeOff } from "lucide-react";
import { Navigate, useNavigate } from "react-router-dom";
import { useAuth } from "../auth/AuthContext";
import { Logo } from "../components/Logo";

export function LoginPage() {
  const { user, loading, login } = useAuth();
  const navigate = useNavigate();
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [showPassword, setShowPassword] = useState(false);
  const [error, setError] = useState("");
  const [submitting, setSubmitting] = useState(false);

  if (!loading && user) {
    return <Navigate to="/" replace />;
  }

  const handleSubmit = async (e: FormEvent) => {
    e.preventDefault();
    setError("");
    setSubmitting(true);
    try {
      await login(email.trim(), password);
      navigate("/", { replace: true });
    } catch (err) {
      setError(err instanceof Error ? err.message : "Invalid email or password.");
    } finally {
      setSubmitting(false);
    }
  };

  const inputClass =
    "w-full rounded-lg border border-[var(--color-border)] bg-white px-3.5 py-3 text-base sm:text-sm text-[var(--color-ink)] focus:border-[var(--color-brand)] focus:outline-none focus:ring-3 focus:ring-[var(--color-brand)]/15";

  return (
    <div className="flex min-h-dvh flex-col bg-[var(--color-canvas)] lg:grid lg:grid-cols-2 lg:p-4">
      <div className="relative h-52 shrink-0 overflow-hidden bg-[var(--color-brand)] text-white sm:h-64 lg:h-auto lg:rounded-2xl">
        <img
          src="/images/login-villa.webp"
          alt=""
          className="absolute inset-0 h-full w-full object-cover object-[50%_30%] lg:object-top"
        />
        <div
          className="absolute inset-0 bg-gradient-to-t from-[#07150f]/95 via-[#07150f]/50 to-[#07150f]/30"
          aria-hidden="true"
        />
        <div className="relative flex h-full flex-col justify-between p-6 lg:p-10">
          <div className="flex items-center gap-3">
            <Logo className="h-11 w-11" />
            <span className="font-display text-2xl font-medium">Dawa Village</span>
          </div>
          <div className="hidden max-w-md lg:block">
            <p className="font-display text-4xl leading-tight text-balance">
              Everything your guests need, in one calm place.
            </p>
            <p className="mt-4 text-sm leading-relaxed text-white/85">
              Rooms, bookings and WhatsApp chats for the Dawa Village team.
            </p>
            <p className="mt-8 text-xs text-white/75">Komamboga Rd, Kampala, Uganda</p>
          </div>
        </div>
      </div>

      <main className="flex flex-1 items-center justify-center px-6 py-10">
        <div className="w-full max-w-sm">
          <h1 className="font-display text-4xl font-medium text-[var(--color-ink)]">Welcome back</h1>
          <p className="mt-2 text-sm text-[var(--color-ink-muted)]">
            Sign in with your owner or admin account.
          </p>

          <form onSubmit={handleSubmit} className="mt-8 space-y-5">
            {error && (
              <div role="alert" className="rounded-lg bg-[var(--color-danger-soft)] px-4 py-3 text-sm text-[var(--color-danger)]">
                {error}
              </div>
            )}

            <div>
              <label htmlFor="login-email" className="mb-1.5 block text-sm font-medium text-[var(--color-ink)]">
                Email address
              </label>
              <input
                id="login-email"
                name="email"
                type="email"
                autoComplete="email"
                required
                autoFocus
                value={email}
                onChange={(e) => setEmail(e.target.value)}
                placeholder="name@example.com"
                className={inputClass}
              />
            </div>

            <div>
              <label htmlFor="login-password" className="mb-1.5 block text-sm font-medium text-[var(--color-ink)]">
                Password
              </label>
              <div className="relative">
                <input
                  id="login-password"
                  name="password"
                  type={showPassword ? "text" : "password"}
                  autoComplete="current-password"
                  required
                  value={password}
                  onChange={(e) => setPassword(e.target.value)}
                  className={`${inputClass} pr-12`}
                />
                <button
                  type="button"
                  onClick={() => setShowPassword(!showPassword)}
                  aria-label={showPassword ? "Hide password" : "Show password"}
                  className="absolute inset-y-0 right-0 flex w-11 items-center justify-center rounded-r-lg text-[var(--color-ink-muted)] hover:text-[var(--color-ink)]"
                >
                  {showPassword ? <EyeOff className="h-4 w-4" /> : <Eye className="h-4 w-4" />}
                </button>
              </div>
            </div>

            <button
              type="submit"
              disabled={submitting}
              className="w-full rounded-lg bg-[var(--color-brand)] px-4 py-3 text-sm font-medium text-white transition-colors hover:bg-[var(--color-brand-hover)] disabled:opacity-60"
            >
              {submitting ? "Signing in..." : "Sign in"}
            </button>
          </form>

          <p className="mt-8 text-xs text-[var(--color-ink-muted)]">
            Developers:{" "}
            <a href="/api/docs/" target="_blank" rel="noreferrer" className="font-medium text-[var(--color-brand)] underline">
              Open the API docs
            </a>
          </p>
        </div>
      </main>
    </div>
  );
}
