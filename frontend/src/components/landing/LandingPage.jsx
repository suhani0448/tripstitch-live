import {
  AlertTriangle,
  ArrowRight,
  BedDouble,
  Bus,
  CheckCircle2,
  Clock,
  CloudRain,
  Compass,
  FileText,
  Lock,
  Mail,
  Plane,
  ShieldCheck,
  Sparkles,
  Sun,
  TrainFront,
  Upload,
  Wind,
  Zap,
} from "lucide-react";
import { TripStitchMark } from "../BrandMark";
import PublicNavbar, { PUBLIC_NAV_ITEMS } from "../PublicNavbar";
import LivePreviewSection from "./LivePreviewSection";

const HOW_IT_WORKS_STEPS = [
  {
    step: "01",
    title: "Add Your Tickets",
    description:
      "Upload a ticket PDF or paste your confirmation text. We read your travel times and erase your file right away—your name, phone number, and booking code stay private.",
    pill: "9 personal details hidden",
    icon: Upload,
  },
  {
    step: "02",
    title: "See Your Whole Trip in One Place",
    description:
      "Trains, flights, buses, and hotel check-ins are lined up in order, showing real station-to-airport transfer times and live city weather.",
    pill: "+85 mins safe cushion",
    icon: Compass,
  },
  {
    step: "03",
    title: "Spot Broken Connections Early",
    description:
      "If a train or flight gets delayed, you immediately see whether your next connection is still Safe, Tight, or Missed.",
    pill: "Safe • Tight • Missed",
    icon: AlertTriangle,
  },
  {
    step: "04",
    title: "Grab Your Backup Plan",
    description:
      "In one click, view later flights or trains you can actually catch and copy ready-made emails for your airline and hotel—just drop in your booking number and hit send.",
    pill: "Ready-to-send email drafts",
    icon: Mail,
  },
];

const WHY_BENEFITS = [
  {
    title: "Built for Real Multi-Leg Travel",
    description:
      "Most travel apps only track one airline at a time. TripStitch Live watches how a late train or bus ripples into your flight and hotel.",
    icon: Compass,
  },
  {
    title: "Honest Math, Never Guesswork",
    description:
      "Instead of vague warnings, you see exact minutes to spare—counting station-to-airport travel and baggage check-in cutoffs.",
    icon: Clock,
  },
  {
    title: "Your Privacy Comes First",
    description:
      "Other trip apps ask to scan your entire email inbox and store your personal booking codes. We never read your inbox and never store your name, phone number, or booking number.",
    icon: ShieldCheck,
  },
  {
    title: "Calm Help When Stress Is Highest",
    description:
      "When you are stuck on a delayed train, you do not have time to search schedules and write carrier emails from scratch. Everything is lined up for you in seconds.",
    icon: Sparkles,
  },
];

const PRIVACY_PROMISES = [
  {
    title: "No Inbox Access Needed",
    description:
      "You choose the exact ticket PDF or text to share—we never ask to read your Gmail or personal messages.",
    icon: Lock,
  },
  {
    title: "Ticket Files Deleted Immediately",
    description:
      "Your file is read in memory for a few seconds to pull departure times, then erased. It is never saved to disk.",
    icon: FileText,
  },
  {
    title: "You Add Your Booking Number Locally",
    description:
      "Email drafts use clean placeholders like [INSERT YOUR BOOKING NUMBER], so your private code never touches our servers.",
    icon: ShieldCheck,
  },
];

const GATED_PROMPT =
  "Create a free account to stitch your own tickets and unlock live backup plans.";

