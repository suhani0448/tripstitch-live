import { useEffect, useMemo, useState } from "react";
import {
  AlertTriangle,
  ArrowDown,
  BedDouble,
  Bus,
  CheckCircle2,
  Clock,
  CloudRain,
  Plane,
  Sun,
  TrainFront,
  Wind,
} from "lucide-react";
import { api } from "../lib/api";

const STATUS_STYLES = {
  GREEN: {
    cardBorder: "border-emerald-500/35",
    badge: "border-emerald-500/40 bg-emerald-500/15 text-emerald-300",
    connector: "border-emerald-500/30 bg-emerald-500/10 text-emerald-200",
  },
  YELLOW: {
    cardBorder: "border-amber-500/45",
    badge: "border-amber-500/40 bg-amber-500/15 text-amber-300",
    connector: "border-amber-500/40 bg-amber-500/10 text-amber-200",
  },
  RED: {
    cardBorder: "border-rose-500/60",
    badge: "border-rose-500/50 bg-rose-500/15 text-rose-300",
    connector: "border-rose-500/50 bg-rose-500/15 text-rose-200",
  },
};

const WEATHER_RISK_STYLES = {
  NONE: "border-slate-700 bg-slate-950 text-slate-300",
  MODERATE: "border-amber-500/40 bg-amber-500/15 text-amber-200",
  SEVERE: "border-rose-500/50 bg-rose-500/15 text-rose-200",
};

function ModeIcon({ mode }) {
  const m = String(mode || "").toLowerCase();
  if (m === "flight") return <Plane className="h-4 w-4 text-sky-400" />;
  if (m === "train") return <TrainFront className="h-4 w-4 text-emerald-400" />;
  if (m === "bus") return <Bus className="h-4 w-4 text-amber-400" />;
  return <BedDouble className="h-4 w-4 text-violet-400" />;
}

function formatTimeIst(isoString) {
  if (!isoString) return "--";
  try {
    return new Intl.DateTimeFormat("en-IN", {
      timeZone: "Asia/Kolkata",
      day: "2-digit",
      month: "short",
      hour: "2-digit",
      minute: "2-digit",
      hour12: false,
    }).format(new Date(isoString));
  } catch {
    return isoString;
  }
}

