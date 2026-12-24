import { useState } from "react";
import {
  AlertTriangle,
  ArrowDown,
  ArrowRight,
  BedDouble,
  CheckCircle2,
  Clock,
  Mail,
  Plane,
  ShieldCheck,
  Sparkles,
  TrainFront,
} from "lucide-react";

const SAMPLE_BACKUPS = [
  {
    carrier: "IndiGo",
    number: "6E-512",
    time: "17:15 → 20:25",
    cushion: "+95 mins cushion",
    fare: "Est. ₹6,800",
    note: "Arrives in Kochi before your hotel's late check-in cutoff.",
  },
  {
    carrier: "Air India",
    number: "AI-467",
    time: "18:30 → 21:40",
    cushion: "+170 mins cushion",
    fare: "Est. ₹7,450",
    note: "Extra breathing room in Delhi; notify your hotel of evening arrival.",
  },
  {
    carrier: "Akasa Air",
    number: "QP-1519",
    time: "19:45 → 22:55",
    cushion: "+245 mins cushion",
    fare: "Est. ₹6,200",
    note: "Budget-friendly option; send the late check-in note to hold your room.",
  },
];

const SAMPLE_EMAILS = [
  {
    tabLabel: "IndiGo Rebooking Email",
    to: "customer.relations@goindigo.in",
    badge: "Matches IndiGo Policy",
    subject: "Missed Connection Help — Flight 6E-204 (DEL to COK)",
    body: `Hello IndiGo Support Team,\n\nMy connecting train into New Delhi (12015) is running 2 hours 15 minutes late due to winter fog, so I will miss the check-in cutoff for Flight 6E-204.\n\nCould you please help move my booking to Flight 6E-512 departing at 17:15 today?\n\nBooking Number: [INSERT YOUR BOOKING NUMBER]\nPassenger Name: [INSERT YOUR NAME]\n\nThank you for your help.`,
  },
  {
    tabLabel: "Hotel Late Check-In Note",
    to: "frontdesk@kochitransithotel.example",
    badge: "Room Hold Request",
    subject: "Late Arrival Notice — Please Hold My Room Tonight",
    body: `Hello Front Desk Team,\n\nDue to a train delay in Delhi, I am moving to an evening flight into Kochi and expect to arrive around 21:15.\n\nPlease hold my reservation and confirm late check-in is noted on my stay.\n\nBooking Number: [INSERT YOUR BOOKING NUMBER]\nGuest Name: [INSERT YOUR NAME]\n\nThank you!`,
  },
];