export default function LandingPage({ onOpenAuth }) {
  function scrollToPreview() {
    const target = document.getElementById("live-preview");
    if (target) {
      target.scrollIntoView({ behavior: "smooth", block: "start" });
    }
  }

  function scrollToSection(sectionId) {
    const target = document.getElementById(sectionId);
    if (target) {
      target.scrollIntoView({ behavior: "smooth", block: "start" });
    }
  }

  return (
    <div className="min-h-screen bg-canvas text-ink">
      <PublicNavbar onOpenAuth={(mode) => onOpenAuth(mode)} />

      <main>
        {/* 1. HERO SECTION */}
        <section
          id="home"
          className="bg-route-grid relative scroll-mt-16 overflow-hidden border-b border-line"
        >
          <div className="mx-auto grid max-w-7xl items-center gap-12 px-4 py-16 sm:px-6 sm:py-24 lg:grid-cols-12 lg:px-8">
            {/* Left Copy Column */}
            <div className="lg:col-span-6">
              <span className="inline-flex items-center gap-2 rounded-full border border-brand/25 bg-brand/10 px-3.5 py-1 text-xs font-semibold text-brand">
                <ShieldCheck className="h-3.5 w-3.5" />
                Private Multi-Leg Travel Companion
              </span>

              <h1 className="mt-5 text-4xl font-extrabold leading-[1.12] tracking-tight text-ink sm:text-5xl">
                Keep every train, flight, bus, and hotel connected—even when delays hit.
              </h1>

              <p className="mt-5 text-base leading-relaxed text-muted sm:text-lg">
                Drop in your tickets in seconds to see your whole journey on one simple timeline.
                If your first ride runs late, TripStitch Live warns you which connections are at
                risk and builds your backup plan right away—without ever saving your personal
                booking numbers.
              </p>

              {/* Hero CTAs */}
              <div className="mt-8 flex flex-wrap items-center gap-3.5">
                <button
                  type="button"
                  onClick={() => onOpenAuth("signup", GATED_PROMPT)}
                  className="inline-flex items-center gap-2 rounded-full bg-coral px-6 py-3.5 text-sm font-bold text-white shadow-md transition hover:bg-coral-hover"
                >
                  Start Your Trip
                  <ArrowRight className="h-4 w-4" />
                </button>

                <button
                  type="button"
                  onClick={scrollToPreview}
                  className="inline-flex items-center gap-2 rounded-full border border-line bg-surface px-6 py-3.5 text-sm font-semibold text-navy shadow-xs transition hover:border-brand/50 hover:bg-pill/60"
                >
                  Try the Live Preview
                </button>
              </div>

              {/* Trust Micro-Strip */}
              <div className="mt-6 flex flex-wrap items-center gap-x-4 gap-y-2 text-xs font-medium text-muted">
                <span className="inline-flex items-center gap-1.5">
                  <CheckCircle2 className="h-3.5 w-3.5 text-brand" />
                  Free to start
                </span>
                <span className="inline-flex items-center gap-1.5">
                  <CheckCircle2 className="h-3.5 w-3.5 text-brand" />
                  Works with trains, flights, buses & hotels
                </span>
                <span className="inline-flex items-center gap-1.5">
                  <CheckCircle2 className="h-3.5 w-3.5 text-brand" />
                  Never saves your name or booking number
                </span>
              </div>
            </div>

            {/* Right Visual Mockup: Dual-Card Stitched Journey & Instant Backup Plan */}
            <div className="lg:col-span-6">
              <div className="relative mx-auto max-w-lg">
                {/* Main Stitched Journey Card */}
                <div className="rounded-3xl border border-line bg-surface p-5 shadow-2xl">
                  <div className="flex items-center justify-between border-b border-line pb-3.5">
                    <div>
                      <p className="text-[11px] font-semibold uppercase tracking-wider text-muted">
                        Smart Connection Tracker
                      </p>
                      <p className="mt-0.5 text-sm font-bold text-ink">
                        Jaipur → Delhi → Kochi
                      </p>
                    </div>
                    <span className="rounded-full border border-missed/40 bg-missed-tint px-2.5 py-1 text-[11px] font-bold text-missed">
                      Connection at Risk
                    </span>
                  </div>

                  {/* Delayed Train */}
                  <div className="mt-4 rounded-2xl border border-missed/45 bg-missed-tint/45 p-3.5">
                    <div className="flex items-center justify-between gap-2">
                      <div className="flex items-center gap-2.5">
                        <div className="flex h-9 w-9 items-center justify-center rounded-xl bg-brand/15 text-brand">
                          <TrainFront className="h-4 w-4" />
                        </div>
                        <div>
                          <p className="font-mono text-xs font-bold text-ink">
                            JP → NDLS <span className="text-brand">• 12015</span>
                          </p>
                          <p className="text-[11px] text-muted">Ajmer Shatabdi • Fog delay</p>
                        </div>
                      </div>
                      <span className="rounded-lg bg-missed px-2 py-1 font-mono text-[11px] font-bold text-white">
                        +2h 15m late
                      </span>
                    </div>
                  </div>

                  {/* Broken Connector */}
                  <div className="my-2.5 flex items-center justify-between rounded-xl border border-dashed border-coral bg-coral/10 px-3.5 py-2 text-xs font-semibold text-coral">
                    <span className="inline-flex items-center gap-1.5">
                      <AlertTriangle className="h-3.5 w-3.5" />
                      50 mins short for your flight
                    </span>
                    <span className="font-mono text-[11px]">DEL-T1 cutoff</span>
                  </div>

                  {/* Downstream Flight */}
                  <div className="rounded-2xl border border-line bg-canvas p-3.5">
                    <div className="flex items-center justify-between gap-2">
                      <div className="flex items-center gap-2.5">
                        <div className="flex h-9 w-9 items-center justify-center rounded-xl bg-navy-tint text-navy">
                          <Plane className="h-4 w-4" />
                        </div>
                        <div>
                          <p className="font-mono text-xs font-bold text-ink">
                            DEL-T1 → COK <span className="text-brand">• 6E-204</span>
                          </p>
                          <p className="text-[11px] text-muted">IndiGo • Followed by Kochi Hotel</p>
                        </div>
                      </div>
                      <span className="rounded-full bg-missed-tint px-2.5 py-0.5 text-[11px] font-bold text-missed">
                        Missed
                      </span>
                    </div>
                  </div>
                </div>

                {/* Floating Instant Backup Plan Card */}
                <div className="mt-4 rounded-2xl border border-brand/35 bg-surface p-4 shadow-xl sm:-mt-6 sm:ml-10">
                  <div className="flex items-center justify-between gap-2">
                    <span className="inline-flex items-center gap-1.5 text-xs font-bold text-brand">
                      <Sparkles className="h-4 w-4 text-coral" />
                      Instant Backup Plan Ready
                    </span>
                    <span className="rounded-full bg-safe-tint px-2.5 py-0.5 text-[10px] font-bold text-safe">
                      Ready-to-send airline email
                    </span>
                  </div>
                  <p className="mt-1.5 text-xs text-muted">
                    <strong className="text-ink">3 flights you can still catch tonight</strong> —
                    starting with IndiGo{" "}
                    <span className="font-mono font-semibold text-brand">6E-512</span> (17:15,
                    +95 mins cushion) plus a hotel late check-in note.
                  </p>
                </div>
              </div>
            </div>
          </div>
        </section>

        {/* 2. HOW IT WORKS (4 SIMPLE STEPS) */}
        <section id="how-it-works" className="scroll-mt-16 py-20">
          <div className="mx-auto max-w-7xl px-4 sm:px-6 lg:px-8">
            <div className="mx-auto max-w-2xl text-center">
              <p className="text-xs font-bold uppercase tracking-widest text-navy">
                How It Works
              </p>
              <h2 className="mt-2 text-3xl font-extrabold tracking-tight text-ink sm:text-4xl">
                From scattered tickets to a calm backup plan in 4 steps
              </h2>
              <p className="mt-3 text-base text-muted">
                No complicated setup or inbox syncing—just drop in your travel details and stay
                ahead of delays.
              </p>
            </div>

            <div className="mt-12 grid gap-6 md:grid-cols-2 lg:grid-cols-4">
              {HOW_IT_WORKS_STEPS.map((item) => {
                const Icon = item.icon;
                return (
                  <div
                    key={item.step}
                    className="flex flex-col justify-between rounded-2xl border border-line bg-surface p-6 shadow-xs transition hover:border-brand/45"
                  >
                    <div>
                      <div className="flex items-center justify-between">
                        <div className="flex h-11 w-11 items-center justify-center rounded-2xl bg-brand/12 text-brand">
                          <Icon className="h-5 w-5" />
                        </div>
                        <span className="font-mono text-xs font-bold text-coral">
                          STEP {item.step}
                        </span>
                      </div>
                      <h3 className="mt-5 text-lg font-bold text-ink">{item.title}</h3>
                      <p className="mt-2 text-sm leading-relaxed text-muted">
                        {item.description}
                      </p>
                    </div>

                    <div className="mt-5 border-t border-line pt-3.5">
                      <span className="inline-flex items-center rounded-full bg-pill px-3 py-1 text-xs font-semibold text-navy">
                        {item.pill}
                      </span>
                    </div>
                  </div>
                );
              })}
            </div>
          </div>
        </section>

        {/* 3. FEATURES SECTION (2x2 GRID WITH THEME-MATCHED UI CROPS) */}
        <section
          id="features"
          className="scroll-mt-16 border-t border-line bg-surface/50 py-20"
        >
          <div className="mx-auto max-w-7xl px-4 sm:px-6 lg:px-8">
            <div className="mx-auto max-w-2xl text-center">
              <p className="text-xs font-bold uppercase tracking-widest text-navy">Features</p>
              <h2 className="mt-2 text-3xl font-extrabold tracking-tight text-ink sm:text-4xl">
                Everything you need when travel plans shift
              </h2>
              <p className="mt-3 text-base text-muted">
                Designed for everyday travelers who stitch trains, flights, buses, and hotels
                together in one trip.
              </p>
            </div>

            <div className="mt-12 grid gap-6 md:grid-cols-2">
              {/* Feature 1 */}
              <div className="flex flex-col justify-between rounded-3xl border border-line bg-surface p-6 shadow-xs">
                <div>
                  <h3 className="text-xl font-bold text-ink">
                    One Timeline for Every Ride & Stay
                  </h3>
                  <p className="mt-2 text-sm leading-relaxed text-muted">
                    Connect trains, flights, buses, and hotels in a single chronological view—no
                    more switching between four different apps.
                  </p>
                </div>
                <div className="mt-6 flex flex-wrap gap-2 rounded-2xl border border-line bg-canvas p-4">
                  <span className="inline-flex items-center gap-1.5 rounded-xl bg-brand/12 px-3 py-1.5 text-xs font-semibold text-brand">
                    <TrainFront className="h-3.5 w-3.5" /> Train
                  </span>
                  <span className="inline-flex items-center gap-1.5 rounded-xl bg-navy-tint px-3 py-1.5 text-xs font-semibold text-navy">
                    <Plane className="h-3.5 w-3.5" /> Flight
                  </span>
                  <span className="inline-flex items-center gap-1.5 rounded-xl bg-tight-tint px-3 py-1.5 text-xs font-semibold text-tight">
                    <Bus className="h-3.5 w-3.5" /> Bus
                  </span>
                  <span className="inline-flex items-center gap-1.5 rounded-xl bg-coral/12 px-3 py-1.5 text-xs font-semibold text-coral">
                    <BedDouble className="h-3.5 w-3.5" /> Hotel Stay
                  </span>
                </div>
              </div>

              {/* Feature 2 */}
              <div className="flex flex-col justify-between rounded-3xl border border-line bg-surface p-6 shadow-xs">
                <div>
                  <h3 className="text-xl font-bold text-ink">
                    Real Transfer Time & Weather Alerts
                  </h3>
                  <p className="mt-2 text-sm leading-relaxed text-muted">
                    Automatically factors in airport check-in cutoffs, across-town transfers, and
                    live city weather so you know your real cushion between stops.
                  </p>
                </div>
                <div className="mt-6 flex flex-wrap gap-2 rounded-2xl border border-line bg-canvas p-4 text-xs">
                  <span className="inline-flex items-center gap-1.5 rounded-xl border border-line bg-surface px-3 py-1.5 font-medium text-ink">
                    <Sun className="h-3.5 w-3.5 text-tight" />
                    <strong className="font-mono">JP</strong> Clear • 22°C
                  </span>
                  <span className="inline-flex items-center gap-1.5 rounded-xl border border-tight/40 bg-tight-tint px-3 py-1.5 font-medium text-tight">
                    <CloudRain className="h-3.5 w-3.5" />
                    <strong className="font-mono">DEL</strong> Dense Fog • Delay Risk
                  </span>
                  <span className="inline-flex items-center gap-1.5 rounded-xl border border-line bg-surface px-3 py-1.5 font-medium text-ink">
                    <Wind className="h-3.5 w-3.5 text-brand" />
                    <strong className="font-mono">COK</strong> Breezy • 29°C
                  </span>
                </div>
              </div>

              {/* Feature 3 */}
              <div className="flex flex-col justify-between rounded-3xl border border-line bg-surface p-6 shadow-xs">
                <div>
                  <h3 className="text-xl font-bold text-ink">
                    Instant Backup Options & Ready-to-Send Emails
                  </h3>
                  <p className="mt-2 text-sm leading-relaxed text-muted">
                    When a connection breaks, get realistic replacement options you have time to
                    reach, plus polite pre-written messages for airline rebooking and late hotel
                    check-in.
                  </p>
                </div>
                <div className="mt-6 space-y-2.5 rounded-2xl border border-line bg-canvas p-4 text-xs">
                  <div className="flex items-center justify-between">
                    <span className="font-bold text-ink">
                      IndiGo <span className="font-mono text-brand">6E-512</span> • 17:15
                    </span>
                    <span className="rounded-full bg-safe-tint px-2 py-0.5 font-mono text-[11px] font-bold text-safe">
                      +95 mins cushion
                    </span>
                  </div>
                  <p className="rounded-lg border border-line bg-surface px-3 py-2 text-[11px] text-muted">
                    “Could you move my booking{" "}
                    <span className="rounded bg-coral/15 px-1 font-mono font-semibold text-coral">
                      [INSERT YOUR BOOKING NUMBER]
                    </span>{" "}
                    to 6E-512?”
                  </p>
                </div>
              </div>

              {/* Feature 4 */}
              <div className="flex flex-col justify-between rounded-3xl border border-line bg-surface p-6 shadow-xs">
                <div>
                  <h3 className="text-xl font-bold text-ink">
                    Test a Delay Before You Travel
                  </h3>
                  <p className="mt-2 text-sm leading-relaxed text-muted">
                    Curious how a 1-hour fog delay would affect your trip? Try a “what-if”
                    delay ahead of time so you are never caught off guard.
                  </p>
                </div>
                <div className="mt-6 flex flex-wrap items-center gap-2 rounded-2xl border border-line bg-canvas p-4 text-xs font-semibold">
                  <span className="inline-flex items-center gap-1.5 rounded-xl border border-tight/40 bg-tight-tint px-3 py-1.5 text-tight">
                    <Zap className="h-3.5 w-3.5" />
                    Test +65m Delay
                  </span>
                  <span className="inline-flex items-center gap-1.5 rounded-xl border border-missed/40 bg-missed-tint px-3 py-1.5 text-missed">
                    <AlertTriangle className="h-3.5 w-3.5" />
                    Test +2h Fog Delay
                  </span>
                  <span className="text-[11px] font-medium text-muted">
                    Reset anytime in 1 click
                  </span>
                </div>
              </div>
            </div>
          </div>
        </section>

        {/* 4. INTERACTIVE LIVE PREVIEW */}
        <LivePreviewSection
          onStartTrip={() => onOpenAuth("signup", GATED_PROMPT)}
        />

        {/* 5. WHY TRIPSTITCH LIVE? */}
        <section id="why-tripstitch" className="scroll-mt-16 border-t border-line py-20">
          <div className="mx-auto max-w-7xl px-4 sm:px-6 lg:px-8">
            <div className="mx-auto max-w-2xl text-center">
              <p className="text-xs font-bold uppercase tracking-widest text-navy">
                Why TripStitch Live?
              </p>
              <h2 className="mt-2 text-3xl font-extrabold tracking-tight text-ink sm:text-4xl">
                Built for the messy moments calendars cannot handle
              </h2>
              <p className="mt-3 text-base text-muted">
                A calendar tells you when your flight was supposed to leave. TripStitch Live
                tells you whether you can still make it—and what to do next.
              </p>
            </div>

            <div className="mt-12 grid gap-6 sm:grid-cols-2">
              {WHY_BENEFITS.map((benefit) => {
                const Icon = benefit.icon;
                return (
                  <div
                    key={benefit.title}
                    className="flex items-start gap-4 rounded-2xl border border-line bg-surface p-6 shadow-xs"
                  >
                    <div className="flex h-11 w-11 shrink-0 items-center justify-center rounded-2xl bg-coral/12 text-coral">
                      <Icon className="h-5 w-5" />
                    </div>
                    <div>
                      <h3 className="text-lg font-bold text-ink">{benefit.title}</h3>
                      <p className="mt-1.5 text-sm leading-relaxed text-muted">
                        {benefit.description}
                      </p>
                    </div>
                  </div>
                );
              })}
            </div>
          </div>
        </section>

        {/* 6. YOUR PRIVACY */}
        <section
          id="your-privacy"
          className="scroll-mt-16 border-t border-line bg-brand/8 py-20"
        >
          <div className="mx-auto max-w-6xl px-4 sm:px-6 lg:px-8">
            <div className="mx-auto max-w-2xl text-center">
              <span className="inline-flex items-center gap-1.5 rounded-full border border-brand/30 bg-surface px-3.5 py-1 text-xs font-bold text-brand">
                <ShieldCheck className="h-3.5 w-3.5" />
                Your Privacy Promise
              </span>
              <h2 className="mt-4 text-3xl font-extrabold tracking-tight text-ink sm:text-4xl">
                Your trip stays connected. Your personal details stay yours.
              </h2>
              <p className="mt-3 text-base text-muted">
                TripStitch Live only keeps route times and carrier names—never your personal
                identity or booking codes.
              </p>
            </div>

            <div className="mt-10 grid gap-5 md:grid-cols-3">
              {PRIVACY_PROMISES.map((item) => {
                const Icon = item.icon;
                return (
                  <div
                    key={item.title}
                    className="rounded-2xl border border-brand/25 bg-surface p-6 shadow-xs"
                  >
                    <div className="flex h-10 w-10 items-center justify-center rounded-xl bg-brand/12 text-brand">
                      <Icon className="h-5 w-5" />
                    </div>
                    <h3 className="mt-4 text-base font-bold text-ink">{item.title}</h3>
                    <p className="mt-1.5 text-sm leading-relaxed text-muted">
                      {item.description}
                    </p>
                  </div>
                );
              })}
            </div>

            {/* Final Conversion Banner */}
            <div className="mt-14 flex flex-col items-center justify-between gap-6 rounded-3xl border border-line bg-surface p-8 text-center shadow-lg sm:flex-row sm:text-left">
              <div>
                <h3 className="text-2xl font-extrabold text-ink">
                  Ready for a calmer trip?
                </h3>
                <p className="mt-1.5 text-sm text-muted">
                  Create your free account in seconds and start stitching your next journey.
                </p>
              </div>
              <div className="flex flex-wrap items-center justify-center gap-3">
                <button
                  type="button"
                  onClick={() => onOpenAuth("signin")}
                  className="rounded-full border border-line bg-canvas px-5 py-3 text-sm font-semibold text-navy transition hover:border-brand/50"
                >
                  Sign In
                </button>
                <button
                  type="button"
                  onClick={() => onOpenAuth("signup", GATED_PROMPT)}
                  className="inline-flex items-center gap-2 rounded-full bg-coral px-6 py-3 text-sm font-bold text-white shadow-sm transition hover:bg-coral-hover"
                >
                  Create Your Free Account
                  <ArrowRight className="h-4 w-4" />
                </button>
              </div>
            </div>
          </div>
        </section>
      </main>

      {/* Clean Footer */}
      <footer className="border-t border-line bg-surface py-10">
        <div className="mx-auto flex max-w-7xl flex-col items-center justify-between gap-6 px-4 sm:flex-row sm:px-6 lg:px-8">
          <div className="flex items-center gap-2.5">
            <TripStitchMark size={30} />
            <span className="text-sm font-bold text-ink">
              TripStitch <span className="text-brand">Live</span>
            </span>
          </div>

          <div className="flex flex-wrap items-center justify-center gap-5 text-xs font-medium text-muted">
            {PUBLIC_NAV_ITEMS.map((item) => (
              <button
                key={item.id}
                type="button"
                onClick={() => scrollToSection(item.id)}
                className="transition hover:text-brand"
              >
                {item.label}
              </button>
            ))}
          </div>

          <p className="text-xs text-muted">Private multi-leg travel recovery.</p>
        </div>
      </footer>
    </div>
  );
}