export default function TripTimeline({ trip }) {
  const legs = trip?.legs || [];
  const evaluation = trip?.evaluation || null;
  const [weatherByHub, setWeatherByHub] = useState({});

  // Deduplicate transit hubs so we fetch live weather once per unique station/airport
  const uniqueHubs = useMemo(() => {
    const codes = new Set();
    for (const leg of legs) {
      if (String(leg.mode || "").toLowerCase() === "hotel") continue;
      if (leg.origin_code) codes.add(leg.origin_code);
      if (leg.destination_code) codes.add(leg.destination_code);
    }
    return Array.from(codes);
  }, [legs]);

  useEffect(() => {
    let cancelled = false;
    async function loadWeather() {
      if (uniqueHubs.length === 0) {
        setWeatherByHub({});
        return;
      }
      const entries = await Promise.all(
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
        for (const [code, data] of entries) {
          if (data) nextMap[code] = data;
        }
        setWeatherByHub(nextMap);
      }
    }
    loadWeather();
    return () => {
      cancelled = true;
    };
  }, [uniqueHubs.join("|")]);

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

  if (legs.length === 0) {
    return (
      <div className="rounded-2xl border border-dashed border-slate-800 bg-slate-900/40 p-10 text-center text-sm text-slate-400">
        No travel legs in this trip yet. Click <strong>Add Ticket PDF / Text</strong> above to
        upload a ticket with our Zero-PNR Parse & Discard scanner.
      </div>
    );
  }

  return (
    <div className="space-y-4">
      {/* Live Hub Weather Strip */}
      {Object.keys(weatherByHub).length > 0 && (
        <div className="rounded-2xl border border-slate-800 bg-slate-900/60 p-4">
          <div className="mb-2.5 flex items-center justify-between">
            <span className="text-xs font-semibold uppercase tracking-wider text-slate-400">
              Live Hub Weather (Open-Meteo • 15m Redis Cache)
            </span>
          </div>
          <div className="flex flex-wrap gap-2">
            {uniqueHubs.map((code) => {
              const w = weatherByHub[code];
              if (!w) return null;
              const style = WEATHER_RISK_STYLES[w.risk_level] || WEATHER_RISK_STYLES.NONE;
              return (
                <div
                  key={code}
                  className={`inline-flex items-center gap-2 rounded-xl border px-3 py-1.5 text-xs ${style}`}
                >
                  {w.risk_level === "NONE" ? (
                    <Sun className="h-3.5 w-3.5 text-amber-300" />
                  ) : (
                    <CloudRain className="h-3.5 w-3.5 text-sky-300" />
                  )}
                  <span className="font-semibold text-white">{code}</span>
                  <span>
                    {w.condition_label}
                    {w.temperature_c !== null && w.temperature_c !== undefined
                      ? ` • ${Math.round(w.temperature_c)}°C`
                      : ""}
                  </span>
                  <span className="inline-flex items-center gap-0.5 text-[11px] opacity-80">
                    <Wind className="h-3 w-3" />
                    {Math.round(w.wind_speed_kmh || 0)} km/h
                  </span>
                  {w.risk_level !== "NONE" && (
                    <span className="rounded-md bg-slate-950/60 px-1.5 py-0.5 text-[10px] font-bold">
                      {w.risk_level} (+{w.estimated_delay_mins}m)
                    </span>
                  )}
                </div>
              );
            })}
          </div>
        </div>
      )}

      {/* Stitched Multi-Leg Domino Timeline */}
      <div className="space-y-2">
        {legs.map((leg, idx) => {
          const legEval = evalByLegId[leg.id];
          const status = legEval?.leg_status || leg.leg_status || "GREEN";
          const styles = STATUS_STYLES[status] || STATUS_STYLES.GREEN;
          const delay = Number(leg.delay_minutes || 0);
          const connection = connectionByFromOrder[leg.leg_order];
          const connStyles = connection
            ? STATUS_STYLES[connection.status] || STATUS_STYLES.GREEN
            : null;

          return (
            <div key={leg.id}>
              {/* Leg Card */}
              <div
                className={`rounded-2xl border bg-slate-900/75 p-5 shadow-sm transition ${styles.cardBorder}`}
              >
                <div className="flex flex-wrap items-start justify-between gap-3">
                  <div className="flex items-start gap-3">
                    <div className="mt-0.5 flex h-10 w-10 shrink-0 items-center justify-center rounded-xl border border-slate-800 bg-slate-950">
                      <ModeIcon mode={leg.mode} />
                    </div>
                    <div>
                      <div className="flex flex-wrap items-center gap-2">
                        <span className="text-[11px] font-bold uppercase tracking-wider text-slate-400">
                          Leg #{leg.leg_order} • {leg.mode}
                        </span>
                        {delay > 0 && (
                          <span className="inline-flex items-center gap-1 rounded-full border border-rose-500/40 bg-rose-500/15 px-2 py-0.5 text-[11px] font-bold text-rose-300">
                            <Clock className="h-3 w-3" />+{delay}m DELAYED
                          </span>
                        )}
                        {legEval?.cascade_impacted && (
                          <span className="inline-flex items-center gap-1 rounded-full border border-amber-500/40 bg-amber-500/15 px-2 py-0.5 text-[11px] font-semibold text-amber-300">
                            <AlertTriangle className="h-3 w-3" />
                            Domino Cascade Impact
                          </span>
                        )}
                      </div>

                      <h3 className="mt-1 text-base font-bold text-white">
                        {leg.carrier_name}{" "}
                        <span className="text-emerald-400">{leg.service_number}</span>
                      </h3>
                      <p className="text-xs text-slate-300">
                        <span className="font-semibold text-white">{leg.origin_code}</span> →{" "}
                        <span className="font-semibold text-white">{leg.destination_code}</span>
                        {" • "}
                        Fare: {leg.fare_tier || "Standard"}
                        {leg.support_email ? ` • Support: ${leg.support_email}` : ""}
                      </p>
                    </div>
                  </div>

                  <span
                    className={`rounded-full border px-3 py-1 text-xs font-bold ${styles.badge}`}
                  >
                    {status}
                  </span>
                </div>

                {/* Timestamps Grid */}
                <div className="mt-4 grid grid-cols-1 gap-2 rounded-xl border border-slate-800 bg-slate-950/70 p-3 text-xs sm:grid-cols-3">
                  <div>
                    <span className="block text-[10px] uppercase text-slate-500">
                      {leg.mode === "hotel" ? "Late Check-In Cutoff (IST)" : "Scheduled Departure (IST)"}
                    </span>
                    <span className="font-medium text-slate-200">
                      {formatTimeIst(leg.scheduled_dep_utc)}
                    </span>
                  </div>
                  <div>
                    <span className="block text-[10px] uppercase text-slate-500">
                      {leg.mode === "hotel" ? "Check-Out (IST)" : "Scheduled Arrival (IST)"}
                    </span>
                    <span className="font-medium text-slate-200">
                      {formatTimeIst(leg.scheduled_arr_utc)}
                    </span>
                  </div>
                  <div>
                    <span className="block text-[10px] uppercase text-slate-500">
                      Estimated Arrival (IST)
                    </span>
                    <span
                      className={`font-semibold ${
                        delay > 0 ? "text-rose-300" : "text-emerald-300"
                      }`}
                    >
                      {formatTimeIst(legEval?.estimated_arr_utc || leg.estimated_arr_utc)}
                    </span>
                  </div>
                </div>

                {legEval?.status_reason && (
                  <p className="mt-3 text-xs text-slate-300">
                    <span className="font-semibold text-slate-400">Status Note:</span>{" "}
                    {legEval.status_reason}
                  </p>
                )}
              </div>

              {/* Connection Transfer Buffer Connector */}
              {idx < legs.length - 1 && connection && (
                <div className="my-2 flex items-center justify-center">
                  <div
                    className={`flex w-full max-w-2xl flex-wrap items-center justify-between gap-2 rounded-xl border px-4 py-2.5 text-xs ${connStyles.connector}`}
                  >
                    <div className="flex items-center gap-2">
                      <ArrowDown className="h-4 w-4 shrink-0" />
                      <div>
                        <span className="font-semibold">
                          Transfer {connection.from_code} → {connection.to_code}:
                        </span>{" "}
                        {connection.raw_gap_mins}m gap − ({connection.transfer_mins}m transit +{" "}
                        {connection.cutoff_mins}m cutoff)
                        <span className="block text-[11px] opacity-80">{connection.notes}</span>
                      </div>
                    </div>
                    <div className="inline-flex items-center gap-1.5 rounded-lg bg-slate-950/60 px-2.5 py-1 font-bold">
                      {connection.status === "GREEN" ? (
                        <CheckCircle2 className="h-3.5 w-3.5 text-emerald-400" />
                      ) : (
                        <AlertTriangle className="h-3.5 w-3.5" />
                      )}
                      {connection.net_buffer_mins >= 0 ? "+" : ""}
                      {connection.net_buffer_mins}m net buffer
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