export default function LivePreviewSection({ onStartTrip }) {
  const [isDelayed, setIsDelayed] = useState(false);
  const [activeEmailIdx, setActiveEmailIdx] = useState(0);

  const activeEmail = SAMPLE_EMAILS[activeEmailIdx];

  return (
    <section
      id="live-preview"
      className="scroll-mt-16 border-t border-line bg-surface/60 py-20"
    >
      <div className="mx-auto max-w-6xl px-4 sm:px-6 lg:px-8">
        {/* Section Heading */}
        <div className="mx-auto max-w-2xl text-center">
          <span className="inline-flex items-center gap-1.5 rounded-full bg-navy-tint px-3 py-1 text-xs font-semibold text-navy">
            <Sparkles className="h-3.5 w-3.5 text-coral" />
            Interactive Sample Trip — No Sign-Up Required
          </span>
          <h2 className="mt-4 text-3xl font-extrabold tracking-tight text-ink sm:text-4xl">
            See TripStitch Live in Action
          </h2>
          <p className="mt-3 text-base text-muted">
            Switch between an on-time journey and a 2-hour winter fog delay to see how one late
            train ripples across a flight and hotel stay.
          </p>
        </div>

        {/* Interactive Mode Switcher */}
        <div className="mt-8 flex justify-center">
          <div
            role="group"
            aria-label="Preview travel scenario"
            className="inline-flex flex-wrap justify-center gap-1.5 rounded-2xl border border-line bg-canvas p-1.5 shadow-xs"
          >
            <button
              type="button"
              onClick={() => setIsDelayed(false)}
              className={`inline-flex items-center gap-2 rounded-xl px-4 py-2 text-sm font-semibold transition ${
                !isDelayed
                  ? "bg-brand text-white shadow-xs"
                  : "text-muted hover:text-ink"
              }`}
            >
              <CheckCircle2 className="h-4 w-4" />
              Everything On Time
            </button>
            <button
              type="button"
              onClick={() => setIsDelayed(true)}
              className={`inline-flex items-center gap-2 rounded-xl px-4 py-2 text-sm font-semibold transition ${
                isDelayed
                  ? "bg-coral text-white shadow-xs"
                  : "text-muted hover:text-ink"
              }`}
            >
              <AlertTriangle className="h-4 w-4" />
              Simulate 2-Hour Fog Delay
            </button>
          </div>
        </div>

        {/* Live Preview Frame */}
        <div className="mt-8 overflow-hidden rounded-3xl border border-line bg-canvas shadow-xl">
          {/* Preview Frame Header */}
          <div className="flex flex-wrap items-center justify-between gap-3 border-b border-line bg-surface px-5 py-4 sm:px-6">
            <div>
              <p className="text-xs font-semibold uppercase tracking-wider text-muted">
                Sample Journey
              </p>
              <h3 className="mt-0.5 text-lg font-bold text-ink">
                Jaipur → Delhi → Kochi
              </h3>
            </div>
            <span
              className={`inline-flex items-center gap-1.5 rounded-full border px-3 py-1 text-xs font-bold ${
                isDelayed
                  ? "border-missed/40 bg-missed-tint text-missed"
                  : "border-safe/30 bg-safe-tint text-safe"
              }`}
            >
              <span
                className={`h-2 w-2 rounded-full ${isDelayed ? "bg-missed" : "bg-safe"}`}
              />
              {isDelayed ? "Connection at Risk — Backup Ready" : "All Connections On Time"}
            </span>
          </div>

          {/* Adaptive 1-Col (On Time) / 2-Col (Delayed) Preview Body */}
          <div
            className={`grid gap-6 p-5 sm:p-6 ${
              isDelayed ? "lg:grid-cols-12" : "mx-auto max-w-3xl"
            }`}
          >
            {/* Left / Center: Stitched Boarding-Pass Timeline */}
            <div className={isDelayed ? "space-y-2.5 lg:col-span-7" : "space-y-2.5"}>
              {/* Stop 1: Train */}
              <div
                className={`relative overflow-hidden rounded-2xl border bg-surface p-4 pl-5 transition ${
                  isDelayed ? "border-missed/55" : "border-line"
                }`}
              >
                <span
                  className={`absolute inset-y-0 left-0 w-1.5 ${
                    isDelayed ? "bg-missed" : "bg-safe"
                  }`}
                />
                <div className="flex flex-wrap items-start justify-between gap-3">
                  <div className="flex items-start gap-3">
                    <div className="flex h-10 w-10 shrink-0 items-center justify-center rounded-xl bg-brand/12 text-brand">
                      <TrainFront className="h-5 w-5" />
                    </div>
                    <div>
                      <div className="flex flex-wrap items-center gap-2">
                        <span className="text-xs font-semibold text-muted">Stop 1 • Train</span>
                        {isDelayed && (
                          <span className="inline-flex items-center gap-1 rounded-full bg-missed-tint px-2 py-0.5 font-mono text-[11px] font-bold text-missed">
                            <Clock className="h-3 w-3" />
                            +2h 15m late
                          </span>
                        )}
                      </div>
                      <p className="mt-1 font-mono text-sm font-bold text-ink">
                        JP <ArrowRight className="mx-1 inline h-3.5 w-3.5 text-muted" /> NDLS
                        <span className="ml-2 text-brand">12015</span>
                      </p>
                      <p className="text-xs text-muted">
                        Ajmer Shatabdi • Departs 06:00 •{" "}
                        {isDelayed ? (
                          <>
                            <span className="line-through opacity-70">Arrives 10:30</span>{" "}
                            <span className="font-semibold text-missed">Now 12:45</span>
                          </>
                        ) : (
                          <span>Arrives 10:30</span>
                        )}
                      </p>
                    </div>
                  </div>
                  <span
                    className={`rounded-full border px-2.5 py-0.5 text-xs font-bold ${
                      isDelayed
                        ? "border-missed/40 bg-missed-tint text-missed"
                        : "border-safe/30 bg-safe-tint text-safe"
                    }`}
                  >
                    {isDelayed ? "Delayed" : "On Time"}
                  </span>
                </div>
              </div>

              {/* Transfer Connector 1 -> 2 */}
              <div className="flex justify-center">
                <div
                  className={`flex w-full flex-wrap items-center justify-between gap-2 rounded-xl border border-dashed px-4 py-2 text-xs font-medium ${
                    isDelayed
                      ? "border-missed/55 bg-missed-tint/85 text-missed"
                      : "border-safe/35 bg-safe-tint/70 text-safe"
                  }`}
                >
                  <span className="inline-flex items-center gap-1.5">
                    <ArrowDown className="h-3.5 w-3.5" />
                    Station to Airport transfer (45m) + check-in cutoff (45m)
                  </span>
                  <span className="font-mono font-bold">
                    {isDelayed ? "50 mins short — Missed Flight" : "+85 mins cushion"}
                  </span>
                </div>
              </div>

              {/* Stop 2: Flight */}
              <div
                className={`relative overflow-hidden rounded-2xl border bg-surface p-4 pl-5 transition ${
                  isDelayed ? "border-missed/55" : "border-line"
                }`}
              >
                <span
                  className={`absolute inset-y-0 left-0 w-1.5 ${
                    isDelayed ? "bg-missed" : "bg-safe"
                  }`}
                />
                <div className="flex flex-wrap items-start justify-between gap-3">
                  <div className="flex items-start gap-3">
                    <div className="flex h-10 w-10 shrink-0 items-center justify-center rounded-xl bg-navy-tint text-navy">
                      <Plane className="h-5 w-5" />
                    </div>
                    <div>
                      <span className="text-xs font-semibold text-muted">Stop 2 • Flight</span>
                      <p className="mt-1 font-mono text-sm font-bold text-ink">
                        DEL-T1 <ArrowRight className="mx-1 inline h-3.5 w-3.5 text-muted" /> COK
                        <span className="ml-2 text-brand">6E-204</span>
                      </p>
                      <p className="text-xs text-muted">
                        IndiGo • Departs 13:25 • Arrives 16:35
                      </p>
                      {isDelayed && (
                        <p className="mt-1 text-xs font-semibold text-missed">
                          You will reach Delhi Terminal 1 after bag drop closes at 12:40.
                        </p>
                      )}
                    </div>
                  </div>
                  <span
                    className={`rounded-full border px-2.5 py-0.5 text-xs font-bold ${
                      isDelayed
                        ? "border-missed/40 bg-missed-tint text-missed"
                        : "border-safe/30 bg-safe-tint text-safe"
                    }`}
                  >
                    {isDelayed ? "Missed" : "Safe"}
                  </span>
                </div>
              </div>

              {/* Transfer Connector 2 -> 3 */}
              <div className="flex justify-center">
                <div
                  className={`flex w-full flex-wrap items-center justify-between gap-2 rounded-xl border border-dashed px-4 py-2 text-xs font-medium ${
                    isDelayed
                      ? "border-tight/45 bg-tight-tint/85 text-tight"
                      : "border-safe/35 bg-safe-tint/70 text-safe"
                  }`}
                >
                  <span className="inline-flex items-center gap-1.5">
                    <ArrowDown className="h-3.5 w-3.5" />
                    Airport to Kochi Hotel check-in window
                  </span>
                  <span className="font-mono font-bold">
                    {isDelayed ? "Late check-in notice advised" : "+120 mins cushion"}
                  </span>
                </div>
              </div>

              {/* Stop 3: Hotel */}
              <div
                className={`relative overflow-hidden rounded-2xl border bg-surface p-4 pl-5 transition ${
                  isDelayed ? "border-tight/50" : "border-line"
                }`}
              >
                <span
                  className={`absolute inset-y-0 left-0 w-1.5 ${
                    isDelayed ? "bg-tight" : "bg-safe"
                  }`}
                />
                <div className="flex flex-wrap items-start justify-between gap-3">
                  <div className="flex items-start gap-3">
                    <div className="flex h-10 w-10 shrink-0 items-center justify-center rounded-xl bg-coral/12 text-coral">
                      <BedDouble className="h-5 w-5" />
                    </div>
                    <div>
                      <span className="text-xs font-semibold text-muted">
                        Stop 3 • Hotel Stay
                      </span>
                      <p className="mt-1 text-sm font-bold text-ink">Kochi Transit Hotel</p>
                      <p className="text-xs text-muted">
                        Standard check-in until 19:00 • Late arrival hold available
                      </p>
                    </div>
                  </div>
                  <span
                    className={`rounded-full border px-2.5 py-0.5 text-xs font-bold ${
                      isDelayed
                        ? "border-tight/40 bg-tight-tint text-tight"
                        : "border-safe/30 bg-safe-tint text-safe"
                    }`}
                  >
                    {isDelayed ? "Late Check-In" : "Safe"}
                  </span>
                </div>
              </div>
            </div>

            {/* Right Column (Appears when Delay is Simulated): Instant Backup Plan Preview */}
            {isDelayed && (
              <div className="space-y-4 lg:col-span-5">
                <div className="rounded-2xl border border-brand/30 bg-surface p-4 shadow-sm">
                  <div className="flex items-center justify-between gap-2">
                    <h4 className="text-sm font-bold text-ink">
                      Instant Backup Plan — 3 Flights You Can Catch
                    </h4>
                    <span className="rounded-full bg-brand/12 px-2 py-0.5 text-[11px] font-bold text-brand">
                      Verified Times
                    </span>
                  </div>

                  <div className="mt-3 space-y-2.5">
                    {SAMPLE_BACKUPS.map((option) => (
                      <div
                        key={option.number}
                        className="rounded-xl border border-line bg-canvas p-3"
                      >
                        <div className="flex items-center justify-between gap-2">
                          <span className="text-xs font-bold text-ink">
                            {option.carrier}{" "}
                            <span className="font-mono text-brand">{option.number}</span>
                          </span>
                          <span className="rounded-full bg-safe-tint px-2 py-0.5 font-mono text-[10px] font-bold text-safe">
                            {option.cushion}
                          </span>
                        </div>
                        <div className="mt-1 flex items-center justify-between text-xs text-muted">
                          <span className="font-mono">{option.time}</span>
                          <span className="font-semibold text-ink">{option.fare}</span>
                        </div>
                        <p className="mt-1 text-[11px] text-muted">{option.note}</p>
                      </div>
                    ))}
                  </div>
                </div>

                {/* Ready-to-Send Email Preview */}
                <div className="rounded-2xl border border-line bg-surface p-4 shadow-sm">
                  <div className="flex flex-wrap items-center justify-between gap-2">
                    <span className="inline-flex items-center gap-1.5 text-sm font-bold text-ink">
                      <Mail className="h-4 w-4 text-brand" />
                      Ready-to-Send Emails
                    </span>
                    <span className="rounded-full bg-brand/12 px-2 py-0.5 text-[10px] font-semibold text-brand">
                      {activeEmail.badge}
                    </span>
                  </div>

                  <div className="mt-3 flex gap-1.5">
                    {SAMPLE_EMAILS.map((draft, idx) => (
                      <button
                        key={draft.tabLabel}
                        type="button"
                        onClick={() => setActiveEmailIdx(idx)}
                        className={`flex-1 rounded-lg px-2.5 py-1.5 text-[11px] font-semibold transition ${
                          idx === activeEmailIdx
                            ? "bg-navy-tint text-navy"
                            : "bg-canvas text-muted hover:text-ink"
                        }`}
                      >
                        {draft.tabLabel}
                      </button>
                    ))}
                  </div>

                  <div className="mt-3 rounded-xl border border-line bg-canvas p-3 text-xs">
                    <p className="text-[11px] text-muted">
                      To: <span className="font-medium text-ink">{activeEmail.to}</span>
                    </p>
                    <p className="mt-1 border-b border-line pb-2 font-semibold text-ink">
                      {activeEmail.subject}
                    </p>
                    <pre className="mt-2 whitespace-pre-wrap font-sans text-[11px] leading-relaxed text-muted">
                      {activeEmail.body}
                    </pre>
                  </div>
                </div>
              </div>
            )}
          </div>

          {/* Bottom Gated Conversion Bar */}
          <div className="flex flex-wrap items-center justify-between gap-4 border-t border-line bg-surface px-5 py-4 sm:px-6">
            <div className="flex items-center gap-2 text-sm text-muted">
              <ShieldCheck className="h-4 w-4 shrink-0 text-brand" />
              <span>Want to track your own upcoming journey and unlock real backup plans?</span>
            </div>
            <button
              type="button"
              onClick={onStartTrip}
              className="inline-flex items-center gap-2 rounded-full bg-coral px-5 py-2.5 text-sm font-semibold text-white shadow-xs transition hover:bg-coral-hover"
            >
              Start Your Trip
              <ArrowRight className="h-4 w-4" />
            </button>
          </div>
        </div>
      </div>
    </section>
  );
}