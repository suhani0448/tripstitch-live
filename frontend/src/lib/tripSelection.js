const STORAGE_PREFIX = "tripstitch:selectedTrip:";
const QUERY_PARAM = "trip";
const VIEW_PARAM = "view";
const BACKUP_PLAN_VIEW = "backup-plan";

function storageKey(userId) {
  return `${STORAGE_PREFIX}${userId}`;
}

export function readTripIdFromUrl() {
  try {
    const params = new URLSearchParams(window.location.search);
    const value = params.get(QUERY_PARAM);
    return value ? value.trim() : null;
  } catch {
    return null;
  }
}

export function readWorkspaceViewFromUrl() {
  try {
    const params = new URLSearchParams(window.location.search);
    return params.get(VIEW_PARAM) === BACKUP_PLAN_VIEW
      ? BACKUP_PLAN_VIEW
      : "timeline";
  } catch {
    return "timeline";
  }
}

export function syncTripIdToUrl(tripId) {
  try {
    const url = new URL(window.location.href);
    if (tripId) {
      url.searchParams.set(QUERY_PARAM, tripId);
    } else {
      url.searchParams.delete(QUERY_PARAM);
    }
    const nextUrl = `${url.pathname}${url.search}${url.hash}`;
    const currentUrl = `${window.location.pathname}${window.location.search}${window.location.hash}`;
    if (nextUrl !== currentUrl) {
      window.history.replaceState(null, "", nextUrl);
    }
  } catch {
    // Ignore history API errors in restricted environments
  }
}

export function syncWorkspaceViewToUrl(view) {
  try {
    const url = new URL(window.location.href);
    if (view === BACKUP_PLAN_VIEW) {
      url.searchParams.set(VIEW_PARAM, BACKUP_PLAN_VIEW);
    } else {
      url.searchParams.delete(VIEW_PARAM);
    }
    const nextUrl = `${url.pathname}${url.search}${url.hash}`;
    const currentUrl = `${window.location.pathname}${window.location.search}${window.location.hash}`;
    if (nextUrl !== currentUrl) {
      window.history.replaceState(null, "", nextUrl);
    }
  } catch {
    // Ignore history API errors in restricted environments
  }
}

export function readStoredTripId(userId) {
  if (!userId) return null;
  try {
    const value = window.localStorage.getItem(storageKey(userId));
    return value ? value.trim() : null;
  } catch {
    return null;
  }
}

export function writeStoredTripId(userId, tripId) {
  if (!userId) return;
  try {
    if (tripId) {
      window.localStorage.setItem(storageKey(userId), tripId);
    } else {
      window.localStorage.removeItem(storageKey(userId));
    }
  } catch {
    // Ignore storage quota or private-mode errors
  }
}

export function persistSelectedTrip(userId, tripId) {
  writeStoredTripId(userId, tripId);
  syncTripIdToUrl(tripId);
}

export function resolveSelectedTripId({
  trips,
  preferredTripId = null,
  currentTripId = null,
  userId = null,
}) {
  if (!Array.isArray(trips) || trips.length === 0) {
    return null;
  }
  const hasTrip = (id) => Boolean(id) && trips.some((t) => t.id === id);

  if (hasTrip(preferredTripId)) return preferredTripId;
  if (hasTrip(currentTripId)) return currentTripId;

  const urlTripId = readTripIdFromUrl();
  if (hasTrip(urlTripId)) return urlTripId;

  const storedTripId = readStoredTripId(userId);
  if (hasTrip(storedTripId)) return storedTripId;

  return trips[0].id;
}