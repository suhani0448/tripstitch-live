import { supabase } from "./supabase";

const API_BASE_URL =
  import.meta.env.VITE_API_BASE_URL || "http://127.0.0.1:8000";

const FIELD_LABELS = {
  carrier_name: "Carrier",
  service_number: "Service / Flight #",
  origin_code: "Origin Code",
  destination_code: "Destination Code",
  departure_local: "Departure Local",
  arrival_local: "Arrival Local",
  support_email: "Verified Support Email",
  fare_tier: "Fare Tier",
  mode: "Mode",
};

function formatApiError(detail, status) {
  if (typeof detail === "string" && detail.trim()) {
    return detail;
  }
  if (Array.isArray(detail) && detail.length > 0) {
    return detail
      .map((item) => {
        if (typeof item === "string") return item;
        const loc = Array.isArray(item?.loc) ? item.loc : [];
        const lastKey = loc[loc.length - 1];
        const legNum =
          loc[0] === "body" && loc[1] === "legs" && typeof loc[2] === "number"
            ? loc[2] + 1
            : null;
        const label =
          FIELD_LABELS[lastKey] || (typeof lastKey === "string" ? lastKey : "");
        const prefix = legNum ? `Leg #${legNum} ${label}`.trim() : label;
        const msg = String(item?.msg || "Invalid value").replace(
          /^Value error,\s*/i,
          ""
        );
        return prefix ? `${prefix}: ${msg}` : msg;
      })
      .join(" • ");
  }
  if (detail && typeof detail === "object") {
    return detail.message || JSON.stringify(detail);
  }
  return `Request failed (${status})`;
}

async function getAuthHeaders() {
  const {
    data: { session },
  } = await supabase.auth.getSession();

  if (!session?.access_token) {
    throw new Error("Please sign in first.");
  }
  return {
    Authorization: `Bearer ${session.access_token}`,
  };
}

async function apiRequest(path, options = {}) {
  const authHeaders = await getAuthHeaders();
  const isFormData = options.body instanceof FormData;

  const headers = {
    ...authHeaders,
    ...(isFormData ? {} : { "Content-Type": "application/json" }),
    ...(options.headers || {}),
  };

  const response = await fetch(`${API_BASE_URL}${path}`, {
    ...options,
    headers,
  });

  const data = await response.json().catch(() => ({}));
  if (!response.ok) {
    throw new Error(formatApiError(data.detail, response.status));
  }
  return data;
}

export const api = {
  // Trips
  listTrips: () => apiRequest("/api/v1/trips"),
  createTrip: (title) =>
    apiRequest("/api/v1/trips", {
      method: "POST",
      body: JSON.stringify({ title }),
    }),
  seedDemoTrip: () =>
    apiRequest("/api/v1/trips/seed-demo", {
      method: "POST",
    }),
  getTrip: (tripId) => apiRequest(`/api/v1/trips/${tripId}`),
  deleteTrip: (tripId) =>
    apiRequest(`/api/v1/trips/${tripId}`, {
      method: "DELETE",
    }),
  recalculateTrip: (tripId) =>
    apiRequest(`/api/v1/trips/${tripId}/recalculate`, {
      method: "POST",
    }),
  reportLegDelay: ({ tripId, legId, delayMinutes, reason }) =>
    apiRequest(`/api/v1/trips/${tripId}/legs/${legId}/delay`, {
      method: "POST",
      body: JSON.stringify({
        delay_minutes: delayMinutes,
        ...(reason ? { reason } : {}),
      }),
    }),

  // Zero-PNR Ticket Ingestion (Parse & Discard)
  parsePreview: ({ file, rawText, tripId }) => {
    const formData = new FormData();
    if (file) formData.append("file", file);
    if (rawText) formData.append("raw_text", rawText);
    if (tripId) formData.append("trip_id", tripId);
    return apiRequest("/api/v1/legs/parse-preview", {
      method: "POST",
      body: formData,
    });
  },
  confirmLegs: (tripId, legs) =>
    apiRequest("/api/v1/legs/confirm", {
      method: "POST",
      body: JSON.stringify({ trip_id: tripId, legs }),
    }),

  // Simulator, Weather & Alerts
  injectDelay: ({ tripId, legId = null, delayMinutes = 135, reason }) =>
    apiRequest("/api/v1/simulator/inject-delay", {
      method: "POST",
      body: JSON.stringify({
        trip_id: tripId,
        ...(legId ? { leg_id: legId } : {}),
        delay_minutes: delayMinutes,
        ...(reason ? { reason } : {}),
      }),
    }),
  resetSimulator: (tripId) =>
    apiRequest("/api/v1/simulator/reset", {
      method: "POST",
      body: JSON.stringify({ trip_id: tripId }),
    }),
  getHubWeather: (locationCode) =>
    apiRequest(`/api/v1/simulator/weather/${encodeURIComponent(locationCode)}`),
  getAlerts: (limit = 30) => apiRequest(`/api/v1/alerts?limit=${limit}`),
  clearAlerts: (tripId = null) =>
    apiRequest(
      tripId
        ? `/api/v1/alerts?trip_id=${encodeURIComponent(tripId)}`
        : "/api/v1/alerts",
      { method: "DELETE" }
    ),

  // LangGraph Recovery Agent & Smart Booking Hand-Off
  triggerRecovery: (tripId) =>
    apiRequest(`/api/v1/trips/${tripId}/recover`, {
      method: "POST",
    }),
  getRecoveryPlan: (tripId) => apiRequest(`/api/v1/trips/${tripId}/recovery`),
  applyBackupOption: (tripId, { optionId, planId = null }) =>
    apiRequest(`/api/v1/trips/${tripId}/recovery/apply-backup`, {
      method: "POST",
      body: JSON.stringify({
        option_id: optionId,
        ...(planId ? { plan_id: planId } : {}),
      }),
    }),
  resolveRecoveryPlan: (planId) =>
    apiRequest(`/api/v1/recovery/${planId}/resolve`, {
      method: "POST",
    }),
};