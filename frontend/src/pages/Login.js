import { useState } from "react";
import { useNavigate, Link } from "react-router-dom";
import { useAuth } from "../contexts/AuthContext";
import { formatApiErrorDetail } from "../lib/api";
import { Fingerprint, ArrowRight } from "lucide-react";

export default function Login() {
  const { login } = useAuth();
  const navigate = useNavigate();
  const [email, setEmail] = useState("admin@clinic.com");
  const [password, setPassword] = useState("admin123");
  const [error, setError] = useState("");
  const [submitting, setSubmitting] = useState(false);

  const handleSubmit = async (e) => {
    e.preventDefault();
    setError("");
    setSubmitting(true);
    try {
      await login(email, password);
      navigate("/");
    } catch (err) {
      setError(formatApiErrorDetail(err.response?.data?.detail) || err.message);
    } finally {
      setSubmitting(false);
    }
  };

  return (
    <div className="min-h-screen flex">
      {/* Left form panel */}
      <div className="flex-1 flex flex-col justify-between px-10 md:px-20 py-12 bg-white">
        <div className="flex items-center gap-2">
          <div className="w-8 h-8 rounded-full bg-[var(--primary)] flex items-center justify-center">
            <Fingerprint size={18} strokeWidth={1.5} className="text-[var(--primary-fg)]" />
          </div>
          <span className="font-display text-lg">Rosewood</span>
        </div>

        <div className="max-w-md w-full">
          <p className="overline mb-6">Admin Portal</p>
          <h1 className="font-display text-5xl md:text-6xl tracking-tighter font-light leading-[1.05] mb-3">
            Welcome
            <br />
            <span className="text-[var(--primary)]">back.</span>
          </h1>
          <p className="text-[var(--muted)] mb-10 leading-relaxed">
            Sign in to manage staff attendance, fingerprint enrollments and shift reports.
          </p>

          <form onSubmit={handleSubmit} className="space-y-8">
            <div>
              <label className="overline block mb-2">Email</label>
              <input
                type="email"
                value={email}
                onChange={(e) => setEmail(e.target.value)}
                required
                data-testid="admin-login-email"
                className="w-full bg-transparent border-b-2 border-[var(--border)] focus:border-[var(--primary)] outline-none py-3 text-base"
                placeholder="admin@clinic.com"
              />
            </div>
            <div>
              <label className="overline block mb-2">Password</label>
              <input
                type="password"
                value={password}
                onChange={(e) => setPassword(e.target.value)}
                required
                data-testid="admin-login-password"
                className="w-full bg-transparent border-b-2 border-[var(--border)] focus:border-[var(--primary)] outline-none py-3 text-base"
                placeholder="••••••••"
              />
            </div>
            {error && (
              <div
                data-testid="login-error"
                className="text-sm text-[var(--error)] bg-[var(--error)]/10 px-4 py-3 rounded-2xl"
              >
                {error}
              </div>
            )}
            <button
              type="submit"
              disabled={submitting}
              data-testid="admin-login-submit"
              className="group inline-flex items-center gap-3 bg-[var(--primary)] hover:bg-[var(--primary-hover)] text-[var(--primary-fg)] rounded-full px-7 py-3.5 transition disabled:opacity-60"
            >
              {submitting ? "Signing in…" : "Sign in"}
              <ArrowRight size={16} strokeWidth={1.5} className="group-hover:translate-x-1 transition" />
            </button>
          </form>
        </div>

        <div className="flex items-center justify-between text-xs text-[var(--muted)]">
          <span>© {new Date().getFullYear()} Rosewood Clinic</span>
          <Link to="/kiosk" data-testid="link-to-kiosk" className="underline-offset-4 hover:underline">
            Go to staff kiosk →
          </Link>
        </div>
      </div>

      {/* Right image panel */}
      <div className="hidden md:block relative w-[45%]">
        <img
          src="https://images.unsplash.com/photo-1762625570087-6d98fca29531?crop=entropy&cs=srgb&fm=jpg&ixid=M3w4NTYxODF8MHwxfHNlYXJjaHwyfHxtb2Rlcm4lMjBicmlnaHQlMjBtZWRpY2FsJTIwY2xpbmljJTIwaW50ZXJpb3J8ZW58MHx8fHwxNzgwODk1MDkyfDA&ixlib=rb-4.1.0&q=85"
          alt="Clinic interior"
          className="absolute inset-0 w-full h-full object-cover"
        />
        <div className="absolute inset-0 bg-[var(--primary)]/10" />
        <div className="absolute bottom-12 left-12 right-12 text-white">
          <p className="overline text-white/80">A calmer way to clock in</p>
          <p className="font-display text-3xl tracking-tight mt-3 leading-snug">
            Soft-touch biometrics for a small, busy clinic.
          </p>
        </div>
      </div>
    </div>
  );
}
