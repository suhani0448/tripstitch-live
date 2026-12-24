import { useEffect, useState } from "react";
import { Menu, X } from "lucide-react";
import { ThemeToggle, TripStitchMark } from "./BrandMark";

export const PUBLIC_NAV_ITEMS = [
  { id: "home", label: "Home" },
  { id: "how-it-works", label: "How It Works" },
  { id: "features", label: "Features" },
  { id: "live-preview", label: "Live Preview" },
  { id: "why-tripstitch", label: "Why TripStitch Live?" },
  { id: "your-privacy", label: "Your Privacy" },
];

export default function PublicNavbar({ onOpenAuth }) {
  const [activeSection, setActiveSection] = useState("home");
  const [mobileMenuOpen, setMobileMenuOpen] = useState(false);

  // Track which landing section is in view without noisy scroll listeners
  useEffect(() => {
    const sections = PUBLIC_NAV_ITEMS.map((item) => document.getElementById(item.id)).filter(
      Boolean
    );
    if (sections.length === 0) return undefined;

    const observer = new IntersectionObserver(
      (entries) => {
        const visible = entries
          .filter((entry) => entry.isIntersecting)
          .sort((a, b) => b.intersectionRatio - a.intersectionRatio);
        if (visible[0]?.target?.id) {
          setActiveSection(visible[0].target.id);
        }
      },
      { rootMargin: "-25% 0px -55% 0px", threshold: [0.1, 0.35, 0.6] }
    );

    sections.forEach((section) => observer.observe(section));
    return () => observer.disconnect();
  }, []);

  // Close mobile drawer on Escape
  useEffect(() => {
    if (!mobileMenuOpen) return undefined;
    function handleKeyDown(event) {
      if (event.key === "Escape") setMobileMenuOpen(false);
    }
    window.addEventListener("keydown", handleKeyDown);
    return () => window.removeEventListener("keydown", handleKeyDown);
  }, [mobileMenuOpen]);

  function handleNavigateSection(sectionId) {
    setActiveSection(sectionId);
    setMobileMenuOpen(false);
    const target = document.getElementById(sectionId);
    if (target) {
      target.scrollIntoView({ behavior: "smooth", block: "start" });
    }
  }

  return (
    <header className="sticky top-0 z-40 border-b border-line bg-surface/90 backdrop-blur-md">
      <div className="mx-auto flex h-16 max-w-7xl items-center justify-between gap-4 px-4 sm:px-6 lg:px-8">
        {/* Brand Home Button */}
        <button
          type="button"
          onClick={() => handleNavigateSection("home")}
          className="flex items-center gap-2.5 text-left"
        >
          <TripStitchMark size={36} />
          <span className="text-base font-extrabold tracking-tight text-ink">
            TripStitch <span className="text-brand">Live</span>
          </span>
        </button>

        {/* Desktop Direct-Navigation Tabs */}
        <nav className="hidden items-center gap-1 lg:flex" aria-label="Main navigation">
          {PUBLIC_NAV_ITEMS.map((item) => {
            const isActive = activeSection === item.id;
            return (
              <button
                key={item.id}
                type="button"
                onClick={() => handleNavigateSection(item.id)}
                className={`relative rounded-lg px-3 py-2 text-sm font-medium transition ${
                  isActive
                    ? "text-brand"
                    : "text-muted hover:bg-pill/60 hover:text-ink"
                }`}
              >
                {item.label}
                {isActive && (
                  <span className="absolute inset-x-3 -bottom-[13px] h-0.5 rounded-full bg-brand" />
                )}
              </button>
            );
          })}
        </nav>

        {/* Right Controls: Theme Toggle + Sign In + Create Account */}
        <div className="flex items-center gap-2 sm:gap-2.5">
          <ThemeToggle />

          <button
            type="button"
            onClick={() => onOpenAuth("signin")}
            className="hidden rounded-full border border-line bg-surface px-4 py-1.5 text-sm font-semibold text-navy transition hover:border-brand/50 hover:bg-pill/60 sm:inline-flex"
          >
            Sign In
          </button>

          <button
            type="button"
            onClick={() => onOpenAuth("signup")}
            className="hidden rounded-full bg-coral px-4 py-1.5 text-sm font-semibold text-white shadow-xs transition hover:bg-coral-hover sm:inline-flex"
          >
            Create Account
          </button>

          {/* Mobile Hamburger Trigger */}
          <button
            type="button"
            onClick={() => setMobileMenuOpen((prev) => !prev)}
            aria-label={mobileMenuOpen ? "Close navigation menu" : "Open navigation menu"}
            aria-expanded={mobileMenuOpen}
            className="inline-flex rounded-xl border border-line bg-surface p-2 text-ink transition hover:bg-pill lg:hidden"
          >
            {mobileMenuOpen ? <X className="h-5 w-5" /> : <Menu className="h-5 w-5" />}
          </button>
        </div>
      </div>

      {/* Responsive Mobile Slide-Over Drawer */}
      {mobileMenuOpen && (
        <div className="fixed inset-0 top-16 z-50 lg:hidden">
          <div
            className="absolute inset-0 bg-ink/40 backdrop-blur-xs"
            onClick={() => setMobileMenuOpen(false)}
          />
          <div className="relative ml-auto flex h-full w-72 max-w-[85vw] flex-col justify-between border-l border-line bg-surface p-5 shadow-2xl">
            <nav className="space-y-1.5" aria-label="Mobile navigation">
              {PUBLIC_NAV_ITEMS.map((item) => {
                const isActive = activeSection === item.id;
                return (
                  <button
                    key={item.id}
                    type="button"
                    onClick={() => handleNavigateSection(item.id)}
                    className={`flex w-full items-center justify-between rounded-xl px-3.5 py-2.5 text-left text-sm font-semibold transition ${
                      isActive
                        ? "bg-brand/10 text-brand"
                        : "text-ink hover:bg-pill/70"
                    }`}
                  >
                    <span>{item.label}</span>
                    {isActive && <span className="h-2 w-2 rounded-full bg-brand" />}
                  </button>
                );
              })}
            </nav>

            <div className="space-y-2.5 border-t border-line pt-4">
              <button
                type="button"
                onClick={() => {
                  setMobileMenuOpen(false);
                  onOpenAuth("signin");
                }}
                className="w-full rounded-xl border border-line bg-surface px-4 py-2.5 text-sm font-semibold text-navy transition hover:bg-pill/70"
              >
                Sign In
              </button>
              <button
                type="button"
                onClick={() => {
                  setMobileMenuOpen(false);
                  onOpenAuth("signup");
                }}
                className="w-full rounded-xl bg-coral px-4 py-2.5 text-sm font-semibold text-white shadow-xs transition hover:bg-coral-hover"
              >
                Create Account
              </button>
            </div>
          </div>
        </div>
      )}
    </header>
  );
}