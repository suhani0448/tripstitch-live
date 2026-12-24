import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import {
  AlertTriangle,
  ArrowRight,
  Bell,
  CheckCircle2,
  Compass,
  Flame,
  Loader2,
  LogOut,
  Menu,
  ShieldCheck,
  Sparkles,
  Trash2,
  Upload,
  X,
} from "lucide-react";
import AuthScreen from "./components/AuthScreen";
import { extractAuthUrlError } from "./lib/authHelpers";
import BackupPlanPage from "./components/BackupPlanPage";
import { ThemeToggle, TripStitchMark } from "./components/BrandMark";
import LandingPage from "./components/landing/LandingPage";
import SimulatorBar from "./components/SimulatorBar";
import TicketUploadModal from "./components/TicketUploadModal";
import TripSidebar from "./components/TripSidebar";
import TripTimeline from "./components/TripTimeline";
import { api } from "./lib/api";
import { supabase } from "./lib/supabase";
import { formatIstTimestamp, getStatusMeta } from "./lib/travelDisplay";
import {
  persistSelectedTrip,
  readTripIdFromUrl,
  readWorkspaceViewFromUrl,
  resolveSelectedTripId,
  syncTripIdToUrl,
  syncWorkspaceViewToUrl,
} from "./lib/tripSelection";

function getTripDisruptionKey(trip) {
  if (!trip?.id) return "";
  const delaySignature = (trip.legs || [])
    .map((leg) => `${leg.id}:${Number(leg.delay_minutes || 0)}`)
    .join(",");
  return `${trip.id}|${trip.overall_status || ""}|${delaySignature}`;
}

