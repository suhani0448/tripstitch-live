import { useEffect, useState } from "react";
import {
  AlertTriangle,
  ArrowLeft,
  Building2,
  Check,
  CheckCircle2,
  Copy,
  ExternalLink,
  Loader2,
  RotateCcw,
  ShieldAlert,
  ShieldCheck,
  Sparkles,
} from "lucide-react";
import { formatBufferLabel, getStatusMeta } from "../lib/travelDisplay";
import ActionChecklistAndRights from "./ActionChecklistAndRights";
import FastHelpKit from "./FastHelpKit";

export default function BackupPlanPage({
  trip,
  generating,
  resolving,
  resetting,
  applyingOptionId,
  error,
  onBackToTimeline,
  onRefreshPlan,
  onApplyBackupOption,
  onResolvePlan,
  onResetDelays,
}) {
  const [copiedKey, setCopiedKey] = useState("");
  const [copyError, setCopyError] = useState("");

  const plan = trip?.active_recovery_plan || null;
  const isRed = trip?.overall_status === "RED";
  const statusMeta = getStatusMeta(trip?.overall_status);
  const backups = plan?.backup_options || [];
  const isHotelHoldPlan =
    backups.length > 0 &&
    backups.every((opt) => String(opt.mode || "").toLowerCase() === "hotel");
  const busy = generating || resolving || resetting || Boolean(applyingOptionId);

  useEffect(() => {
    setCopiedKey("");
    setCopyError("");
  }, [trip?.id, plan?.id]);

  async function copyToClipboard(text, key) {
    setCopyError("");
    try {
      await navigator.clipboard.writeText(text);
      setCopiedKey(key);
      setTimeout(() => setCopiedKey(""), 2000);
    } catch {
      setCopyError("Could not copy automatically. Please select and copy the text.");
    }
  }

  return (
    <div className="mx-auto max-w-5xl space-y-6">
      {/* Top Return Bar */}
      <div className="flex flex-wrap items-center justify-between gap-3">
        <button
          type="button"
          onClick={onBackToTimeline}
          className="inline-flex items-center gap-2 rounded-full border border-line bg-surface px-4 py-2 text-xs font-semibold text-navy shadow-xs transition hover:border-brand/50 hover:bg-pill"
        >
          <ArrowLeft className="h-4 w-4" />
          Back to Trip Timeline
        </button>

        <span
          className={`inline-flex items-center gap-1.5 rounded-full border px-3 py-1 text-xs font-bold ${statusMeta.badgeClass}`}
        >
          <span className={`h-2 w-2 rounded-full ${statusMeta.dotClass}`} />
          {trip.title} • {statusMeta.label}
        </span>
      </div>

      {/* Dedicated Instant Backup Plan Header Card */}
      <section className="rounded-3xl border border-line bg-surface p-6 shadow-sm">
        <div className="flex flex-wrap items-start justify-between gap-4">
          <div className="flex items-start gap-3.5">
            <div className="mt-0.5 flex h-11 w-11 shrink-0 items-center justify-center rounded-2xl bg-missed-tint text-missed">
              <ShieldAlert className="h-5 w-5" />
            </div>
            <div>
              <h1 className="text-xl font-extrabold tracking-tight text-ink sm:text-2xl">
                Instant Backup Plan
              </h1>
              <p className="mt-1 text-sm text-muted">
                {isHotelHoldPlan ? (
                  <>
                    Notify the hotel front desk using the Fast Help Kit below, then click{" "}
                    <strong className="text-ink">
                      Hotel Confirmed Late Check-In — Update My Trip
                    </strong>{" "}
                    to refresh your check-in window.
                  </>
                ) : (
                  <>
                    Check live seats on official sites or reach carrier support via the Fast Help
                    Kit, then click{" "}
                    <strong className="text-ink">I Booked This — Update My Trip</strong> to refresh
                    your timeline automatically.
                  </>
                )}
              </p>
            </div>
          </div>

          <div className="flex flex-wrap items-center gap-2">
            {isRed && (
              <button
                type="button"
                disabled={busy}
                onClick={onRefreshPlan}
                className="inline-flex items-center gap-1.5 rounded-full bg-brand px-4 py-2 text-xs font-bold text-white shadow-xs transition hover:bg-brand-hover disabled:opacity-60"
              >
                {generating ? (
                  <Loader2 className="h-3.5 w-3.5 animate-spin" />
                ) : (
                  <Sparkles className="h-3.5 w-3.5" />
                )}
                {generating
                  ? "Building Plan..."
                  : plan
                  ? "Refresh Backup Plan"
                  : "Generate Backup Plan"}
              </button>
            )}

            {plan && !isHotelHoldPlan && (
              <button
                type="button"
                disabled={busy}
                onClick={onResolvePlan}
                title="Hides this backup plan without changing your trip times"
                className="inline-flex items-center gap-1.5 rounded-full border border-line bg-canvas px-4 py-2 text-xs font-semibold text-muted transition hover:bg-pill hover:text-ink disabled:opacity-60"
              >
                {resolving ? (
                  <Loader2 className="h-3.5 w-3.5 animate-spin" />
                ) : (
                  <CheckCircle2 className="h-3.5 w-3.5" />
                )}
                Dismiss Without Updating
              </button>
            )}

            <button
              type="button"
              disabled={busy}
              onClick={onResetDelays}
              className="inline-flex items-center gap-1.5 rounded-full border border-line bg-canvas px-4 py-2 text-xs font-semibold text-ink transition hover:bg-pill disabled:opacity-60"
            >
              {resetting ? (
                <Loader2 className="h-3.5 w-3.5 animate-spin" />
              ) : (
                <RotateCcw className="h-3.5 w-3.5" />
              )}
              Reset Delays
            </button>
          </div>
        </div>

        {(error || copyError) && (
          <div className="mt-4 rounded-xl border border-missed/40 bg-missed-tint px-4 py-3 text-xs font-medium text-missed">
            {error || copyError}
          </div>
        )}
      </section>

      {/* Loading State */}
      {generating && !plan && (
        <section className="rounded-3xl border border-line bg-surface p-8 text-center shadow-xs">
          <div className="mx-auto flex h-12 w-12 items-center justify-center rounded-2xl bg-brand/12 text-brand">
            <Loader2 className="h-6 w-6 animate-spin" />
          </div>
          <h2 className="mt-4 text-base font-bold text-ink">
            Building your Instant Backup Plan...
          </h2>
          <p className="mx-auto mt-1.5 max-w-lg text-sm text-muted">
            Checking your affected stop, matching carrier or hotel policies, and preparing your
            Fast Help Kit channels.
          </p>
        </section>
      )}

      {/* Empty Fallback */}
      {!generating && !plan && (
        <section className="rounded-3xl border border-dashed border-line bg-surface p-8 text-center shadow-xs">
          <h2 className="text-base font-bold text-ink">No active backup plan loaded yet</h2>
          <p className="mx-auto mt-1.5 max-w-md text-sm text-muted">
            {isRed
              ? "Click Generate Backup Plan above to get actionable recovery options and your Fast Help Kit."
              : "Your trip is currently not showing a broken connection. Return to your timeline to view your stops."}
          </p>
        </section>
      )}

      {/* Loaded Plan Content */}
      {plan && (
        <div className="space-y-6">
          {/* Disruption Summary */}
          <section className="rounded-3xl border border-line bg-surface p-6 shadow-xs">
            <span className="text-[11px] font-bold uppercase tracking-wider text-missed">
              What Happened &amp; Recommended Next Step
            </span>
            <p className="mt-2 text-sm leading-relaxed text-ink">{plan.impact_summary}</p>

            {plan.fallback_warnings?.length > 0 && (
              <div className="mt-4 rounded-2xl border border-tight/40 bg-tight-tint px-4 py-3 text-xs text-tight">
                <strong className="inline-flex items-center gap-1.5">
                  <AlertTriangle className="h-3.5 w-3.5" /> Helpful Note:
                </strong>{" "}
                {plan.fallback_warnings.join(" • ")}
              </div>
            )}
          </section>

          {/* Guided Action Checklist + Deterministic Know Your Rights Card */}
          <ActionChecklistAndRights tripId={trip.id} plan={plan} />

          {/* Recovery Options (Transit Backups OR Hotel Late Check-In Hold) */}
          <section className="rounded-3xl border border-line bg-surface p-6 shadow-xs">
            <div className="mb-4 flex flex-wrap items-center justify-between gap-2">
              <div>
                <h2 className="text-sm font-extrabold uppercase tracking-wider text-muted">
                  {isHotelHoldPlan
                    ? "Hotel Late Check-In Solution"
                    : `Options You Can Still Catch (${backups.length})`}
                </h2>
                <p className="mt-0.5 text-xs text-muted">
                  {isHotelHoldPlan
                    ? "Your flight is confirmed, so you don't need a new ticket—just ask the hotel front desk to hold your room and update your check-in window."
                    : "No personal details are ever put in booking links. Book on the official site, then update your trip in one click."}
                </p>
              </div>
              <span className="inline-flex items-center gap-1 rounded-full bg-safe-tint px-3 py-1 text-[11px] font-bold text-safe">
                <ShieldCheck className="h-3.5 w-3.5" />
                {isHotelHoldPlan ? "Room-Hold Action" : "Safe Official Links"}
              </span>
            </div>

            {backups.length === 0 ? (
              <p className="text-sm text-muted">
                No direct replacement rides were matched for this route. Use the Fast Help Kit
                below to reach carrier support.
              </p>
            ) : (
              <div className={`grid gap-4 ${isHotelHoldPlan ? "md:grid-cols-1" : "md:grid-cols-3"}`}>
                {backups.map((option) => {
                  const isHotelOption = String(option.mode || "").toLowerCase() === "hotel";
                  const handoff = option.booking_handoff;
                  const copyKey = `opt-${option.option_id}`;
                  const isApplyingThis = applyingOptionId === option.option_id;
                  const canApply =
                    option.is_catalog_verified !== false &&
                    String(option.service_number || "").toUpperCase() !== "NEXT-AVAILABLE";

                  return (
                    <div
                      key={option.option_id || option.service_number}
                      className="flex flex-col justify-between rounded-2xl border border-line bg-canvas p-4"
                    >
                      <div>
                        <div className="flex items-start justify-between gap-2">
                          <span className="inline-flex items-center gap-1.5 text-sm font-bold text-ink">
                            {isHotelOption && <Building2 className="h-4 w-4 text-brand" />}
                            {option.carrier_name}{" "}
                            <span className="font-mono text-brand">{option.service_number}</span>
                          </span>
                          {option.catch_buffer_mins !== null &&
                            option.catch_buffer_mins !== undefined && (
                              <span className="shrink-0 rounded-full bg-safe-tint px-2.5 py-0.5 font-mono text-[10px] font-bold text-safe">
                                {isHotelOption
                                  ? `+${option.catch_buffer_mins}m buffer after hold`
                                  : formatBufferLabel(option.catch_buffer_mins)}
                              </span>
                            )}
                        </div>

                        {isHotelOption ? (
                          <div className="mt-2.5 space-y-1 text-xs">
                            <p className="font-semibold text-ink">
                              Recommended Late Check-In Cutoff:{" "}
                              <span className="font-mono text-brand">
                                {option.departure_local.replace("T", " ")} IST
                              </span>
                            </p>
                            <p className="font-mono text-muted">
                              Check-out stays: {option.arrival_local.replace("T", " ")} IST
                            </p>
                          </div>
                        ) : (
                          <>
                            <p className="mt-2 font-mono text-xs font-semibold text-ink">
                              {option.origin_code} → {option.destination_code}
                            </p>
                            <p className="mt-1 font-mono text-xs text-muted">
                              {option.departure_local.replace("T", " ")} →{" "}
                              {option.arrival_local.replace("T", " ")} IST
                            </p>

                            <p className="mt-2.5 text-xs font-bold text-coral">
                              {option.estimated_extra_cost_inr
                                ? `Est. Fare: ₹${Number(
                                    option.estimated_extra_cost_inr
                                  ).toLocaleString("en-IN")}`
                                : "Check live carrier fare"}
                            </p>
                          </>
                        )}

                        {option.downstream_note && (
                          <p className="mt-2.5 border-t border-line pt-2.5 text-xs leading-relaxed text-muted">
                            {option.downstream_note}
                          </p>
                        )}
                      </div>

                      {/* Action Controls */}
                      <div className="mt-4 space-y-2 border-t border-line pt-3.5">
                        {handoff && (
                          <>
                            <div className="flex items-center justify-between gap-2 rounded-xl border border-line bg-surface px-2.5 py-2 text-[11px]">
                              <span className="truncate font-mono text-muted">
                                {isHotelOption
                                  ? `Hold until ${handoff.departure_display}`
                                  : `${option.service_number} • ${handoff.travel_date}`}
                              </span>
                              <button
                                type="button"
                                onClick={() => copyToClipboard(handoff.quick_copy_text, copyKey)}
                                className="inline-flex shrink-0 items-center gap-1 rounded-lg bg-pill px-2 py-1 text-[10px] font-bold text-ink transition hover:text-brand"
                              >
                                {copiedKey === copyKey ? (
                                  <>
                                    <Check className="h-3 w-3 text-safe" />
                                    Copied
                                  </>
                                ) : (
                                  <>
                                    <Copy className="h-3 w-3" />
                                    Copy Details
                                  </>
                                )}
                              </button>
                            </div>

                            <div className={isHotelOption ? "flex flex-wrap gap-2" : "space-y-2"}>
                              <a
                                href={handoff.primary_url}
                                target="_blank"
                                rel="noopener noreferrer"
                                className={`inline-flex items-center justify-center gap-1.5 rounded-xl bg-brand px-3.5 py-2 text-xs font-bold text-white shadow-2xs transition hover:bg-brand-hover ${
                                  isHotelOption ? "flex-1 min-w-[200px]" : "w-full"
                                }`}
                              >
                                {handoff.primary_label}
                                <ExternalLink className="h-3.5 w-3.5" />
                              </a>

                              {handoff.manage_booking_url && handoff.manage_booking_label && (
                                <a
                                  href={handoff.manage_booking_url}
                                  target="_blank"
                                  rel="noopener noreferrer"
                                  className="flex w-full items-center justify-center gap-1.5 rounded-xl border border-line bg-surface px-3 py-1.5 text-[11px] font-semibold text-navy transition hover:border-brand/50 hover:bg-pill"
                                >
                                  {handoff.manage_booking_label}
                                  <ExternalLink className="h-3 w-3" />
                                </a>
                              )}

                              {canApply && isHotelOption && (
                                <button
                                  type="button"
                                  disabled={busy}
                                  onClick={() => onApplyBackupOption(option.option_id)}
                                  className="inline-flex flex-1 min-w-[240px] items-center justify-center gap-1.5 rounded-xl bg-coral px-3.5 py-2 text-xs font-bold text-white shadow-2xs transition hover:bg-coral-hover disabled:opacity-60"
                                >
                                  {isApplyingThis ? (
                                    <>
                                      <Loader2 className="h-3.5 w-3.5 animate-spin" />
                                      Updating Check-In...
                                    </>
                                  ) : (
                                    <>
                                      <CheckCircle2 className="h-3.5 w-3.5" />
                                      Hotel Confirmed Late Check-In — Update My Trip
                                    </>
                                  )}
                                </button>
                              )}
                            </div>

                            {handoff.handoff_note && (
                              <p className="text-[10px] leading-snug text-muted">
                                {handoff.handoff_note}
                              </p>
                            )}
                          </>
                        )}

                        {canApply && !isHotelOption && (
                          <button
                            type="button"
                            disabled={busy}
                            onClick={() => onApplyBackupOption(option.option_id)}
                            className="flex w-full items-center justify-center gap-1.5 rounded-xl bg-coral px-3 py-2 text-xs font-bold text-white shadow-2xs transition hover:bg-coral-hover disabled:opacity-60"
                          >
                            {isApplyingThis ? (
                              <>
                                <Loader2 className="h-3.5 w-3.5 animate-spin" />
                                Updating Trip...
                              </>
                            ) : (
                              <>
                                <CheckCircle2 className="h-3.5 w-3.5" />
                                I Booked This — Update My Trip
                              </>
                            )}
                          </button>
                        )}
                      </div>
                    </div>
                  );
                })}
              </div>
            )}
          </section>

          {/* Fast Help Kit: Self-Service Portal -> WhatsApp -> 30-Sec Counter Script -> Written Proof Email */}
          <FastHelpKit tripId={trip.id} plan={plan} />
        </div>
      )}
    </div>
  );
}