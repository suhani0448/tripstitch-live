const IST_TIME_FORMATTER = new Intl.DateTimeFormat("en-IN", {
  timeZone: "Asia/Kolkata",
  day: "2-digit",
  month: "short",
  hour: "2-digit",
  minute: "2-digit",
  hour12: false,
});

export const TRIP_STATUS_META = {
  GREEN: {
    label: "On Time",
    shortLabel: "Safe",
    dotClass: "bg-safe",
    badgeClass: "border-safe/30 bg-safe-tint text-safe",
    railClass: "bg-safe",
    cardBorderClass: "border-line hover:border-safe/50",
    connectorClass: "border-safe/30 bg-safe-tint/70 text-safe",
  },
  YELLOW: {
    label: "Tight Connection",
    shortLabel: "Tight",
    dotClass: "bg-tight",
    badgeClass: "border-tight/35 bg-tight-tint text-tight",
    railClass: "bg-tight",
    cardBorderClass: "border-tight/50",
    connectorClass: "border-tight/40 bg-tight-tint/80 text-tight",
  },
  RED: {
    label: "Connection at Risk",
    shortLabel: "Delayed",
    dotClass: "bg-missed",
    badgeClass: "border-missed/40 bg-missed-tint text-missed",
    railClass: "bg-missed",
    cardBorderClass: "border-missed/60",
    connectorClass: "border-missed/45 bg-missed-tint/85 text-missed",
  },
};

export const MODE_DISPLAY = {
  train: { label: "Train", badgeClass: "bg-brand/12 text-brand" },
  flight: { label: "Flight", badgeClass: "bg-navy-tint text-navy" },
  bus: { label: "Bus", badgeClass: "bg-tight-tint text-tight" },
  hotel: { label: "Hotel Stay", badgeClass: "bg-coral/12 text-coral" },
};

export function getStatusMeta(status) {
  return TRIP_STATUS_META[status] || TRIP_STATUS_META.GREEN;
}

export function getModeDisplay(mode) {
  const key = String(mode || "").toLowerCase();
  return MODE_DISPLAY[key] || { label: "Stop", badgeClass: "bg-pill text-muted" };
}

export function formatIstTimestamp(isoString) {
  if (!isoString) return "--";
  try {
    return IST_TIME_FORMATTER.format(new Date(isoString));
  } catch {
    return isoString;
  }
}

export function formatBufferLabel(minutes) {
  if (minutes === null || minutes === undefined || Number.isNaN(Number(minutes))) {
    return "";
  }
  const value = Number(minutes);
  if (value < 0) return `${Math.abs(value)} mins short`;
  if (value === 0) return "0 mins cushion";
  return `+${value} mins cushion`;
}