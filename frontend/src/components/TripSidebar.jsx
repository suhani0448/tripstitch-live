import { useState } from "react";
import { Compass, Loader2, Plus, RefreshCw, Sparkles } from "lucide-react";

const STATUS_BADGE_STYLES = {
  GREEN: "bg-emerald-500/15 text-emerald-300 border-emerald-500/30",
  YELLOW: "bg-amber-500/15 text-amber-300 border-amber-500/30",
  RED: "bg-rose-500/15 text-rose-300 border-rose-500/30",
};

export default function TripSidebar({
  trips,
  selectedTripId,
  onSelectTrip,
  onCreateTrip,
  onSeedDemo,
  onRefresh,
  loadingTrips,
  seedingDemo,
}) {
  const [newTitle, setNewTitle] = useState("");
  const [creating, setCreating] = useState(false);

  async function handleCreate(event) {
    event.preventDefault();
    const cleaned = newTitle.trim();
    if (!cleaned) return;
    setCreating(true);
    try {
      await onCreateTrip(cleaned);
      setNewTitle("");
    } finally {
      setCreating(false);
    }
  }

  return (
    <aside className="flex w-full flex-col border-b border-slate-800 bg-slate-900/60 lg:w-80 lg:shrink-0 lg:border-b-0 lg:border-r">
      <div className="space-y-3 border-b border-slate-800 p-4">
        <button
          type="button"
          onClick={onSeedDemo}
          disabled={seedingDemo}
          className="flex w-full items-center justify-center gap-2 rounded-xl bg-emerald-500 px-3.5 py-2.5 text-sm font-semibold text-slate-950 shadow-sm transition hover:bg-emerald-400 disabled:opacity-60"
        >
          {seedingDemo ? (
            <Loader2 className="h-4 w-4 animate-spin" />
          ) : (
            <Sparkles className="h-4 w-4" />
          )}
          Load Demo Trip (JP → DEL → COK)
        </button>

        <form onSubmit={handleCreate} className="flex gap-2">
          <input
            type="text"
            value={newTitle}
            onChange={(e) => setNewTitle(e.target.value)}
            placeholder="New trip title..."
            maxLength={120}
            className="min-w-0 flex-1 rounded-xl border border-slate-700 bg-slate-950 px-3 py-2 text-xs text-white placeholder-slate-500 focus:border-emerald-500 focus:outline-none"
          />
          <button
            type="submit"
            disabled={creating || !newTitle.trim()}
            className="flex items-center gap-1 rounded-xl border border-slate-700 bg-slate-800 px-3 py-2 text-xs font-medium text-slate-200 transition hover:bg-slate-700 disabled:opacity-50"
          >
            {creating ? (
              <Loader2 className="h-3.5 w-3.5 animate-spin" />
            ) : (
              <Plus className="h-3.5 w-3.5" />
            )}
            Add
          </button>
        </form>
      </div>

      <div className="flex items-center justify-between px-4 py-3">
        <span className="text-xs font-semibold uppercase tracking-wider text-slate-400">
          Your Trips ({trips.length})
        </span>
        <button
          type="button"
          onClick={onRefresh}
          disabled={loadingTrips}
          title="Refresh trips"
          className="rounded-lg p-1 text-slate-400 transition hover:bg-slate-800 hover:text-white"
        >
          <RefreshCw className={`h-3.5 w-3.5 ${loadingTrips ? "animate-spin" : ""}`} />
        </button>
      </div>

      <div className="flex-1 space-y-2 overflow-y-auto px-3 pb-4">
        {trips.length === 0 ? (
          <div className="rounded-xl border border-dashed border-slate-800 p-5 text-center text-xs text-slate-400">
            <Compass className="mx-auto mb-2 h-6 w-6 text-slate-600" />
            No trips yet. Click <strong>Load Demo Trip</strong> above or create a blank trip to
            upload your ticket PDFs.
          </div>
        ) : (
          trips.map((trip) => {
            const isSelected = trip.id === selectedTripId;
            const badgeStyle =
              STATUS_BADGE_STYLES[trip.overall_status] || STATUS_BADGE_STYLES.GREEN;

            return (
              <button
                key={trip.id}
                type="button"
                onClick={() => onSelectTrip(trip.id)}
                className={`w-full rounded-xl border p-3 text-left transition ${
                  isSelected
                    ? "border-emerald-500/60 bg-emerald-500/10"
                    : "border-slate-800 bg-slate-950/60 hover:border-slate-700 hover:bg-slate-900"
                }`}
              >
                <div className="flex items-start justify-between gap-2">
                  <span className="line-clamp-2 text-sm font-medium text-white">
                    {trip.title}
                  </span>
                  <span
                    className={`shrink-0 rounded-full border px-2 py-0.5 text-[10px] font-bold ${badgeStyle}`}
                  >
                    {trip.overall_status || "GREEN"}
                  </span>
                </div>
                <p className="mt-1 text-[11px] text-slate-500">
                  Created {new Date(trip.created_at).toLocaleDateString()}
                </p>
              </button>
            );
          })
        )}
      </div>
    </aside>
  );
}