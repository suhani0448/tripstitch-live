import { useEffect, useState } from "react";
import { Flame, Loader2, RefreshCw, RotateCcw, Zap } from "lucide-react";
import { api } from "../lib/api";

export default function SimulatorBar({ trip, onTripUpdated }) {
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

  async function runInject(delayMinutes, reason, actionName) {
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
      const queueNote = alertInfo?.recovery_job_queued
        ? " Recovery job queued in Redis."
        : "";
      setFeedback(`${alertInfo?.reason || "Delay applied."}${queueNote}`);
      await onTripUpdated(result.trip);
    } catch (err) {
      setError(err.message || "Could not inject simulated delay.");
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
      setFeedback("All simulated delays cleared. Trip buffers restored.");
      await onTripUpdated(result.trip);
    } catch (err) {
      setError(err.message || "Could not reset delays.");
    } finally {
      setBusyAction("");
    }
  }

  async function runRecalculate() {
    setBusyAction("recalc");
    setError("");
    setFeedback("");
    try {
      const updated = await api.recalculateTrip(trip.id);
      setFeedback("UTC domino buffers recalculated cleanly.");
      await onTripUpdated(updated);
    } catch (err) {
      setError(err.message || "Could not recalculate trip.");
    } finally {
      setBusyAction("");
    }
  }

  return (
    <div className="rounded-2xl border border-slate-800 bg-slate-900/75 p-4">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <div>
          <h3 className="text-xs font-bold uppercase tracking-wider text-amber-300">
            Live Disruption Simulator
          </h3>
          <p className="text-xs text-slate-400">
            Test UTC domino cascade math, Redis alert deduplication, and AI recovery on demand.
          </p>
        </div>

        <div className="flex flex-wrap items-center gap-2">
          <button
            type="button"
            disabled={Boolean(busyAction)}
            onClick={() =>
              runInject(65, "Simulated moderate traffic/signal delay", "yellow")
            }
            className="inline-flex items-center gap-1.5 rounded-xl border border-amber-500/40 bg-amber-500/15 px-3 py-1.5 text-xs font-semibold text-amber-200 transition hover:bg-amber-500/25 disabled:opacity-50"
          >
            {busyAction === "yellow" ? (
              <Loader2 className="h-3.5 w-3.5 animate-spin" />
            ) : (
              <Zap className="h-3.5 w-3.5" />
            )}
            +65m (Tight Yellow)
          </button>

          <button
            type="button"
            disabled={Boolean(busyAction)}
            onClick={() =>
              runInject(135, "Simulated dense North India winter fog", "red")
            }
            className="inline-flex items-center gap-1.5 rounded-xl border border-rose-500/50 bg-rose-500/20 px-3 py-1.5 text-xs font-semibold text-rose-200 transition hover:bg-rose-500/30 disabled:opacity-50"
          >
            {busyAction === "red" ? (
              <Loader2 className="h-3.5 w-3.5 animate-spin" />
            ) : (
              <Flame className="h-3.5 w-3.5" />
            )}
            +135m Fog Delay (Red Domino)
          </button>

          <button
            type="button"
            disabled={Boolean(busyAction)}
            onClick={runReset}
            className="inline-flex items-center gap-1.5 rounded-xl border border-slate-700 bg-slate-800 px-3 py-1.5 text-xs font-medium text-slate-200 transition hover:bg-slate-700 disabled:opacity-50"
          >
            {busyAction === "reset" ? (
              <Loader2 className="h-3.5 w-3.5 animate-spin" />
            ) : (
              <RotateCcw className="h-3.5 w-3.5" />
            )}
            Reset Delays
          </button>
        </div>
      </div>

      {/* Custom Leg Delay Controls */}
      <div className="mt-3 flex flex-wrap items-center gap-2 border-t border-slate-800/80 pt-3 text-xs">
        <span className="text-slate-400">Target Leg:</span>
        <select
          value={selectedLegId}
          onChange={(e) => setSelectedLegId(e.target.value)}
          className="rounded-lg border border-slate-700 bg-slate-950 px-2.5 py-1.5 text-xs text-white"
        >
          {transitLegs.map((leg) => (
            <option key={leg.id} value={leg.id}>
              Leg #{leg.leg_order}: {leg.carrier_name} {leg.service_number} ({leg.origin_code} →{" "}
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
          className="w-20 rounded-lg border border-slate-700 bg-slate-950 px-2.5 py-1.5 text-xs text-white"
        />
        <span className="text-slate-400">mins</span>

        <button
          type="button"
          disabled={Boolean(busyAction)}
          onClick={() =>
            runInject(
              Math.max(0, Math.min(720, Number(customMinutes) || 0)),
              "Custom simulated delay",
              "custom"
            )
          }
          className="rounded-lg border border-slate-700 bg-slate-800 px-3 py-1.5 text-xs font-medium text-white hover:bg-slate-700 disabled:opacity-50"
        >
          {busyAction === "custom" ? "Applying..." : "Apply Custom Delay"}
        </button>

        <button
          type="button"
          disabled={Boolean(busyAction)}
          onClick={runRecalculate}
          className="ml-auto inline-flex items-center gap-1 rounded-lg px-2.5 py-1.5 text-xs text-slate-400 hover:bg-slate-800 hover:text-white"
        >
          <RefreshCw className={`h-3.5 w-3.5 ${busyAction === "recalc" ? "animate-spin" : ""}`} />
          Recalculate
        </button>
      </div>

      {feedback && (
        <div className="mt-3 rounded-xl border border-sky-500/30 bg-sky-500/10 px-3 py-2 text-xs text-sky-200">
          {feedback}
        </div>
      )}
      {error && (
        <div className="mt-3 rounded-xl border border-rose-500/40 bg-rose-500/10 px-3 py-2 text-xs text-rose-300">
          {error}
        </div>
      )}
    </div>
  );
}