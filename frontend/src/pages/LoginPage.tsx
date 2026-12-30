import { useState, type CSSProperties, type FormEvent } from "react";
import { ArrowRight, Eye, EyeOff, Loader2, Lock, Mail } from "lucide-react";
import { Navigate, useNavigate } from "react-router-dom";
import { useAuth } from "../auth/AuthContext";
import { Logo } from "../components/Logo";

// left %, top %, size px, drift x px, drift y px, drift s, glow s, start offset s
const FIREFLIES = [
  [12, 62, 4, 40, -50, 9, 4.5, 0],
  [24, 48, 3, -30, -40, 11, 5.5, -2],
  [33, 72, 5, 50, -30, 10, 5, -3.5],
  [44, 40, 3, 30, 40, 12, 6, -1],
  [52, 66, 4, -45, -45, 9.5, 4, -4],
  [61, 30, 3, 25, 50, 13, 6.5, -2.5],
  [70, 78, 5, -35, -60, 10.5, 5, -1.5],
  [79, 55, 3, 30, -35, 11.5, 4.5, -5],
  [87, 70, 4, -50, -25, 9, 5.5, -3],
  [18, 28, 3, 45, 30, 12.5, 6, -4.5],
] as const;

const order = (i: number) => ({ "--i": i }) as CSSProperties;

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
    "w-full rounded-xl border border-[var(--color-border)] bg-white py-3.5 pl-10 pr-3.5 text-base sm:text-sm text-[var(--color-ink)] focus:border-[var(--color-brand)] transition-[border-color,box-shadow] duration-200 hover:border-[var(--color-herb)] focus:outline-none focus:ring-4 focus:ring-[var(--color-brand)]/15";

  return (
    <div className="flex min-h-dvh flex-col bg-[var(--color-canvas)] lg:grid lg:grid-cols-[1.15fr_1fr] lg:p-4">
      <div className="relative h-52 shrink-0 overflow-hidden bg-[var(--color-brand)] text-white sm:h-64 lg:h-auto lg:rounded-2xl">
        <img
          src="/images/login-villa.webp"
          alt=""
          className="login-photo absolute inset-0 h-full w-full object-cover object-[50%_30%] lg:object-top"
        />
        <div
          className="absolute inset-0 bg-gradient-to-t from-[#07150f]/95 via-[#07150f]/50 to-[#07150f]/30"
          aria-hidden="true"
        />
        <div className="absolute inset-0" aria-hidden="true">
          {FIREFLIES.map(([left, top, size, dx, dy, fly, glow, wait]) => (
            <span
              key={`${left}-${top}`}
              className="login-firefly"
              style={
                {
                  left: `${left}%`,
                  top: `${top}%`,
                  "--size": `${size}px`,
                  "--dx": `${dx}px`,
                  "--dy": `${dy}px`,
                  "--fly": `${fly}s`,
                  "--glow": `${glow}s`,
                  "--wait": `${wait}s`,
                } as CSSProperties
              }
            />
          ))}
        </div>
        <div className="relative flex h-full flex-col justify-between p-6 lg:p-10">
          <div className="flex items-center gap-3">
            <Logo animated className="h-12 w-12" />
            <span style={order(5)} className="login-rise font-display text-2xl font-medium">Dawa Village</span>
          </div>
          <div className="hidden max-w-md lg:block">
            <p style={order(4)} className="login-rise font-display text-4xl leading-tight text-balance xl:text-5xl xl:leading-[1.1]">
              Everything your guests need, in one calm place.
            </p>
            <p style={order(6)} className="login-rise mt-4 text-base leading-relaxed text-balance text-white/85">
              Rooms, bookings and WhatsApp chats for the Dawa Village team.
            </p>
            <p style={order(8)} className="login-rise mt-8 text-xs text-white/75">Komamboga Rd, Kampala, Uganda</p>
          </div>
        </div>
      </div>

      <main className="flex flex-1 items-center justify-center px-6 py-10">
        <div className="w-full max-w-sm">
          <h1 style={order(0)} className="login-rise font-display text-5xl tracking-tight font-medium text-[var(--color-ink)]">Welcome back</h1>
          <p style={order(1)} className="login-rise mt-3 text-base text-[var(--color-ink-muted)]">
            Sign in with your owner or admin account.
          </p>

          <form onSubmit={handleSubmit} className="mt-8 space-y-5">
            {error && (
              <div role="alert" className="login-error rounded-lg bg-[var(--color-danger-soft)] px-4 py-3 text-sm text-[var(--color-danger)]">
                {error}
              </div>
            )}

            <div style={order(2)} className="login-rise group">
              <label htmlFor="login-email" className="mb-1.5 block text-sm font-medium text-[var(--color-ink)]">
                Email address
              </label>
              <div className="relative">
                <Mail className="pointer-events-none absolute left-3.5 top-1/2 h-4 w-4 -translate-y-1/2 text-[var(--color-ink-muted)] transition-colors group-focus-within:text-[var(--color-brand)]" />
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
            </div>

            <div style={order(3)} className="login-rise group">
              <label htmlFor="login-password" className="mb-1.5 block text-sm font-medium text-[var(--color-ink)]">
                Password
              </label>
              <div className="relative">
                <Lock className="pointer-events-none absolute left-3.5 top-1/2 h-4 w-4 -translate-y-1/2 text-[var(--color-ink-muted)] transition-colors group-focus-within:text-[var(--color-brand)]" />
                <input
                  id="login-password"
                  name="password"
                  type={showPassword ? "text" : "password"}
                  autoComplete="current-password"
                  required
                  value={password}
                  onChange={(e) => setPassword(e.target.value)}
                  className={`${inputClass} !pr-12`}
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
              style={order(4)}
              className="login-rise group flex w-full items-center justify-center gap-2 rounded-xl bg-[var(--color-brand)] px-4 py-3.5 text-base font-medium text-white shadow-lg shadow-[var(--color-brand)]/20 transition-[background-color,box-shadow,scale] duration-200 hover:bg-[var(--color-brand-hover)] hover:shadow-xl hover:shadow-[var(--color-brand)]/30 active:scale-[0.98] disabled:opacity-60"
            >
              {submitting ? (
                <>
                  <Loader2 className="h-4 w-4 animate-spin" />
                  Signing in...
                </>
              ) : (
                <>
                  Sign in
                  <ArrowRight className="h-4 w-4 transition-transform duration-200 group-hover:translate-x-1" />
                </>
              )}
            </button>
          </form>
        </div>
      </main>
    </div>
  );
}
