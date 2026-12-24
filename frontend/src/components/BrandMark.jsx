import { Moon, Sun } from "lucide-react";
import { useTheme } from "../lib/ThemeContext";

export function TripStitchMark({ size = 36 }) {
  return (
    <svg
      width={size}
      height={size}
      viewBox="0 0 36 36"
      fill="none"
      xmlns="http://www.w3.org/2000/svg"
      className="shrink-0"
      aria-hidden="true"
    >
      <rect width="36" height="36" rx="10" className="fill-brand" />
      <path
        d="M9 23.5C13 23.5 14 12.5 18 12.5C22 12.5 23 23.5 27 23.5"
        stroke="white"
        strokeWidth="2.4"
        strokeLinecap="round"
        strokeDasharray="3 3"
      />
      <circle cx="9" cy="23.5" r="3" className="fill-coral" stroke="white" strokeWidth="1.5" />
      <circle cx="18" cy="12.5" r="2.2" fill="white" />
      <circle cx="27" cy="23.5" r="3" fill="white" />
    </svg>
  );
}

export function ThemeToggle({ className = "" }) {
  const { theme, toggleTheme } = useTheme();
  const isDark = theme === "dark";

  return (
    <button
      type="button"
      onClick={toggleTheme}
      title={isDark ? "Switch to Light Mode" : "Switch to Dark Mode"}
      aria-label={isDark ? "Switch to Light Mode" : "Switch to Dark Mode"}
      aria-pressed={isDark}
      className={`inline-flex items-center gap-1.5 rounded-full border border-line bg-pill px-3 py-1.5 text-xs font-semibold text-ink transition hover:border-brand/50 ${className}`}
    >
      {isDark ? (
        <>
          <Sun className="h-3.5 w-3.5 text-tight" />
          <span>Light</span>
        </>
      ) : (
        <>
          <Moon className="h-3.5 w-3.5 text-navy" />
          <span>Dark</span>
        </>
      )}
    </button>
  );
}