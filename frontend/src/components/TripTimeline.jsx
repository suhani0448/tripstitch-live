import { useEffect, useMemo, useState } from "react";
import {
  AlertTriangle,
  ArrowDown,
  ArrowRight,
  BedDouble,
  Bus,
  Check,
  CheckCircle2,
  Clock,
  CloudRain,
  Loader2,
  Pencil,
  Plane,
  Sun,
  TrainFront,
  Upload,
  Wind,
  X,
} from "lucide-react";
import { api } from "../lib/api";
import {
  formatBufferLabel,
  formatIstTimestamp,
  getModeDisplay,
  getStatusMeta,
} from "../lib/travelDisplay";

const WEATHER_RISK_STYLES = {
  NONE: "border-line bg-surface text-ink",
  MODERATE: "border-tight/40 bg-tight-tint text-tight",
  SEVERE: "border-missed/45 bg-missed-tint text-missed",
};

const QUICK_DELAY_PRESETS = [
  { label: "On time", mins: 0 },
  { label: "+30m", mins: 30 },
  { label: "+60m", mins: 60 },
  { label: "+90m", mins: 90 },
  { label: "+2h", mins: 120 },
];

const DELAY_REASON_OPTIONS = [
  "Gate / platform announcement",
  "Dense fog / bad weather",
  "Late incoming aircraft / train",
  "Signal hold / operational delay",
  "Traffic / road delay",
];

function ModeIcon({ mode }) {
  const normalized = String(mode || "").toLowerCase();
  if (normalized === "flight") return <Plane className="h-4 w-4" />;
  if (normalized === "train") return <TrainFront className="h-4 w-4" />;
  if (normalized === "bus") return <Bus className="h-4 w-4" />;
  return <BedDouble className="h-4 w-4" />;
}