export default function App() {
  const [session, setSession] = useState(null);
  const [authReady, setAuthReady] = useState(false);

  // Public visitor view ("landing" | "auth")
  const [publicView, setPublicView] = useState("landing");
  const [authIntent, setAuthIntent] = useState({ mode: "signin", message: "" });
  const [isPasswordRecovery, setIsPasswordRecovery] = useState(() => {
    try {
      return window.location.hash.includes("type=recovery");
    } catch {
      return false;
    }
  });
  const [authUrlError, setAuthUrlError] = useState("");

  // Signed-in workspace state
  const [trips, setTrips] = useState([]);
  const [selectedTripId, setSelectedTripId] = useState(null);
  const [activeTrip, setActiveTrip] = useState(null);
  const [workspaceView, setWorkspaceView] = useState(() =>
    readWorkspaceViewFromUrl()
  ); // "timeline" | "backup-plan"
  const [alerts, setAlerts] = useState([]);
  const [alertScope, setAlertScope] = useState("current"); // "current" | "all"

  const [showAlerts, setShowAlerts] = useState(false);
  const [showDelayTester, setShowDelayTester] = useState(false);
  const [mobileSidebarOpen, setMobileSidebarOpen] = useState(false);
  const [showUploadModal, setShowUploadModal] = useState(false);

  const [clearingAlerts, setClearingAlerts] = useState(false);
  const [loadingTrips, setLoadingTrips] = useState(false);
  const [loadingDetail, setLoadingDetail] = useState(false);
  const [seedingDemo, setSeedingDemo] = useState(false);
  const [deletingTripId, setDeletingTripId] = useState("");

  // Per-trip scoped async states so an action on Trip A never affects Trip B
  const [generatingTripId, setGeneratingTripId] = useState("");
  const [resolvingTripId, setResolvingTripId] = useState("");
  const [resettingTripId, setResettingTripId] = useState("");
  const [applyingTarget, setApplyingTarget] = useState({ tripId: "", optionId: "" });

  const [bannerError, setBannerError] = useState("");
  const [planErrorByTrip, setPlanErrorByTrip] = useState({});
  const [noticeByTrip, setNoticeByTrip] = useState({});
  const [resolvedDisruptionByTrip, setResolvedDisruptionByTrip] = useState({});

  // Refs for strict async isolation against rapid trip switching
  const activeTripIdRef = useRef(null);
  const detailRequestSeqRef = useRef(0);

  const currentUserId = session?.user?.id || null;

  useEffect(() => {
    const callbackErr = extractAuthUrlError();
    if (callbackErr) {
      setAuthUrlError(callbackErr);
      setAuthIntent({ mode: "signin", message: "" });
      setPublicView("auth");
    }
  }, []);

  useEffect(() => {
    supabase.auth.getSession().then(({ data }) => {
      setSession(data.session ?? null);
      setAuthReady(true);
    });

    const {
      data: { subscription },
    } = supabase.auth.onAuthStateChange((event, nextSession) => {
      setSession(nextSession ?? null);
      if (event === "PASSWORD_RECOVERY") {
        setIsPasswordRecovery(true);
      } else if (event === "SIGNED_OUT") {
        setIsPasswordRecovery(false);
      }
    });

    return () => subscription.unsubscribe();
  }, []);

  const handleOpenAuth = useCallback((mode = "signin", message = "") => {
    setAuthIntent({ mode, message });
    setPublicView("auth");
    window.scrollTo({ top: 0, behavior: "smooth" });
  }, []);

  const handleBackToHome = useCallback(() => {
    setPublicView("landing");
    window.scrollTo({ top: 0, behavior: "smooth" });
  }, []);

  const setTripError = useCallback((tripId, message) => {
    if (!tripId) return;
    setPlanErrorByTrip((prev) => ({ ...prev, [tripId]: message }));
  }, []);

  const setTripNotice = useCallback((tripId, message) => {
    if (!tripId) return;
    setNoticeByTrip((prev) => ({ ...prev, [tripId]: message }));
  }, []);

  const refreshAlerts = useCallback(async () => {
    try {
      const res = await api.getAlerts(30);
      setAlerts(res.alerts || []);
    } catch {
      // Keep UI responsive even if alert feed temporarily fails
    }
  }, []);

  const handleClearAlerts = useCallback(async () => {
    const targetTripId = alertScope === "current" ? selectedTripId : null;
    setClearingAlerts(true);
    try {
      await api.clearAlerts(targetTripId);
      setAlerts((prev) =>
        targetTripId ? prev.filter((a) => a.trip_id !== targetTripId) : []
      );
    } catch {
      // Keep popover responsive on transient network errors
    } finally {
      setClearingAlerts(false);
    }
  }, [alertScope, selectedTripId]);

  const loadTripDetail = useCallback(async (tripId) => {
    if (!tripId) {
      setActiveTrip(null);
      setLoadingDetail(false);
      return;
    }

    const requestSeq = ++detailRequestSeqRef.current;
    setLoadingDetail(true);
    setBannerError("");
    try {
      const detail = await api.getTrip(tripId);
      if (
        detailRequestSeqRef.current === requestSeq &&
        activeTripIdRef.current === tripId
      ) {
        setActiveTrip(detail);
      }
    } catch (err) {
      if (
        detailRequestSeqRef.current === requestSeq &&
        activeTripIdRef.current === tripId
      ) {
        setBannerError(err.message || "Could not load your trip details.");
      }
    } finally {
      if (
        detailRequestSeqRef.current === requestSeq &&
        activeTripIdRef.current === tripId
      ) {
        setLoadingDetail(false);
      }
    }
  }, []);

  const refreshTripList = useCallback(
    async (preferredTripId = null) => {
      setLoadingTrips(true);
      setBannerError("");
      try {
        const list = await api.listTrips();
        setTrips(list);

        const urlTripId = readTripIdFromUrl();
        const nextId = resolveSelectedTripId({
          trips: list,
          preferredTripId,
          currentTripId: activeTripIdRef.current,
          userId: currentUserId,
        });

        activeTripIdRef.current = nextId;
        setSelectedTripId(nextId);
        persistSelectedTrip(currentUserId, nextId);

        // If the requested URL trip no longer exists (or 0 trips remain), don't carry backup-plan onto another trip
        if (!nextId || (urlTripId && nextId !== urlTripId)) {
          setWorkspaceView("timeline");
          syncWorkspaceViewToUrl("timeline");
        }

        if (nextId) {
          await loadTripDetail(nextId);
        } else {
          detailRequestSeqRef.current += 1;
          setActiveTrip(null);
          setLoadingDetail(false);
        }
        await refreshAlerts();
      } catch (err) {
        setBannerError(
          err.message || "Could not load trips. Make sure the backend server is running."
        );
      } finally {
        setLoadingTrips(false);
      }
    },
    [currentUserId, loadTripDetail, refreshAlerts]
  );

  useEffect(() => {
    if (!authReady) return;

    if (currentUserId) {
      refreshTripList();
    } else {
      activeTripIdRef.current = null;
      detailRequestSeqRef.current += 1;
      syncTripIdToUrl(null);
      syncWorkspaceViewToUrl("timeline");
      setTrips([]);
      setSelectedTripId(null);
      setActiveTrip(null);
      setWorkspaceView("timeline");
      setAlerts([]);
      setShowAlerts(false);
      setShowDelayTester(false);
      setMobileSidebarOpen(false);
      setShowUploadModal(false);
      setDeletingTripId("");
      setGeneratingTripId("");
      setResolvingTripId("");
      setResettingTripId("");
      setApplyingTarget({ tripId: "", optionId: "" });
      setPlanErrorByTrip({});
      setNoticeByTrip({});
      setResolvedDisruptionByTrip({});
    }
  }, [authReady, currentUserId, refreshTripList]);

  useEffect(() => {
    if (!authReady || !currentUserId) return;
    syncWorkspaceViewToUrl(workspaceView);
  }, [authReady, currentUserId, workspaceView]);

  const handleSelectTrip = useCallback(
    async (tripId) => {
      if (!tripId) return;
      activeTripIdRef.current = tripId;
      setSelectedTripId(tripId);
      persistSelectedTrip(currentUserId, tripId);
      setWorkspaceView("timeline");
      setShowUploadModal(false);
      setBannerError("");
      await loadTripDetail(tripId);
    },
    [currentUserId, loadTripDetail]
  );

  const handleCreateTrip = useCallback(
    async (title) => {
      setBannerError("");
      setWorkspaceView("timeline");
      try {
        const created = await api.createTrip(title);
        await refreshTripList(created.id);
      } catch (err) {
        setBannerError(err.message || "Could not create your trip.");
      }
    },
    [refreshTripList]
  );

  const handleSeedDemo = useCallback(async () => {
    setSeedingDemo(true);
    setBannerError("");
    setWorkspaceView("timeline");
    try {
      const seeded = await api.seedDemoTrip();
      await refreshTripList(seeded.id);
    } catch (err) {
      setBannerError(err.message || "Could not load the sample trip.");
    } finally {
      setSeedingDemo(false);
    }
  }, [refreshTripList]);

  const handleDeleteTrip = useCallback(
    async (tripId) => {
      if (!tripId) return;
      setDeletingTripId(tripId);
      setBannerError("");
      try {
        await api.deleteTrip(tripId);

        // Clean up any per-trip client state belonging strictly to the deleted trip
        setPlanErrorByTrip((prev) => {
          const next = { ...prev };
          delete next[tripId];
          return next;
        });
        setNoticeByTrip((prev) => {
          const next = { ...prev };
          delete next[tripId];
          return next;
        });
        setResolvedDisruptionByTrip((prev) => {
          const next = { ...prev };
          delete next[tripId];
          return next;
        });

        const remaining = trips.filter((t) => t.id !== tripId);
        setTrips(remaining);

        await refreshAlerts();

        // Only switch view if the user deleted the trip they were actively viewing
        if (activeTripIdRef.current === tripId) {
          const nextTripId = remaining[0]?.id || null;
          activeTripIdRef.current = nextTripId;
          setSelectedTripId(nextTripId);
          persistSelectedTrip(currentUserId, nextTripId);
          setWorkspaceView("timeline");
          setShowUploadModal(false);
          setShowDelayTester(false);

          if (nextTripId) {
            await loadTripDetail(nextTripId);
          } else {
            detailRequestSeqRef.current += 1;
            setActiveTrip(null);
            setLoadingDetail(false);
          }
        }
      } catch (err) {
        setBannerError(err.message || "Could not delete this trip.");
      } finally {
        setDeletingTripId("");
      }
    },
    [trips, currentUserId, loadTripDetail, refreshAlerts]
  );

  const handleTripUpdatedFromSimulator = useCallback(
    async (updatedTrip) => {
      if (!updatedTrip?.id) return;
      const targetId = updatedTrip.id;

      setTrips((prev) =>
        prev.map((t) =>
          t.id === targetId
            ? { ...t, overall_status: updatedTrip.overall_status }
            : t
        )
      );

      setResolvedDisruptionByTrip((prev) => {
        if (!prev[targetId]) return prev;
        const next = { ...prev };
        delete next[targetId];
        return next;
      });
      setTripNotice(targetId, "");

      if (activeTripIdRef.current === targetId) {
        setActiveTrip(updatedTrip);
      }

      await refreshAlerts();
    },
    [refreshAlerts, setTripNotice]
  );

  const handleTripUpdatedFromReport = useCallback(
    async (updatedTrip, meta = {}) => {
      if (!updatedTrip?.id) return;
      const targetId = updatedTrip.id;

      setTrips((prev) =>
        prev.map((t) =>
          t.id === targetId
            ? { ...t, overall_status: updatedTrip.overall_status }
            : t
        )
      );

      setResolvedDisruptionByTrip((prev) => {
        if (!prev[targetId]) return prev;
        const next = { ...prev };
        delete next[targetId];
        return next;
      });

      const svc = meta.leg?.service_number || "stop";
      const mins = Number(meta.delayMinutes || 0);
      setTripNotice(
        targetId,
        mins > 0
          ? `Updated ${svc}: reported +${mins}m delay (${meta.reason}). Connections recalculated.`
          : `Updated ${svc}: marked back on time. Connections recalculated.`
      );

      if (activeTripIdRef.current === targetId) {
        setActiveTrip(updatedTrip);
      }

      await refreshAlerts();
    },
    [refreshAlerts, setTripNotice]
  );

  const generateBackupPlanForTrip = useCallback(
    async (tripId) => {
      setGeneratingTripId(tripId);
      setTripError(tripId, "");
      try {
        const result = await api.triggerRecovery(tripId);
        if (activeTripIdRef.current === tripId) {
          setActiveTrip((prev) =>
            prev && prev.id === tripId
              ? { ...prev, active_recovery_plan: result.recovery_plan }
              : prev
          );
        }
      } catch (err) {
        setTripError(
          tripId,
          err.message || "Could not build your backup plan right now."
        );
      } finally {
        setGeneratingTripId((prev) => (prev === tripId ? "" : prev));
      }
    },
    [setTripError]
  );

  const handleOpenBackupPlan = useCallback(async () => {
    if (!activeTrip) return;
    const tripId = activeTrip.id;
    setTripNotice(tripId, "");
    setTripError(tripId, "");
    setWorkspaceView("backup-plan");
    window.scrollTo({ top: 0, behavior: "smooth" });

    if (!activeTrip.active_recovery_plan && activeTrip.overall_status === "RED") {
      await generateBackupPlanForTrip(tripId);
    }
  }, [activeTrip, generateBackupPlanForTrip, setTripError, setTripNotice]);

  const handleBackToTimeline = useCallback(() => {
    setWorkspaceView("timeline");
    if (activeTripIdRef.current) {
      setTripError(activeTripIdRef.current, "");
    }
    window.scrollTo({ top: 0, behavior: "smooth" });
  }, [setTripError]);

  const handleApplyBackupOption = useCallback(
    async (optionId) => {
      const tripId = activeTrip?.id;
      const planId = activeTrip?.active_recovery_plan?.id || null;
      if (!tripId || !optionId) return;

      setApplyingTarget({ tripId, optionId });
      setTripError(tripId, "");
      try {
        const result = await api.applyBackupOption(tripId, { optionId, planId });
        const updatedTrip = result.trip;
        const oldLeg = result.replaced_leg;
        const newOpt = result.applied_option;

        setTrips((prev) =>
          prev.map((t) =>
            t.id === updatedTrip.id
              ? { ...t, overall_status: updatedTrip.overall_status }
              : t
          )
        );
        setResolvedDisruptionByTrip((prev) => {
          const next = { ...prev };
          delete next[tripId];
          return next;
        });
        const isHotelHold = String(newOpt.mode || "").toLowerCase() === "hotel";
        const newCutoffDisplay = String(newOpt.departure_local || "").replace("T", " ");
        setTripNotice(
          tripId,
          isHotelHold
            ? `Trip updated: extended ${newOpt.carrier_name} check-in cutoff to ${newCutoffDisplay} IST. Downstream times have been recalculated.`
            : `Trip updated: switched from ${oldLeg.carrier_name} ${oldLeg.service_number} to ${newOpt.carrier_name} ${newOpt.service_number}. Downstream times have been recalculated.`
        );

        if (activeTripIdRef.current === tripId) {
          setActiveTrip(updatedTrip);
          setWorkspaceView("timeline");
          window.scrollTo({ top: 0, behavior: "smooth" });
        }
        await refreshAlerts();
      } catch (err) {
        setTripError(
          tripId,
          err.message || "Could not apply this backup option to your trip."
        );
      } finally {
        setApplyingTarget((prev) =>
          prev.tripId === tripId ? { tripId: "", optionId: "" } : prev
        );
      }
    },
    [activeTrip, refreshAlerts, setTripError, setTripNotice]
  );

  const handleResolvePlan = useCallback(async () => {
    const planId = activeTrip?.active_recovery_plan?.id;
    const tripId = activeTrip?.id;
    if (!planId || !tripId) return;

    const currentDisruptionKey = getTripDisruptionKey(activeTrip);
    setResolvingTripId(tripId);
    setTripError(tripId, "");
    try {
      await api.resolveRecoveryPlan(planId);
      setResolvedDisruptionByTrip((prev) => ({
        ...prev,
        [tripId]: currentDisruptionKey,
      }));
      setTripNotice(tripId, "Backup plan marked as resolved.");

      if (activeTripIdRef.current === tripId) {
        setActiveTrip((prev) =>
          prev && prev.id === tripId ? { ...prev, active_recovery_plan: null } : prev
        );
        setWorkspaceView("timeline");
      }
    } catch (err) {
      setTripError(
        tripId,
        err.message || "Could not mark this backup plan resolved."
      );
    } finally {
      setResolvingTripId((prev) => (prev === tripId ? "" : prev));
    }
  }, [activeTrip, setTripError, setTripNotice]);

  const handleResetDelaysFromBackupPage = useCallback(async () => {
    const tripId = activeTrip?.id;
    if (!tripId) return;

    setResettingTripId(tripId);
    setTripError(tripId, "");
    try {
      const result = await api.resetSimulator(tripId);
      const updatedTrip = result.trip;

      setTrips((prev) =>
        prev.map((t) =>
          t.id === updatedTrip.id
            ? { ...t, overall_status: updatedTrip.overall_status }
            : t
        )
      );
      setResolvedDisruptionByTrip((prev) => {
        const next = { ...prev };
        delete next[tripId];
        return next;
      });
      setTripNotice(
        tripId,
        "All test delays cleared. Your original trip times are restored."
      );

      if (activeTripIdRef.current === tripId) {
        setActiveTrip(updatedTrip);
        setWorkspaceView("timeline");
      }
      await refreshAlerts();
    } catch (err) {
      setTripError(tripId, err.message || "Could not reset delays.");
    } finally {
      setResettingTripId((prev) => (prev === tripId ? "" : prev));
    }
  }, [activeTrip, refreshAlerts, setTripError, setTripNotice]);

  async function handleSignOut() {
    syncTripIdToUrl(null);
    syncWorkspaceViewToUrl("timeline");
    await supabase.auth.signOut();
    setIsPasswordRecovery(false);
    setPublicView("landing");
  }

  // Strictly exclude alerts from deleted trips and compute active-only counts per tab
  const tripById = useMemo(() => {
    const map = {};
    for (const t of trips) {
      map[t.id] = t;
    }
    if (activeTrip?.id && map[activeTrip.id]) {
      map[activeTrip.id] = {
        ...map[activeTrip.id],
        overall_status: activeTrip.overall_status,
      };
    }
    return map;
  }, [trips, activeTrip]);

  const liveAlerts = useMemo(() => {
    const SEVERITY = { GREEN: 0, YELLOW: 1, RED: 2 };
    const filtered = alerts.filter((a) => Boolean(a.trip_id && tripById[a.trip_id]));
    const seenTripIds = new Set();

    return filtered.map((alert) => {
      const tripId = alert.trip_id;
      const liveStatus = tripById[tripId]?.overall_status || "GREEN";
      const prevSev = SEVERITY[alert.previous_status] ?? 0;
      const nextSev = SEVERITY[alert.new_status] ?? 0;
      const isRecovery =
        Boolean(alert.is_recovery) || nextSev < prevSev || alert.new_status === "GREEN";
      const isLatestForTrip = !seenTripIds.has(tripId);
      seenTripIds.add(tripId);

      // Only the latest non-recovery risk on a trip still in YELLOW/RED counts as active
      const isActiveRisk =
        !isRecovery &&
        isLatestForTrip &&
        liveStatus !== "GREEN" &&
        alert.new_status === liveStatus;
      const isResolvedRisk = !isRecovery && !isActiveRisk;

      return {
        ...alert,
        isRecovery,
        isActiveRisk,
        isResolvedRisk,
      };
    });
  }, [alerts, tripById]);

  const visibleAlerts = useMemo(() => {
    if (alertScope === "current" && selectedTripId) {
      return liveAlerts.filter((a) => a.trip_id === selectedTripId);
    }
    return liveAlerts;
  }, [liveAlerts, alertScope, selectedTripId]);

  const currentTripActiveCount = useMemo(
    () =>
      selectedTripId
        ? liveAlerts.filter((a) => a.trip_id === selectedTripId && a.isActiveRisk).length
        : 0,
    [liveAlerts, selectedTripId]
  );

  const allTripsActiveCount = useMemo(
    () => liveAlerts.filter((a) => a.isActiveRisk).length,
    [liveAlerts]
  );

  const activeAlertCount =
    alertScope === "current" && selectedTripId
      ? currentTripActiveCount
      : allTripsActiveCount;

  if (!authReady) {
    return (
      <div className="flex min-h-screen items-center justify-center bg-canvas text-muted">
        <Loader2 className="h-6 w-6 animate-spin text-brand" />
      </div>
    );
  }

  if (isPasswordRecovery) {
    return (
      <AuthScreen
        initialMode="reset-password"
        contextMessage="Choose a new password for your TripStitch Live account."
        onPasswordResetComplete={() => {
          setIsPasswordRecovery(false);
          setAuthUrlError("");
        }}
        onCancelRecovery={handleSignOut}
      />
    );
  }

  if (!session) {
    if (publicView === "auth") {
      return (
        <AuthScreen
          initialMode={authIntent.mode}
          contextMessage={authIntent.message}
          initialError={authUrlError}
          onClearInitialError={() => setAuthUrlError("")}
          onBackToHome={handleBackToHome}
        />
      );
    }
    return <LandingPage onOpenAuth={handleOpenAuth} />;
  }

  const activeTripMatchesSelection = Boolean(
    activeTrip && activeTrip.id === selectedTripId
  );
  const currentTrip = activeTripMatchesSelection ? activeTrip : null;

  const activeStatusMeta = getStatusMeta(currentTrip?.overall_status);
  const redConnections = (currentTrip?.evaluation?.connections || []).filter(
    (conn) => conn.status === "RED"
  );
  const isHotelOnlyRisk =
    redConnections.length > 0 &&
    redConnections.every((conn) => {
      const targetLeg = (currentTrip?.legs || []).find(
        (leg) => leg.leg_order === conn.to_leg_order
      );
      return String(targetLeg?.mode || "").toLowerCase() === "hotel";
    });
  const isConnectionAtRisk = currentTrip?.overall_status === "RED";
  const currentDisruptionKey = getTripDisruptionKey(currentTrip);
  const currentResolvedKey = currentTrip ? resolvedDisruptionByTrip[currentTrip.id] || "" : "";
  const showBackupAlertBanner =
    Boolean(currentTrip) &&
    isConnectionAtRisk &&
    currentResolvedKey !== currentDisruptionKey;

  const hasTransitLegs = Boolean(
    currentTrip?.legs?.some((leg) => String(leg.mode || "").toLowerCase() !== "hotel")
  );
  const isBackupPlanView = workspaceView === "backup-plan" && Boolean(currentTrip);
  const currentPlanError = currentTrip ? planErrorByTrip[currentTrip.id] || "" : "";
  const currentWorkspaceNotice = currentTrip ? noticeByTrip[currentTrip.id] || "" : "";

  return (
    <div className="flex min-h-screen flex-col bg-canvas text-ink">
      {/* Sticky Signed-In Top Navigation Bar */}
      <header className="sticky top-0 z-30 flex h-16 items-center justify-between gap-3 border-b border-line bg-surface/95 px-4 backdrop-blur-md sm:px-6">
        <div className="flex items-center gap-2.5">
          <button
            type="button"
            onClick={() => setMobileSidebarOpen(true)}
            aria-label="Open My Trips menu"
            className="inline-flex items-center gap-1.5 rounded-xl border border-line bg-canvas px-2.5 py-1.5 text-xs font-semibold text-ink transition hover:bg-pill lg:hidden"
          >
            <Menu className="h-4 w-4" />
            <span>My Trips</span>
          </button>

          <button
            type="button"
            onClick={handleBackToTimeline}
            className="flex items-center gap-2.5 text-left"
          >
            <TripStitchMark size={34} />
            <div className="flex items-center gap-2">
              <span className="text-base font-extrabold tracking-tight text-ink">
                TripStitch <span className="text-brand">Live</span>
              </span>
              <span
                title="Uploaded ticket files are erased immediately and booking numbers are never stored."
                className="hidden items-center gap-1 rounded-full border border-brand/25 bg-brand/10 px-2.5 py-0.5 text-[10px] font-bold text-brand md:inline-flex"
              >
                <ShieldCheck className="h-3 w-3" />
                Private Mode
              </span>
            </div>
          </button>
        </div>

        <div className="flex items-center gap-2 sm:gap-2.5">
          {hasTransitLegs && !isBackupPlanView && (
            <button
              type="button"
              onClick={() => setShowDelayTester((prev) => !prev)}
              className={`inline-flex items-center gap-1.5 rounded-full border px-3 py-1.5 text-xs font-semibold transition ${
                showDelayTester
                  ? "border-coral bg-coral text-white"
                  : "border-coral/35 bg-coral/10 text-coral hover:bg-coral/15"
              }`}
            >
              <Flame className="h-3.5 w-3.5" />
              <span className="hidden sm:inline">Test a Delay</span>
            </button>
          )}

          {/* Trip Alerts Popover (Active-Only Counts, Recovery Updates & Clear Button) */}
          <div className="relative">
            <button
              type="button"
              onClick={() => {
                setShowAlerts((prev) => {
                  const next = !prev;
                  if (next) refreshAlerts();
                  return next;
                });
              }}
              className="inline-flex items-center gap-1.5 rounded-full border border-line bg-canvas px-3 py-1.5 text-xs font-semibold text-ink transition hover:bg-pill"
            >
              <Bell className={`h-3.5 w-3.5 ${activeAlertCount > 0 ? "text-missed" : "text-coral"}`} />
              <span className="hidden sm:inline">Trip Alerts</span>
              {activeAlertCount > 0 && (
                <span className="rounded-full bg-missed px-1.5 py-0.5 font-mono text-[10px] font-bold leading-none text-white">
                  {activeAlertCount}
                </span>
              )}
            </button>

            {showAlerts && (
              <div className="absolute right-0 top-11 z-40 w-80 rounded-2xl border border-line bg-surface p-4 shadow-2xl sm:w-96">
                <div className="mb-2.5 flex items-center justify-between gap-2">
                  <div className="flex items-center gap-2">
                    <span className="text-xs font-bold uppercase tracking-wider text-muted">
                      Trip Alerts
                    </span>
                    <span
                      className={`rounded-full px-2 py-0.5 font-mono text-[10px] font-bold ${
                        activeAlertCount > 0
                          ? "bg-missed-tint text-missed"
                          : "bg-safe-tint text-safe"
                      }`}
                    >
                      {activeAlertCount > 0 ? `${activeAlertCount} active` : "All clear"}
                    </span>
                  </div>

                  <div className="flex items-center gap-2">
                    {visibleAlerts.length > 0 && (
                      <button
                        type="button"
                        disabled={clearingAlerts}
                        onClick={handleClearAlerts}
                        className="inline-flex items-center gap-1 rounded-lg border border-line bg-canvas px-2 py-1 text-[11px] font-semibold text-muted transition hover:border-missed/40 hover:bg-missed-tint hover:text-missed disabled:opacity-50"
                      >
                        <Trash2 className="h-3 w-3" />
                        Clear
                      </button>
                    )}
                    <button
                      type="button"
                      onClick={() => setShowAlerts(false)}
                      className="rounded-lg px-1.5 py-1 text-xs font-semibold text-muted hover:text-ink"
                    >
                      Close
                    </button>
                  </div>
                </div>

                {selectedTripId && (
                  <div className="mb-3 grid grid-cols-2 rounded-xl bg-pill p-0.5 text-[11px] font-semibold">
                    <button
                      type="button"
                      onClick={() => setAlertScope("current")}
                      className={`rounded-lg py-1 transition ${
                        alertScope === "current"
                          ? "bg-surface text-ink shadow-2xs"
                          : "text-muted hover:text-ink"
                      }`}
                    >
                      This Trip ({currentTripActiveCount} active)
                    </button>
                    <button
                      type="button"
                      onClick={() => setAlertScope("all")}
                      className={`rounded-lg py-1 transition ${
                        alertScope === "all"
                          ? "bg-surface text-ink shadow-2xs"
                          : "text-muted hover:text-ink"
                      }`}
                    >
                      All Trips ({allTripsActiveCount} active)
                    </button>
                  </div>
                )}

                {visibleAlerts.length === 0 ? (
                  <p className="text-xs text-muted">
                    No alerts for {alertScope === "current" ? "this trip" : "your trips"} yet.
                    Report a delay on any stop to see live alerts and recovery updates here.
                  </p>
                ) : (
                  <div className="space-y-2">
                    {activeAlertCount === 0 && (
                      <p className="text-[11px] font-medium text-muted">
                        No active warnings right now &mdash; showing recent resolved history below.
                      </p>
                    )}

                    <div className="max-h-72 space-y-2 overflow-y-auto">
                      {visibleAlerts.map((alert, idx) => {
                        const prevMeta = getStatusMeta(alert.previous_status);
                        const nextMeta = getStatusMeta(alert.new_status);
                        const alertTripTitle = tripById[alert.trip_id]?.title || null;

                        const headlineColor = alert.isRecovery
                          ? "text-safe"
                          : alert.isResolvedRisk
                          ? "text-muted"
                          : alert.new_status === "YELLOW"
                          ? "text-tight"
                          : "text-missed";

                        const cardBorder = alert.isRecovery
                          ? "border-safe/30 bg-safe-tint/35"
                          : alert.isResolvedRisk
                          ? "border-line bg-canvas/70 opacity-75"
                          : alert.new_status === "YELLOW"
                          ? "border-tight/35 bg-tight-tint/35"
                          : "border-missed/40 bg-missed-tint/35";

                        return (
                          <div
                            key={`${alert.trip_id}-${alert.created_at_utc}-${idx}`}
                            className={`rounded-xl border p-3 text-xs ${cardBorder}`}
                          >
                            <div className="flex flex-wrap items-center justify-between gap-1.5">
                              <span className={`inline-flex items-center gap-1 font-bold ${headlineColor}`}>
                                {alert.isRecovery && <CheckCircle2 className="h-3.5 w-3.5" />}
                                {prevMeta.shortLabel} &rarr; {nextMeta.label}
                              </span>

                              {alert.isRecovery ? (
                                <span className="rounded-full bg-safe-tint px-2 py-0.5 text-[10px] font-bold text-safe">
                                  Recovered
                                </span>
                              ) : alert.isResolvedRisk ? (
                                <span className="rounded-full bg-pill px-2 py-0.5 text-[10px] font-semibold text-muted">
                                  Resolved
                                </span>
                              ) : (
                                <span className="rounded-full bg-missed-tint px-2 py-0.5 text-[10px] font-bold text-missed">
                                  Active
                                </span>
                              )}
                            </div>

                            <p className="mt-1 leading-relaxed text-muted">
                              {alert.impact_summary}
                            </p>

                            <div className="mt-1.5 flex items-center justify-between gap-2 text-[10px] text-muted">
                              <span className="font-mono">
                                {alert.created_at_utc
                                  ? formatIstTimestamp(alert.created_at_utc)
                                  : ""}
                              </span>
                              {alertScope === "all" && alertTripTitle && (
                                <span className="max-w-[160px] truncate font-medium">
                                  {alertTripTitle}
                                </span>
                              )}
                            </div>
                          </div>
                        );
                      })}
                    </div>
                  </div>
                )}
              </div>
            )}
          </div>

          <ThemeToggle />

          <span className="hidden max-w-[160px] truncate text-xs text-muted xl:inline">
            {session.user.email}
          </span>

          <button
            type="button"
            onClick={handleSignOut}
            className="inline-flex items-center gap-1.5 rounded-full border border-line bg-canvas px-3 py-1.5 text-xs font-semibold text-navy transition hover:bg-pill"
          >
            <LogOut className="h-3.5 w-3.5" />
            <span className="hidden sm:inline">Sign Out</span>
          </button>
        </div>
      </header>

      {/* Main Split Layout */}
      <div className="flex flex-1">
        <div className="hidden lg:block">
          <TripSidebar
            trips={trips}
            selectedTripId={selectedTripId}
            onSelectTrip={handleSelectTrip}
            onCreateTrip={handleCreateTrip}
            onDeleteTrip={handleDeleteTrip}
            onSeedDemo={handleSeedDemo}
            onRefresh={() => refreshTripList(selectedTripId)}
            loadingTrips={loadingTrips}
            seedingDemo={seedingDemo}
            deletingTripId={deletingTripId}
          />
        </div>

        {mobileSidebarOpen && (
          <div className="fixed inset-0 z-50 flex lg:hidden">
            <div className="relative z-10 h-full w-72 max-w-[85vw] shadow-2xl">
              <TripSidebar
                trips={trips}
                selectedTripId={selectedTripId}
                onSelectTrip={handleSelectTrip}
                onCreateTrip={handleCreateTrip}
                onDeleteTrip={handleDeleteTrip}
                onSeedDemo={handleSeedDemo}
                onRefresh={() => refreshTripList(selectedTripId)}
                loadingTrips={loadingTrips}
                seedingDemo={seedingDemo}
                deletingTripId={deletingTripId}
                onCloseMobile={() => setMobileSidebarOpen(false)}
              />
            </div>
            <div
              className="flex-1 bg-ink/45 backdrop-blur-xs"
              onClick={() => setMobileSidebarOpen(false)}
            />
          </div>
        )}

        <main className="flex-1 overflow-y-auto p-4 sm:p-6 lg:p-8">
          {bannerError && (
            <div className="mx-auto mb-5 max-w-4xl rounded-2xl border border-missed/40 bg-missed-tint px-4 py-3 text-xs font-medium text-missed">
              {bannerError}
            </div>
          )}

          {loadingDetail ? (
            <div className="flex h-64 items-center justify-center">
              <Loader2 className="h-6 w-6 animate-spin text-brand" />
            </div>
          ) : !currentTrip ? (
            <div className="mx-auto mt-12 max-w-lg rounded-3xl border border-dashed border-line bg-surface p-10 text-center shadow-xs">
              <div className="mx-auto flex h-12 w-12 items-center justify-center rounded-2xl bg-brand/12 text-brand">
                <Compass className="h-6 w-6" />
              </div>
              <h2 className="mt-4 text-xl font-extrabold text-ink">
                Start Your First Connected Trip
              </h2>
              <p className="mt-2 text-sm text-muted">
                Load a sample 3-stop journey to see how TripStitch Live watches your connections,
                or create a new trip in the sidebar to upload your own tickets.
              </p>
              <button
                type="button"
                onClick={handleSeedDemo}
                disabled={seedingDemo}
                className="mt-6 inline-flex items-center gap-2 rounded-full bg-coral px-5 py-2.5 text-sm font-bold text-white shadow-xs transition hover:bg-coral-hover disabled:opacity-60"
              >
                {seedingDemo ? (
                  <Loader2 className="h-4 w-4 animate-spin" />
                ) : (
                  <Sparkles className="h-4 w-4" />
                )}
                Try a Sample Trip
              </button>
            </div>
          ) : isBackupPlanView ? (
            <BackupPlanPage
              key={`backup-${currentTrip.id}`}
              trip={currentTrip}
              generating={generatingTripId === currentTrip.id}
              resolving={resolvingTripId === currentTrip.id}
              resetting={resettingTripId === currentTrip.id}
              applyingOptionId={
                applyingTarget.tripId === currentTrip.id ? applyingTarget.optionId : ""
              }
              error={currentPlanError}
              onBackToTimeline={handleBackToTimeline}
              onRefreshPlan={() => generateBackupPlanForTrip(currentTrip.id)}
              onApplyBackupOption={handleApplyBackupOption}
              onResolvePlan={handleResolvePlan}
              onResetDelays={handleResetDelaysFromBackupPage}
            />
          ) : (
            <div className="mx-auto max-w-4xl space-y-6">
              {currentWorkspaceNotice && (
                <div className="flex items-center justify-between gap-3 rounded-2xl border border-safe/35 bg-safe-tint px-4 py-3 text-xs font-semibold text-safe">
                  <span>{currentWorkspaceNotice}</span>
                  <button
                    type="button"
                    onClick={() => setTripNotice(currentTrip.id, "")}
                    aria-label="Dismiss notice"
                    className="rounded-lg p-1 hover:bg-surface/40"
                  >
                    <X className="h-3.5 w-3.5" />
                  </button>
                </div>
              )}

              {/* Trip Summary Header */}
              <div className="flex flex-wrap items-center justify-between gap-4 rounded-3xl border border-line bg-surface p-5 shadow-xs sm:p-6">
                <div>
                  <div className="flex flex-wrap items-center gap-2.5">
                    <h1 className="text-xl font-extrabold tracking-tight text-ink sm:text-2xl">
                      {currentTrip.title}
                    </h1>
                    <span
                      className={`inline-flex items-center gap-1.5 rounded-full border px-3 py-1 text-xs font-bold ${activeStatusMeta.badgeClass}`}
                    >
                      <span
                        className={`h-2 w-2 rounded-full ${activeStatusMeta.dotClass}`}
                      />
                      {activeStatusMeta.label}
                    </span>
                  </div>
                  <p className="mt-1.5 text-sm text-muted">
                    {currentTrip.evaluation?.impact_summary ||
                      "All travel stops are lined up and ready to watch."}
                  </p>
                </div>

                <div className="flex flex-wrap items-center gap-2.5">
                  {isConnectionAtRisk && !showBackupAlertBanner && (
                    <button
                      type="button"
                      onClick={handleOpenBackupPlan}
                      className="inline-flex items-center gap-1.5 rounded-full bg-coral px-4 py-2.5 text-xs font-bold text-white shadow-xs transition hover:bg-coral-hover"
                    >
                      <Sparkles className="h-3.5 w-3.5" />
                      Instant Backup Plan
                    </button>
                  )}

                  {hasTransitLegs && !showDelayTester && (
                    <button
                      type="button"
                      onClick={() => setShowDelayTester(true)}
                      className="inline-flex items-center gap-1.5 rounded-full border border-line bg-canvas px-4 py-2.5 text-xs font-semibold text-navy transition hover:border-coral/50 hover:text-coral"
                    >
                      <Flame className="h-3.5 w-3.5" />
                      Test a Delay
                    </button>
                  )}

                  <button
                    type="button"
                    onClick={() => setShowUploadModal(true)}
                    className="inline-flex items-center gap-2 rounded-full bg-brand px-5 py-2.5 text-sm font-semibold text-white shadow-xs transition hover:bg-brand-hover"
                  >
                    <Upload className="h-4 w-4" />
                    Add a Ticket
                  </button>
                </div>
              </div>

              {showDelayTester && (
                <SimulatorBar
                  key={`sim-${currentTrip.id}`}
                  trip={currentTrip}
                  onTripUpdated={handleTripUpdatedFromSimulator}
                  onClose={() => setShowDelayTester(false)}
                />
              )}

              {/* Explicit Instant Backup Plan Banner — Shown Only During Active Delay Putting a Connection at Risk */}
              {showBackupAlertBanner && (
                <div className="flex flex-wrap items-center justify-between gap-4 rounded-2xl border border-missed/45 bg-missed-tint/70 px-5 py-4">
                  <div className="flex items-start gap-3">
                    <AlertTriangle className="mt-0.5 h-5 w-5 shrink-0 text-missed" />
                    <div>
                      <p className="text-sm font-bold text-missed">
                        {currentTrip.active_recovery_plan
                          ? "Your Instant Backup Plan is ready"
                          : isHotelOnlyRisk
                          ? "Late hotel check-in risk detected"
                          : "A connection on this trip is at risk"}
                      </p>
                      <p className="mt-0.5 text-xs text-ink/85">
                        {currentTrip.active_recovery_plan
                          ? isHotelOnlyRisk
                            ? "Open your room-hold notice and update your hotel check-in window."
                            : "Open your saved replacement rides and ready-to-send emails."
                          : isHotelOnlyRisk
                          ? "Your updated arrival lands past your hotel's check-in cutoff. Click Instant Backup Plan to notify the front desk and update your check-in window."
                          : "Click Instant Backup Plan to find catchable replacement rides and draft support emails."}
                      </p>
                    </div>
                  </div>

                  <button
                    type="button"
                    onClick={handleOpenBackupPlan}
                    className="inline-flex items-center gap-2 rounded-full bg-coral px-5 py-2.5 text-sm font-bold text-white shadow-sm transition hover:bg-coral-hover"
                  >
                    <Sparkles className="h-4 w-4" />
                    Instant Backup Plan
                    <ArrowRight className="h-4 w-4" />
                  </button>
                </div>
              )}

              <TripTimeline
                key={`timeline-${currentTrip.id}`}
                trip={currentTrip}
                onOpenUpload={() => setShowUploadModal(true)}
                onTripUpdated={handleTripUpdatedFromReport}
              />
            </div>
          )}
        </main>
      </div>

      {showUploadModal && currentTrip && (
        <TicketUploadModal
          key={`upload-${currentTrip.id}`}
          tripId={currentTrip.id}
          tripTitle={currentTrip.title}
          onClose={() => setShowUploadModal(false)}
          onConfirmed={() => refreshTripList(currentTrip.id)}
        />
      )}
    </div>
  );
}