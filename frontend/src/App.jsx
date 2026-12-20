import { useEffect, useState } from "react";
import { Bell, Loader2, LogOut, ShieldCheck, Upload } from "lucide-react";
import AuthScreen from "./components/AuthScreen";
import RecoveryPlanPanel from "./components/RecoveryPlanPanel";
import SimulatorBar from "./components/SimulatorBar";
import TicketUploadModal from "./components/TicketUploadModal";
import TripSidebar from "./components/TripSidebar";
import TripTimeline from "./components/TripTimeline";
import { api } from "./lib/api";
import { supabase } from "./lib/supabase";

const OVERALL_BADGE = {
  GREEN: "border-emerald-500/40 bg-emerald-500/15 text-emerald-300",
  YELLOW: "border-amber-500/40 bg-amber-500/15 text-amber-300",
  RED: "border-rose-500/50 bg-rose-500/15 text-rose-300",
};

export default function App() {
  const [session, setSession] = useState(null);
  const [authReady, setAuthReady] = useState(false);

  const [trips, setTrips] = useState([]);
  const [selectedTripId, setSelectedTripId] = useState(null);
  const [activeTrip, setActiveTrip] = useState(null);
  const [alerts, setAlerts] = useState([]);
  const [showAlerts, setShowAlerts] = useState(false);

  const [loadingTrips, setLoadingTrips] = useState(false);
  const [loadingDetail, setLoadingDetail] = useState(false);
  const [seedingDemo, setSeedingDemo] = useState(false);
  const [showUploadModal, setShowUploadModal] = useState(false);
  const [bannerError, setBannerError] = useState("");

  useEffect(() => {
    supabase.auth.getSession().then(({ data }) => {
      setSession(data.session ?? null);
      setAuthReady(true);
    });

    const {
      data: { subscription },
    } = supabase.auth.onAuthStateChange((_event, nextSession) => {
      setSession(nextSession ?? null);
    });

    return () => subscription.unsubscribe();
  }, []);

  async function refreshAlerts() {
    try {
      const res = await api.getAlerts(10);
      setAlerts(res.alerts || []);
    } catch {
      // Keep UI responsive even if alert feed temporarily fails
    }
  }

  async function refreshTripList(preferredTripId = null) {
    setLoadingTrips(true);
    setBannerError("");
    try {
      const list = await api.listTrips();
      setTrips(list);

      const nextId =
        preferredTripId ||
        (selectedTripId && list.some((t) => t.id === selectedTripId)
          ? selectedTripId
          : list[0]?.id || null);

      setSelectedTripId(nextId);
      if (nextId) {
        await loadTripDetail(nextId);
      } else {
        setActiveTrip(null);
      }
      await refreshAlerts();
    } catch (err) {
      setBannerError(
        err.message || "Could not load trips. Make sure FastAPI is running on port 8000."
      );
    } finally {
      setLoadingTrips(false);
    }
  }

  async function loadTripDetail(tripId) {
    if (!tripId) return;
    setLoadingDetail(true);
    setBannerError("");
    try {
      const detail = await api.getTrip(tripId);
      setActiveTrip(detail);
    } catch (err) {
      setBannerError(err.message || "Could not load trip details.");
    } finally {
      setLoadingDetail(false);
    }
  }

  useEffect(() => {
    if (session) {
      refreshTripList();
    } else {
      setTrips([]);
      setSelectedTripId(null);
      setActiveTrip(null);
      setAlerts([]);
    }
  }, [session]);

  async function handleSelectTrip(tripId) {
    setSelectedTripId(tripId);
    await loadTripDetail(tripId);
  }

  async function handleCreateTrip(title) {
    setBannerError("");
    try {
      const created = await api.createTrip(title);
      await refreshTripList(created.id);
    } catch (err) {
      setBannerError(err.message || "Could not create trip.");
    }
  }

  async function handleSeedDemo() {
    setSeedingDemo(true);
    setBannerError("");
    try {
      const seeded = await api.seedDemoTrip();
      await refreshTripList(seeded.id);
    } catch (err) {
      setBannerError(err.message || "Could not seed demo trip.");
    } finally {
      setSeedingDemo(false);
    }
  }

  async function handleTripUpdatedFromSimulator(updatedTrip) {
    setActiveTrip(updatedTrip);
    setTrips((prev) =>
      prev.map((t) =>
        t.id === updatedTrip.id
          ? { ...t, overall_status: updatedTrip.overall_status }
          : t
      )
    );
    await refreshAlerts();
  }

  async function handleRecoveryPlanChanged(nextPlan) {
    setActiveTrip((prev) =>
      prev ? { ...prev, active_recovery_plan: nextPlan } : prev
    );
  }

  async function handleSignOut() {
    await supabase.auth.signOut();
  }

  if (!authReady) {
    return (
      <div className="min-h-screen flex items-center justify-center bg-slate-950 text-slate-400">
        <Loader2 className="h-6 w-6 animate-spin text-emerald-400" />
      </div>
    );
  }

  if (!session) {
    return <AuthScreen />;
  }

  const overallBadge =
    OVERALL_BADGE[activeTrip?.overall_status] || OVERALL_BADGE.GREEN;

  return (
    <div className="min-h-screen flex flex-col bg-slate-950 text-slate-100">
      {/* Top Bar */}
      <header className="relative flex items-center justify-between border-b border-slate-800 bg-slate-900/90 px-5 py-3.5">
        <div className="flex items-center gap-2.5">
          <div className="flex h-9 w-9 items-center justify-center rounded-xl bg-emerald-500/15 text-emerald-400">
            <ShieldCheck className="h-5 w-5" />
          </div>
          <div>
            <span className="text-base font-bold text-white">TripStitch Live</span>
            <span className="ml-2 hidden rounded-full border border-emerald-500/30 bg-emerald-500/10 px-2 py-0.5 text-[10px] font-semibold text-emerald-300 sm:inline">
              ZERO-PNR MODE
            </span>
          </div>
        </div>

        <div className="flex items-center gap-3">
          {/* Deduplicated Alerts Popover Button */}
          <div className="relative">
            <button
              type="button"
              onClick={() => setShowAlerts((prev) => !prev)}
              className="relative flex items-center gap-1.5 rounded-xl border border-slate-700 bg-slate-800/80 px-3 py-1.5 text-xs font-medium text-slate-200 transition hover:bg-slate-700"
            >
              <Bell className="h-3.5 w-3.5 text-amber-300" />
              Alerts
              {alerts.length > 0 && (
                <span className="rounded-full bg-rose-500 px-1.5 py-0.2 text-[10px] font-bold text-white">
                  {alerts.length}
                </span>
              )}
            </button>

            {showAlerts && (
              <div className="absolute right-0 top-11 z-40 w-80 rounded-2xl border border-slate-800 bg-slate-900 p-4 shadow-2xl">
                <div className="mb-2.5 flex items-center justify-between">
                  <span className="text-xs font-bold uppercase tracking-wider text-slate-400">
                    Redis Alert Feed ({alerts.length})
                  </span>
                  <button
                    type="button"
                    onClick={() => setShowAlerts(false)}
                    className="text-xs text-slate-400 hover:text-white"
                  >
                    Close
                  </button>
                </div>
                {alerts.length === 0 ? (
                  <p className="text-xs text-slate-500">
                    No disruption alerts yet. Inject a delay to test edge-triggered alerts.
                  </p>
                ) : (
                  <div className="max-h-72 space-y-2 overflow-y-auto">
                    {alerts.map((a, idx) => (
                      <div
                        key={`${a.created_at_utc}-${idx}`}
                        className="rounded-xl border border-slate-800 bg-slate-950/80 p-2.5 text-xs"
                      >
                        <div className="flex items-center justify-between">
                          <span className="font-bold text-rose-300">
                            {a.previous_status} → {a.new_status}
                          </span>
                          <span className="text-[10px] text-slate-500">
                            {a.trigger_source}
                          </span>
                        </div>
                        <p className="mt-1 text-slate-300">{a.impact_summary}</p>
                      </div>
                    ))}
                  </div>
                )}
              </div>
            )}
          </div>

          <span className="hidden text-xs text-slate-400 sm:inline">
            {session.user.email}
          </span>
          <button
            type="button"
            onClick={handleSignOut}
            className="flex items-center gap-1.5 rounded-xl border border-slate-700 bg-slate-800/80 px-3 py-1.5 text-xs font-medium text-slate-200 transition hover:bg-slate-700"
          >
            <LogOut className="h-3.5 w-3.5" />
            Sign Out
          </button>
        </div>
      </header>

      {/* Main Split Layout */}
      <div className="flex flex-1 flex-col lg:flex-row">
        <TripSidebar
          trips={trips}
          selectedTripId={selectedTripId}
          onSelectTrip={handleSelectTrip}
          onCreateTrip={handleCreateTrip}
          onSeedDemo={handleSeedDemo}
          onRefresh={() => refreshTripList(selectedTripId)}
          loadingTrips={loadingTrips}
          seedingDemo={seedingDemo}
        />

        <main className="flex-1 overflow-y-auto p-6">
          {bannerError && (
            <div className="mb-4 rounded-xl border border-rose-500/40 bg-rose-500/10 px-4 py-3 text-xs text-rose-300">
              {bannerError}
            </div>
          )}

          {loadingDetail ? (
            <div className="flex h-64 items-center justify-center">
              <Loader2 className="h-6 w-6 animate-spin text-emerald-400" />
            </div>
          ) : !activeTrip ? (
            <div className="mx-auto mt-16 max-w-md rounded-2xl border border-dashed border-slate-800 bg-slate-900/40 p-8 text-center">
              <h2 className="text-lg font-semibold text-white">Select or Create a Trip</h2>
              <p className="mt-2 text-sm text-slate-400">
                Click <strong>Load Demo Trip</strong> in the sidebar to inspect a stitched 3-leg
                itinerary immediately, or create a blank trip and upload a ticket PDF.
              </p>
            </div>
          ) : (
            <div className="mx-auto max-w-5xl space-y-6">
              {/* Active Trip Header */}
              <div className="flex flex-wrap items-center justify-between gap-4 rounded-2xl border border-slate-800 bg-slate-900/75 p-5">
                <div>
                  <div className="flex flex-wrap items-center gap-2.5">
                    <h2 className="text-xl font-bold text-white">{activeTrip.title}</h2>
                    <span
                      className={`rounded-full border px-2.5 py-0.5 text-xs font-bold ${overallBadge}`}
                    >
                      {activeTrip.overall_status}
                    </span>
                  </div>
                  <p className="mt-1 text-xs text-slate-400">
                    {activeTrip.evaluation?.impact_summary || "Ready for monitoring."}
                  </p>
                </div>

                <button
                  type="button"
                  onClick={() => setShowUploadModal(true)}
                  className="flex items-center gap-2 rounded-xl bg-emerald-500 px-4 py-2 text-sm font-semibold text-slate-950 transition hover:bg-emerald-400"
                >
                  <Upload className="h-4 w-4" />
                  Add Ticket PDF / Text
                </button>
              </div>

              {/* One-Click Delay Simulator */}
              <SimulatorBar
                trip={activeTrip}
                onTripUpdated={handleTripUpdatedFromSimulator}
              />

              {/* AI Recovery Plan Panel (Visible on RED or active plan) */}
              <RecoveryPlanPanel
                trip={activeTrip}
                onPlanChanged={handleRecoveryPlanChanged}
              />

              {/* Live Weather + Stitched Domino Timeline */}
              <TripTimeline trip={activeTrip} />
            </div>
          )}
        </main>
      </div>

      {showUploadModal && activeTrip && (
        <TicketUploadModal
          tripId={activeTrip.id}
          tripTitle={activeTrip.title}
          onClose={() => setShowUploadModal(false)}
          onConfirmed={() => refreshTripList(activeTrip.id)}
        />
      )}
    </div>
  );
}