export default function TripTimeline({ trip, onOpenUpload, onTripUpdated }) {
  const legs = trip?.legs || [];
  const evaluation = trip?.evaluation || null;
  const [weatherByHub, setWeatherByHub] = useState({});

  // Inline "Report My Delay" state (strictly one open editor at a time)
  const [editingLegId, setEditingLegId] = useState(null);
  const [draftMinutes, setDraftMinutes] = useState("60");
  const [draftReason, setDraftReason] = useState(DELAY_REASON_OPTIONS[0]);
  const [submittingLegId, setSubmittingLegId] = useState("");
  const [delayError, setDelayError] = useState("");

  useEffect(() => {
    setEditingLegId(null);
    setSubmittingLegId("");
    setDelayError("");
  }, [trip?.id]);

  const uniqueHubs = useMemo(() => {
    const codes = new Set();
    for (const leg of legs) {
      if (String(leg.mode || "").toLowerCase() === "hotel") continue;
      if (leg.origin_code) codes.add(leg.origin_code);
      if (leg.destination_code) codes.add(leg.destination_code);
    }
    return Array.from(codes);
  }, [legs]);

  const hubSignature = uniqueHubs.join("|");

  useEffect(() => {
    let cancelled = false;
    async function loadWeather() {
      if (uniqueHubs.length === 0) {
        setWeatherByHub({});
        return;
      }
      const results = await Promise.all(
        uniqueHubs.map(async (code) => {
          try {
            const data = await api.getHubWeather(code);
            return [code, data];
          } catch {
            return [code, null];
          }
        })
      );
      if (!cancelled) {
        const nextMap = {};
        for (const [code, data] of results) {
          if (data) nextMap[code] = data;
        }
        setWeatherByHub(nextMap);
      }
    }
    loadWeather();
    return () => {
      cancelled = true;
    };
  }, [hubSignature]);

  const evalByLegId = useMemo(() => {
    const map = {};
    for (const item of evaluation?.legs || []) {
      if (item.leg_id) map[item.leg_id] = item;
    }
    return map;
  }, [evaluation]);

  const connectionByFromOrder = useMemo(() => {
    const map = {};
    for (const conn of evaluation?.connections || []) {
      map[conn.from_leg_order] = conn;
    }
    return map;
  }, [evaluation]);

  function openDelayEditor(leg) {
    if (editingLegId === leg.id) {
      setEditingLegId(null);
      setDelayError("");
      return;
    }
    const existingDelay = Math.max(0, Number(leg.delay_minutes || 0));
    const existingReason = leg.reported_delay_reason;
    setEditingLegId(leg.id);
    setDraftMinutes(String(existingDelay > 0 ? existingDelay : 60));
    setDraftReason(
      existingReason && DELAY_REASON_OPTIONS.includes(existingReason)
        ? existingReason
        : DELAY_REASON_OPTIONS[0]
    );
    setDelayError("");
  }

  async function handleSubmitDelay(event, leg) {
    event.preventDefault();
    if (!trip?.id || !leg?.id) return;

    const parsed = Number(draftMinutes);
    if (Number.isNaN(parsed) || parsed < 0 || parsed > 720) {
      setDelayError("Enter a delay between 0 and 720 minutes.");
      return;
    }

    const clampedMinutes = Math.round(parsed);
    setSubmittingLegId(leg.id);
    setDelayError("");
    try {
      const result = await api.reportLegDelay({
        tripId: trip.id,
        legId: leg.id,
        delayMinutes: clampedMinutes,
        reason: draftReason,
      });
      setEditingLegId(null);
      if (onTripUpdated) {
        await onTripUpdated(result.trip, {
          leg,
          delayMinutes: clampedMinutes,
          reason: result.reason,
        });
      }
    } catch (err) {
      setDelayError(err.message || "Could not update this delay right now.");
    } finally {
      setSubmittingLegId("");
    }
  }

  if (legs.length === 0) {
    return (
      <div className="rounded-3xl border border-dashed border-line bg-surface p-10 text-center shadow-xs">
        <div className="mx-auto flex h-12 w-12 items-center justify-center rounded-2xl bg-brand/12 text-brand">
          <Upload className="h-6 w-6" />
        </div>
        <h3 className="mt-4 text-base font-bold text-ink">No tickets added to this trip yet</h3>
        <p className="mx-auto mt-1.5 max-w-md text-sm text-muted">
          Upload a ticket PDF or paste your confirmation text. We read your travel times and
          erase your file right away.
        </p>
        {onOpenUpload && (
          <button
            type="button"
            onClick={onOpenUpload}
            className="mt-5 inline-flex items-center gap-2 rounded-full bg-brand px-5 py-2.5 text-sm font-semibold text-white shadow-xs transition hover:bg-brand-hover"
          >
            <Upload className="h-4 w-4" />
            Add Your First Ticket
          </button>
        )}
      </div>
    );
  }

  return (
    <div className="space-y-4">
      {/* Live City Weather Strip */}
      {Object.keys(weatherByHub).length > 0 && (
        <div className="rounded-2xl border border-line bg-surface p-4 shadow-xs">
          <div className="mb-2.5 flex items-center justify-between">
            <span className="text-xs font-bold uppercase tracking-wider text-muted">
              Live City Weather Along Your Route
            </span>
          </div>
          <div className="flex flex-wrap gap-2">
            {uniqueHubs.map((code) => {
              const weather = weatherByHub[code];
              if (!weather) return null;
              const pillStyle =
                WEATHER_RISK_STYLES[weather.risk_level] || WEATHER_RISK_STYLES.NONE;

              return (
                <div
                  key={code}
                  className={`inline-flex items-center gap-2 rounded-xl border px-3 py-1.5 text-xs ${pillStyle}`}
                >
                  {weather.risk_level === "NONE" ? (
                    <Sun className="h-3.5 w-3.5 text-tight" />
                  ) : (
                    <CloudRain className="h-3.5 w-3.5" />
                  )}
                  <span className="font-mono font-bold">{code}</span>
                  <span>
                    {weather.condition_label}
                    {weather.temperature_c !== null && weather.temperature_c !== undefined
                      ? ` • ${Math.round(weather.temperature_c)}°C`
                      : ""}
                  </span>
                  <span className="inline-flex items-center gap-0.5 text-[11px] opacity-80">
                    <Wind className="h-3 w-3" />
                    {Math.round(weather.wind_speed_kmh || 0)} km/h
                  </span>
                  {weather.risk_level !== "NONE" && (
                    <span className="rounded-md bg-surface/80 px-1.5 py-0.5 font-mono text-[10px] font-bold">
                      Delay risk (+{weather.estimated_delay_mins}m)
                    </span>
                  )}
                </div>
              );
            })}
          </div>
        </div>
      )}

      {/* Stitched Boarding-Pass Journey Cards */}
      <div className="space-y-2.5">
        {legs.map((leg, index) => {
          const legEval = evalByLegId[leg.id];
          const status = legEval?.leg_status || leg.leg_status || "GREEN";
          const statusMeta = getStatusMeta(status);
          const modeInfo = getModeDisplay(leg.mode);
          const delay = Number(leg.delay_minutes || 0);
          const connection = connectionByFromOrder[leg.leg_order];
          const connMeta = connection ? getStatusMeta(connection.status) : null;
          const isHotel = String(leg.mode || "").toLowerCase() === "hotel";
          const isEditing = editingLegId === leg.id;
          const isSaving = submittingLegId === leg.id;

          return (
            <div key={leg.id}>
              {/* Leg Boarding-Pass Card */}
              <div
                className={`relative overflow-hidden rounded-2xl border bg-surface p-5 pl-6 shadow-xs transition ${statusMeta.cardBorderClass}`}
              >
                <span
                  className={`absolute inset-y-0 left-0 w-1.5 ${statusMeta.railClass}`}
                  aria-hidden="true"
                />

                <div className="flex flex-wrap items-start justify-between gap-3">
                  <div className="flex items-start gap-3.5">
                    <div
                      className={`mt-0.5 flex h-10 w-10 shrink-0 items-center justify-center rounded-xl ${modeInfo.badgeClass}`}
                    >
                      <ModeIcon mode={leg.mode} />
                    </div>
                    <div>
                      <div className="flex flex-wrap items-center gap-2">
                        <span className="text-xs font-semibold text-muted">
                          Stop #{leg.leg_order} • {modeInfo.label}
                        </span>
                        {delay > 0 && (
                          <span className="inline-flex items-center gap-1 rounded-full bg-missed-tint px-2 py-0.5 font-mono text-[11px] font-bold text-missed">
                            <Clock className="h-3 w-3" />+{delay}m late
                          </span>
                        )}
                        {delay > 0 && leg.reported_delay_reason && (
                          <span className="inline-flex items-center gap-1 rounded-full border border-line bg-canvas px-2 py-0.5 text-[10px] font-medium text-muted">
                            {leg.reported_delay_reason}
                          </span>
                        )}
                        {legEval?.cascade_impacted && (
                          <span className="inline-flex items-center gap-1 rounded-full bg-tight-tint px-2 py-0.5 text-[11px] font-semibold text-tight">
                            <AlertTriangle className="h-3 w-3" />
                            Affected by earlier delay
                          </span>
                        )}
                      </div>

                      <h3 className="mt-1 text-base font-bold text-ink">
                        {leg.carrier_name}{" "}
                        <span className="font-mono text-brand">{leg.service_number}</span>
                      </h3>

                      <div className="mt-0.5 flex flex-wrap items-center gap-x-2 gap-y-1 text-xs text-muted">
                        <span className="inline-flex items-center gap-1 font-mono font-bold text-ink">
                          {leg.origin_code}
                          <ArrowRight className="h-3 w-3 text-muted" />
                          {leg.destination_code}
                        </span>
                        <span>•</span>
                        <span>Class: {leg.fare_tier || "Standard"}</span>
                        {leg.support_email && (
                          <>
                            <span>•</span>
                            <span>Support: {leg.support_email}</span>
                          </>
                        )}
                      </div>
                    </div>
                  </div>

                  <span
                    className={`inline-flex items-center gap-1.5 rounded-full border px-3 py-1 text-xs font-bold ${statusMeta.badgeClass}`}
                  >
                    <span className={`h-1.5 w-1.5 rounded-full ${statusMeta.dotClass}`} />
                    {statusMeta.label}
                  </span>
                </div>

                {/* Timestamps Strip */}
                <div className="mt-4 grid grid-cols-1 gap-3 rounded-xl border border-line bg-canvas p-3 text-xs sm:grid-cols-3">
                  <div>
                    <span className="block text-[10px] font-semibold uppercase tracking-wider text-muted">
                      {isHotel ? "Check-In Cutoff (IST)" : "Scheduled Departure"}
                    </span>
                    <span className="mt-0.5 block font-mono font-semibold text-ink">
                      {formatIstTimestamp(leg.scheduled_dep_utc)}
                    </span>
                  </div>
                  <div>
                    <span className="block text-[10px] font-semibold uppercase tracking-wider text-muted">
                      {isHotel ? "Check-Out (IST)" : "Scheduled Arrival"}
                    </span>
                    <span
                      className={`mt-0.5 block font-mono font-semibold ${
                        delay > 0 ? "text-muted line-through" : "text-ink"
                      }`}
                    >
                      {formatIstTimestamp(leg.scheduled_arr_utc)}
                    </span>
                  </div>
                  <div>
                    <span className="block text-[10px] font-semibold uppercase tracking-wider text-muted">
                      {delay > 0 ? "Updated Arrival" : "Expected Arrival"}
                    </span>
                    <span
                      className={`mt-0.5 block font-mono font-bold ${
                        delay > 0 ? "text-missed" : "text-safe"
                      }`}
                    >
                      {formatIstTimestamp(legEval?.estimated_arr_utc || leg.estimated_arr_utc)}
                    </span>
                  </div>
                </div>

                {/* Card Footer: Note + Traveler-Facing Report My Delay Trigger */}
                <div className="mt-3 flex flex-wrap items-center justify-between gap-2.5">
                  <p className="min-w-0 flex-1 text-xs leading-relaxed text-muted">
                    {legEval?.status_reason && (
                      <>
                        <strong className="text-ink">Note:</strong> {legEval.status_reason}
                      </>
                    )}
                  </p>

                  {!isHotel && (
                    <button
                      type="button"
                      disabled={Boolean(submittingLegId)}
                      onClick={() => openDelayEditor(leg)}
                      className={`inline-flex shrink-0 items-center gap-1.5 rounded-full border px-3 py-1.5 text-[11px] font-semibold transition disabled:opacity-50 ${
                        isEditing
                          ? "border-brand bg-brand/10 text-brand"
                          : delay > 0
                          ? "border-missed/40 bg-missed-tint/70 text-missed hover:bg-missed-tint"
                          : "border-line bg-canvas text-navy hover:border-coral/45 hover:text-coral"
                      }`}
                    >
                      {isEditing ? (
                        <>
                          <X className="h-3 w-3" />
                          Close
                        </>
                      ) : delay > 0 ? (
                        <>
                          <Pencil className="h-3 w-3" />
                          Edit Delay
                        </>
                      ) : (
                        <>
                          <Clock className="h-3 w-3" />
                          Report Delay
                        </>
                      )}
                    </button>
                  )}
                </div>

                {/* Single Inline "Report My Delay" Editor */}
                {!isHotel && isEditing && (
                  <form
                    onSubmit={(e) => handleSubmitDelay(e, leg)}
                    className="mt-3 space-y-3 rounded-2xl border border-brand/35 bg-canvas p-4 text-xs"
                  >
                    <div className="flex flex-wrap items-center justify-between gap-2">
                      <div>
                        <p className="font-bold text-ink">
                          Heard an update for {leg.carrier_name} {leg.service_number}?
                        </p>
                        <p className="mt-0.5 text-[11px] text-muted">
                          Enter the announced delay to recalculate your connections immediately.
                        </p>
                      </div>
                    </div>

                    {/* Quick Preset Pills */}
                    <div className="flex flex-wrap items-center gap-1.5">
                      {QUICK_DELAY_PRESETS.map((preset) => {
                        const selected = Number(draftMinutes) === preset.mins;
                        return (
                          <button
                            key={preset.mins}
                            type="button"
                            disabled={isSaving}
                            onClick={() => setDraftMinutes(String(preset.mins))}
                            className={`rounded-full border px-3 py-1 text-[11px] font-semibold transition ${
                              selected
                                ? preset.mins === 0
                                  ? "border-safe bg-safe-tint text-safe"
                                  : "border-coral bg-coral/15 text-coral"
                                : "border-line bg-surface text-muted hover:text-ink"
                            }`}
                          >
                            {preset.label}
                          </button>
                        );
                      })}
                    </div>

                    {/* Custom Minutes + Reason Row */}
                    <div className="flex flex-wrap items-end gap-3">
                      <label className="flex flex-col gap-1">
                        <span className="text-[10px] font-semibold uppercase tracking-wider text-muted">
                          Minutes Late
                        </span>
                        <input
                          type="number"
                          min={0}
                          max={720}
                          step={5}
                          value={draftMinutes}
                          disabled={isSaving}
                          onChange={(e) => setDraftMinutes(e.target.value)}
                          className="w-24 rounded-xl border border-line bg-surface px-3 py-1.5 font-mono text-xs font-semibold text-ink focus:border-brand focus:outline-none"
                        />
                      </label>

                      <label className="flex min-w-[210px] flex-1 flex-col gap-1">
                        <span className="text-[10px] font-semibold uppercase tracking-wider text-muted">
                          Reason (used for Rights Guidance)
                        </span>
                        <select
                          value={draftReason}
                          disabled={isSaving || Number(draftMinutes) === 0}
                          onChange={(e) => setDraftReason(e.target.value)}
                          className="rounded-xl border border-line bg-surface px-3 py-1.5 text-xs text-ink focus:border-brand focus:outline-none disabled:opacity-60"
                        >
                          {DELAY_REASON_OPTIONS.map((option) => (
                            <option key={option} value={option}>
                              {option}
                            </option>
                          ))}
                        </select>
                      </label>

                      <div className="flex items-center gap-2">
                        <button
                          type="button"
                          disabled={isSaving}
                          onClick={() => {
                            setEditingLegId(null);
                            setDelayError("");
                          }}
                          className="rounded-xl border border-line bg-surface px-3.5 py-2 text-xs font-semibold text-ink transition hover:bg-pill disabled:opacity-50"
                        >
                          Cancel
                        </button>
                        <button
                          type="submit"
                          disabled={isSaving}
                          className="inline-flex items-center gap-1.5 rounded-xl bg-brand px-4 py-2 text-xs font-bold text-white shadow-2xs transition hover:bg-brand-hover disabled:opacity-60"
                        >
                          {isSaving ? (
                            <>
                              <Loader2 className="h-3.5 w-3.5 animate-spin" />
                              Updating...
                            </>
                          ) : (
                            <>
                              <Check className="h-3.5 w-3.5" />
                              Update Timeline
                            </>
                          )}
                        </button>
                      </div>
                    </div>

                    {delayError && (
                      <div className="rounded-xl border border-missed/40 bg-missed-tint px-3 py-2 text-[11px] font-medium text-missed">
                        {delayError}
                      </div>
                    )}
                  </form>
                )}
              </div>

              {/* Transfer Cushion Connector Between Stops */}
              {index < legs.length - 1 && connection && connMeta && (
                <div className="my-2 flex justify-center px-2">
                  <div
                    className={`flex w-full flex-wrap items-center justify-between gap-2 rounded-xl border border-dashed px-4 py-2.5 text-xs ${connMeta.connectorClass}`}
                  >
                    <div className="flex items-start gap-2">
                      <ArrowDown className="mt-0.5 h-4 w-4 shrink-0" />
                      <div>
                        <span className="font-semibold">
                          Transfer{" "}
                          <span className="font-mono">
                            {connection.from_code} → {connection.to_code}
                          </span>
                          :
                        </span>{" "}
                        {connection.raw_gap_mins}m gap − ({connection.transfer_mins}m travel +{" "}
                        {connection.cutoff_mins}m check-in cutoff)
                        {connection.notes && (
                          <span className="block text-[11px] opacity-85">
                            {connection.notes}
                          </span>
                        )}
                      </div>
                    </div>

                    <div className="inline-flex items-center gap-1.5 rounded-lg bg-surface/85 px-2.5 py-1 font-mono font-bold">
                      {connection.status === "GREEN" ? (
                        <CheckCircle2 className="h-3.5 w-3.5" />
                      ) : (
                        <AlertTriangle className="h-3.5 w-3.5" />
                      )}
                      {formatBufferLabel(connection.net_buffer_mins)}
                    </div>
                  </div>
                </div>
              )}
            </div>
          );
        })}
      </div>
    </div>
  );
}