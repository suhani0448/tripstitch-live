import { useEffect, useMemo, useState } from "react";
import {
  Compass,
  Loader2,
  Plus,
  RefreshCw,
  Search,
  ShieldCheck,
  Sparkles,
  Trash2,
  X,
} from "lucide-react";
import { getStatusMeta } from "../lib/travelDisplay";

export default function TripSidebar({
  trips,
  selectedTripId,
  onSelectTrip,
  onCreateTrip,
  onDeleteTrip,
  onSeedDemo,
  onRefresh,
  loadingTrips,
  seedingDemo,
  deletingTripId,
  onCloseMobile,
}) {
  const [newTitle, setNewTitle] = useState("");
  const [searchQuery, setSearchQuery] = useState("");
  const [creating, setCreating] = useState(false);
  const [confirmDeleteId, setConfirmDeleteId] = useState(null);

  // Clear inline confirmation if the targeted trip is already gone
  useEffect(() => {
    if (confirmDeleteId && !trips.some((t) => t.id === confirmDeleteId)) {
      setConfirmDeleteId(null);
    }
  }, [trips, confirmDeleteId]);

  const filteredTrips = useMemo(() => {
    const query = searchQuery.trim().toLowerCase();
    if (!query) return trips;
    return trips.filter((trip) =>
      String(trip.title || "").toLowerCase().includes(query)
    );
  }, [trips, searchQuery]);

  async function handleCreate(event) {
    event.preventDefault();
    const cleaned = newTitle.trim();
    if (!cleaned) return;
    setCreating(true);
    try {
      await onCreateTrip(cleaned);
      setNewTitle("");
      if (onCloseMobile) onCloseMobile();
    } finally {
      setCreating(false);
    }
  }

  async function handleConfirmDelete(tripId) {
    if (!onDeleteTrip) return;
    await onDeleteTrip(tripId);
    setConfirmDeleteId(null);
  }

  return (
    <aside className="flex h-full w-full flex-col border-b border-line bg-surface lg:w-72 lg:shrink-0 lg:border-b-0 lg:border-r">
      {/* Mobile Drawer Header */}
      {onCloseMobile && (
        <div className="flex items-center justify-between border-b border-line px-4 py-3 lg:hidden">
          <span className="text-xs font-bold uppercase tracking-wider text-muted">
            My Trips
          </span>
          <button
            type="button"
            onClick={onCloseMobile}
            aria-label="Close trips menu"
            className="rounded-lg p-1 text-muted transition hover:bg-pill hover:text-ink"
          >
            <X className="h-4 w-4" />
          </button>
        </div>
      )}

      {/* Create Trip & Try Sample Trip */}
      <div className="space-y-3 border-b border-line p-4">
        <form onSubmit={handleCreate} className="flex gap-2">
          <input
            type="text"
            value={newTitle}
            onChange={(e) => setNewTitle(e.target.value)}
            placeholder="Name a new trip..."
            maxLength={120}
            className="min-w-0 flex-1 rounded-xl border border-line bg-canvas px-3 py-2 text-xs text-ink placeholder-muted/75 focus:border-brand focus:bg-surface focus:outline-none"
          />
          <button
            type="submit"
            disabled={creating || !newTitle.trim()}
            className="inline-flex items-center gap-1 rounded-xl bg-brand px-3 py-2 text-xs font-semibold text-white shadow-xs transition hover:bg-brand-hover disabled:opacity-50"
          >
            {creating ? (
              <Loader2 className="h-3.5 w-3.5 animate-spin" />
            ) : (
              <Plus className="h-3.5 w-3.5" />
            )}
            Create
          </button>
        </form>

        <button
          type="button"
          onClick={() => {
            onSeedDemo();
            if (onCloseMobile) onCloseMobile();
          }}
          disabled={seedingDemo}
          className="flex w-full items-center justify-center gap-2 rounded-xl border border-coral/35 bg-coral/10 px-3.5 py-2 text-xs font-semibold text-coral transition hover:bg-coral/15 disabled:opacity-60"
        >
          {seedingDemo ? (
            <Loader2 className="h-3.5 w-3.5 animate-spin" />
          ) : (
            <Sparkles className="h-3.5 w-3.5" />
          )}
          Try a Sample Trip
        </button>
      </div>

      {/* Trip Count + Search */}
      <div className="space-y-2.5 px-4 py-3">
        <div className="flex items-center justify-between">
          <span className="text-[11px] font-bold uppercase tracking-wider text-muted">
            Your Trips ({trips.length})
          </span>
          <button
            type="button"
            onClick={onRefresh}
            disabled={loadingTrips}
            title="Refresh trips"
            aria-label="Refresh trips"
            className="rounded-lg p-1 text-muted transition hover:bg-pill hover:text-ink"
          >
            <RefreshCw className={`h-3.5 w-3.5 ${loadingTrips ? "animate-spin" : ""}`} />
          </button>
        </div>

        {trips.length > 3 && (
          <div className="relative">
            <Search className="pointer-events-none absolute left-2.5 top-2 h-3.5 w-3.5 text-muted" />
            <input
              type="text"
              value={searchQuery}
              onChange={(e) => setSearchQuery(e.target.value)}
              placeholder="Find a trip..."
              className="w-full rounded-lg border border-line bg-canvas py-1.5 pl-8 pr-2.5 text-xs text-ink placeholder-muted/75 focus:border-brand focus:bg-surface focus:outline-none"
            />
          </div>
        )}
      </div>

      {/* Trip List */}
      <div className="flex-1 space-y-2 overflow-y-auto px-3 pb-4">
        {filteredTrips.length === 0 ? (
          <div className="rounded-2xl border border-dashed border-line bg-canvas/70 p-5 text-center text-xs text-muted">
            <Compass className="mx-auto mb-2 h-6 w-6 text-brand/70" />
            {trips.length === 0 ? (
              <>
                No trips yet. Click <strong>Try a Sample Trip</strong> above or create a new trip
                to add your first ticket.
              </>
            ) : (
              "No trips match your search."
            )}
          </div>
        ) : (
          filteredTrips.map((trip) => {
            const isSelected = trip.id === selectedTripId;
            const isConfirming = confirmDeleteId === trip.id;
            const isDeletingThis = deletingTripId === trip.id;
            const statusMeta = getStatusMeta(trip.overall_status);

            return (
              <div
                key={trip.id}
                className={`rounded-2xl border p-3 transition ${
                  isSelected
                    ? "border-brand/60 bg-brand/10 shadow-xs"
                    : "border-line bg-canvas/60 hover:border-brand/35 hover:bg-surface"
                }`}
              >
                <div className="flex items-start gap-2">
                  {/* Clickable Trip Selector Area */}
                  <button
                    type="button"
                    disabled={isDeletingThis}
                    onClick={() => {
                      setConfirmDeleteId(null);
                      onSelectTrip(trip.id);
                      if (onCloseMobile) onCloseMobile();
                    }}
                    className="min-w-0 flex-1 text-left"
                  >
                    <div className="flex items-start justify-between gap-2">
                      <span className="line-clamp-2 text-sm font-semibold text-ink">
                        {trip.title}
                      </span>
                      <span
                        className={`inline-flex shrink-0 items-center gap-1 rounded-full border px-2 py-0.5 text-[10px] font-bold ${statusMeta.badgeClass}`}
                      >
                        <span className={`h-1.5 w-1.5 rounded-full ${statusMeta.dotClass}`} />
                        {statusMeta.shortLabel}
                      </span>
                    </div>
                    <p className="mt-1.5 font-mono text-[10px] text-muted">
                      Added {new Date(trip.created_at).toLocaleDateString()}
                    </p>
                  </button>

                  {/* Remove / Delete Trigger */}
                  {onDeleteTrip && (
                    <button
                      type="button"
                      disabled={Boolean(deletingTripId)}
                      onClick={() =>
                        setConfirmDeleteId((prev) => (prev === trip.id ? null : trip.id))
                      }
                      title="Delete trip"
                      aria-label={`Delete trip ${trip.title}`}
                      className={`mt-0.5 shrink-0 rounded-lg p-1.5 transition disabled:opacity-50 ${
                        isConfirming
                          ? "bg-missed-tint text-missed"
                          : "text-muted hover:bg-missed-tint/70 hover:text-missed"
                      }`}
                    >
                      <Trash2 className="h-3.5 w-3.5" />
                    </button>
                  )}
                </div>

                {/* Inline Accidental-Click Guard */}
                {isConfirming && (
                  <div className="mt-2.5 flex items-center justify-between gap-2 rounded-xl border border-missed/35 bg-missed-tint/60 px-2.5 py-2 text-[11px]">
                    <span className="font-semibold text-missed">Remove this trip?</span>
                    <div className="flex items-center gap-1.5">
                      <button
                        type="button"
                        disabled={isDeletingThis}
                        onClick={() => setConfirmDeleteId(null)}
                        className="rounded-lg border border-line bg-surface px-2 py-1 font-semibold text-ink transition hover:bg-pill disabled:opacity-50"
                      >
                        Cancel
                      </button>
                      <button
                        type="button"
                        disabled={isDeletingThis}
                        onClick={() => handleConfirmDelete(trip.id)}
                        className="inline-flex items-center gap-1 rounded-lg bg-missed px-2.5 py-1 font-bold text-white transition hover:opacity-90 disabled:opacity-60"
                      >
                        {isDeletingThis && <Loader2 className="h-3 w-3 animate-spin" />}
                        Delete
                      </button>
                    </div>
                  </div>
                )}
              </div>
            );
          })
        )}
      </div>

      {/* Privacy Promise Footer */}
      <div className="border-t border-line px-4 py-3 text-[11px] text-muted">
        <span className="inline-flex items-center gap-1.5 font-semibold text-brand">
          <ShieldCheck className="h-3.5 w-3.5" />
          Booking Numbers Never Stored
        </span>
      </div>
    </aside>
  );
}