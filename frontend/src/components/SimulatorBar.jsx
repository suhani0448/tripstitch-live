import { useEffect, useState } from "react";
import { Flame, Loader2, RefreshCw, RotateCcw, X, Zap } from "lucide-react";
import { api } from "../lib/api";

export default function SimulatorBar({ trip, onTripUpdated, onClose }) {
  const transitLegs = (trip?.legs || []).filter(
    (leg) => String(leg.mode || "").toLowerCase() !== "hotel"
  );

  const [selectedLegId, setSelectedLegId] = useState(transitLegs[0]?.id || "");
  const [customMinutes, setCustomMinutes] = useState(135);
  const [busyAction, setBusyAction] = useState("");
  const [feedback, setFeedback] = useState("");
  const [error, setError] = useState("");

  useEffect(() => {
    setSelectedLegId(transitLegs[0]?.id || "");
    setFeedback("");
    setError("");
  }, [trip?.id, transitLegs.length]);

  if (!trip || transitLegs.length === 0) return null;

  async function runDelayTest(delayMinutes, reason, actionName) {
    setBusyAction(actionName);
    setError("");
    setFeedback("");
    try {
      const result = await api.injectDelay({
        tripId: trip.id,
        legId: selectedLegId || transitLegs[0].id,
        delayMinutes,
        reason,
      });
      const alertInfo = result.alert_result;
      setFeedback(alertInfo?.reason || "Delay test applied to your trip.");
      await onTripUpdated(result.trip);
    } catch (err) {
      setError(err.message || "Could not test this delay right now.");
    } finally {
      setBusyAction("");
    }
  }

  async function runReset() {
    setBusyAction("reset");
    setError("");
    setFeedback("");
    try {
      const result = await api.resetSimulator(trip.id);
      setFeedback("All test delays cleared. Your original trip times are restored.");
      await onTripUpdated(result.trip);
    } catch (err) {
      setError(err.message || "Could not reset delays.");
    } finally {
      setBusyAction("");
    }
  }

  async function runRefreshTimes() {
    setBusyAction("recalc");
    setError("");
    setFeedback("");
    try {
      const updated = await api.recalculateTrip(trip.id);
      setFeedback("Connection times refreshed.");
      await onTripUpdated(updated);
    } catch (err) {
      setError(err.message || "Could not refresh connection times.");
    } finally {
      setBusyAction("");
    }
  }

  return (
    <section className="rounded-2xl border border-coral/35 bg-surface p-4 shadow-sm">
      <div className="flex flex-wrap items-start justify-between gap-3">
        <div>
          <h3 className="text-xs font-bold uppercase tracking-wider text-coral">
            Test a Delay
          </h3>
          <p className="mt-0.5 text-xs text-muted">
            See how a late train, flight, or bus affects the rest of your trip—reset anytime in 1
            click.
          </p>
        </div>

        <div className="flex flex-wrap items-center gap-2">
          <button
            type="button"
            disabled={Boolean(busyAction)}
            onClick={() =>
              runDelayTest(65, "Test 65-minute traffic or signal delay", "yellow")
            }
            className="inline-flex items-center gap-1.5 rounded-xl border border-tight/40 bg-tight-tint px-3 py-1.5 text-xs font-semibold text-tight transition hover:opacity-90 disabled:opacity-50"
          >
            {busyAction === "yellow" ? (
              <Loader2 className="h-3.5 w-3.5 animate-spin" />
            ) : (
              <Zap className="h-3.5 w-3.5" />
            )}
            +65m (Tight Connection)
          </button>

          <button
            type="button"
            disabled={Boolean(busyAction)}
            onClick={() =>
              runDelayTest(135, "Test 2-hour 15-minute winter fog delay", "red")
            }
            className="inline-flex items-center gap-1.5 rounded-xl border border-missed/45 bg-missed-tint px-3 py-1.5 text-xs font-semibold text-missed transition hover:opacity-90 disabled:opacity-50"
          >
            {busyAction === "red" ? (
              <Loader2 className="h-3.5 w-3.5 animate-spin" />
            ) : (
              <Flame className="h-3.5 w-3.5" />
            )}
            +2h 15m Fog Delay
          </button>

          <button
            type="button"
            disabled={Boolean(busyAction)}
            onClick={runReset}
            className="inline-flex items-center gap-1.5 rounded-xl border border-line bg-canvas px-3 py-1.5 text-xs font-semibold text-ink transition hover:bg-pill disabled:opacity-50"
          >
            {busyAction === "reset" ? (
              <Loader2 className="h-3.5 w-3.5 animate-spin" />
            ) : (
              <RotateCcw className="h-3.5 w-3.5" />
            )}
            Reset Delays
          </button>

          {onClose && (
            <button
              type="button"
              onClick={onClose}
              aria-label="Hide Test a Delay panel"
              className="rounded-lg p-1.5 text-muted transition hover:bg-pill hover:text-ink"
            >
              <X className="h-4 w-4" />
            </button>
          )}
        </div>
      </div>

      {/* Custom Delay Controls */}
      <div className="mt-3 flex flex-wrap items-center gap-2 border-t border-line pt-3 text-xs">
        <span className="font-medium text-muted">Choose Stop:</span>
        <select
          value={selectedLegId}
          onChange={(e) => setSelectedLegId(e.target.value)}
          className="rounded-lg border border-line bg-canvas px-2.5 py-1.5 text-xs text-ink focus:border-brand focus:outline-none"
        >
          {transitLegs.map((leg) => (
            <option key={leg.id} value={leg.id}>
              Stop #{leg.leg_order}: {leg.carrier_name} {leg.service_number} ({leg.origin_code} →{" "}
              {leg.destination_code})
            </option>
          ))}
        </select>

        <input
          type="number"
          min={0}
          max={720}
          value={customMinutes}
          onChange={(e) => setCustomMinutes(Number(e.target.value))}
          className="w-20 rounded-lg border border-line bg-canvas px-2.5 py-1.5 font-mono text-xs text-ink focus:border-brand focus:outline-none"
        />
        <span className="text-muted">mins</span>

        <button
          type="button"
          disabled={Boolean(busyAction)}
          onClick={() =>
            runDelayTest(
              Math.max(0, Math.min(720, Number(customMinutes) || 0)),
              "Custom delay test",
              "custom"
            )
          }
          className="rounded-lg bg-navy-tint px-3 py-1.5 text-xs font-semibold text-navy transition hover:opacity-85 disabled:opacity-50"
        >
          {busyAction === "custom" ? "Applying..." : "Apply Delay"}
        </button>

        <button
          type="button"
          disabled={Boolean(busyAction)}
          onClick={runRefreshTimes}
          className="ml-auto inline-flex items-center gap-1 rounded-lg px-2.5 py-1.5 text-xs font-medium text-muted transition hover:bg-pill hover:text-ink"
        >
          <RefreshCw className={`h-3.5 w-3.5 ${busyAction === "recalc" ? "animate-spin" : ""}`} />
          Refresh Times
        </button>
      </div>

      {feedback && (
        <div className="mt-3 rounded-xl border border-brand/25 bg-brand/10 px-3 py-2 text-xs font-medium text-brand">
          {feedback}
        </div>
      )}
      {error && (
        <div className="mt-3 rounded-xl border border-missed/40 bg-missed-tint px-3 py-2 text-xs font-medium text-missed">
          {error}
        </div>
      )}
    </section>
  );
}