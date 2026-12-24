import { useEffect, useState } from "react";
import {
  Camera,
  Check,
  CheckSquare,
  ExternalLink,
  RotateCcw,
  Scale,
  Square,
} from "lucide-react";

const BADGE_TONES = {
  green: "border-safe/30 bg-safe-tint text-safe",
  amber: "border-tight/35 bg-tight-tint text-tight",
  blue: "border-brand/30 bg-brand/12 text-brand",
};

const PRIORITY_BADGES = {
  now: { label: "Do First", cls: "bg-missed-tint text-missed" },
  next: { label: "Next", cls: "bg-brand/12 text-brand" },
  later: { label: "Final Step", cls: "bg-pill text-muted" },
};

function checklistStorageKey(tripId, planId) {
  return `tripstitch:checklist:${tripId}:${planId || "active"}`;
}

function readSavedChecks(tripId, planId) {
  if (!tripId) return {};
  try {
    const raw = window.localStorage.getItem(checklistStorageKey(tripId, planId));
    const parsed = raw ? JSON.parse(raw) : {};
    return parsed && typeof parsed === "object" ? parsed : {};
  } catch {
    return {};
  }
}

export default function ActionChecklistAndRights({ tripId, plan }) {
  const steps = Array.isArray(plan?.action_checklist) ? plan.action_checklist : [];
  const rights = plan?.passenger_rights || null;

  const [checkedMap, setCheckedMap] = useState(() =>
    readSavedChecks(tripId, plan?.id)
  );

  useEffect(() => {
    setCheckedMap(readSavedChecks(tripId, plan?.id));
  }, [tripId, plan?.id]);

  function persistChecks(nextMap) {
    setCheckedMap(nextMap);
    if (!tripId) return;
    try {
      window.localStorage.setItem(
        checklistStorageKey(tripId, plan?.id),
        JSON.stringify(nextMap)
      );
    } catch {
      // Ignore storage quota or private browsing errors
    }
  }

  function toggleStep(stepId) {
    const nextMap = { ...checkedMap, [stepId]: !checkedMap[stepId] };
    persistChecks(nextMap);
  }

  function clearChecks() {
    persistChecks({});
  }

  if (steps.length === 0 && !rights) return null;

  const completedCount = steps.filter((step) => Boolean(checkedMap[step.id])).length;
  const progressPct =
    steps.length > 0 ? Math.round((completedCount / steps.length) * 100) : 0;

  return (
    <div className="grid gap-6 lg:grid-cols-12">
      {/* Left: Guided Action Checklist */}
      {steps.length > 0 && (
        <section className="flex flex-col rounded-3xl border border-line bg-surface p-6 shadow-xs lg:col-span-6">
          <div className="flex items-start justify-between gap-3">
            <div>
              <h2 className="text-sm font-extrabold uppercase tracking-wider text-muted">
                What to Do Right Now
              </h2>
              <p className="mt-0.5 text-xs text-muted">
                Follow these steps in order — check each one off as you go.
              </p>
            </div>

            <div className="flex items-center gap-2">
              <span className="rounded-full bg-brand/12 px-2.5 py-1 font-mono text-[11px] font-bold text-brand">
                {completedCount}/{steps.length} done
              </span>
              {completedCount > 0 && (
                <button
                  type="button"
                  onClick={clearChecks}
                  title="Uncheck all steps"
                  aria-label="Uncheck all steps"
                  className="rounded-lg p-1 text-muted transition hover:bg-pill hover:text-ink"
                >
                  <RotateCcw className="h-3.5 w-3.5" />
                </button>
              )}
            </div>
          </div>

          {/* Progress Bar */}
          <div className="mt-3 h-1.5 w-full overflow-hidden rounded-full bg-pill">
            <div
              className="h-full rounded-full bg-safe transition-all duration-300"
              style={{ width: `${progressPct}%` }}
            />
          </div>

          <ol className="mt-4 space-y-2.5">
            {steps.map((step, idx) => {
              const checked = Boolean(checkedMap[step.id]);
              const prio = PRIORITY_BADGES[step.priority] || PRIORITY_BADGES.next;

              return (
                <li key={step.id || idx}>
                  <button
                    type="button"
                    onClick={() => toggleStep(step.id)}
                    className={`flex w-full items-start gap-3 rounded-2xl border p-3.5 text-left transition ${
                      checked
                        ? "border-safe/35 bg-safe-tint/50 opacity-80"
                        : "border-line bg-canvas hover:border-brand/45"
                    }`}
                  >
                    <span className="mt-0.5 shrink-0">
                      {checked ? (
                        <CheckSquare className="h-4 w-4 text-safe" />
                      ) : (
                        <Square className="h-4 w-4 text-muted" />
                      )}
                    </span>

                    <div className="min-w-0 flex-1">
                      <div className="flex flex-wrap items-center gap-2">
                        <span
                          className={`text-xs font-bold ${
                            checked ? "text-muted line-through" : "text-ink"
                          }`}
                        >
                          {idx + 1}. {step.title}
                        </span>
                        {!checked && (
                          <span
                            className={`rounded-full px-2 py-0.5 text-[10px] font-bold ${prio.cls}`}
                          >
                            {prio.label}
                          </span>
                        )}
                      </div>
                      <p className="mt-1 text-xs leading-relaxed text-muted">
                        {step.detail}
                      </p>
                    </div>
                  </button>
                </li>
              );
            })}
          </ol>
        </section>
      )}

      {/* Right: Deterministic Know Your Rights & Proof Card */}
      {rights && (
        <section className="flex flex-col justify-between rounded-3xl border border-line bg-surface p-6 shadow-xs lg:col-span-6">
          <div>
            <div className="flex items-start justify-between gap-3">
              <div>
                <h2 className="inline-flex items-center gap-1.5 text-sm font-extrabold uppercase tracking-wider text-muted">
                  <Scale className="h-4 w-4 text-brand" />
                  {rights.headline || "Know Your Rights"}
                </h2>
                {rights.jurisdiction && (
                  <p className="mt-0.5 text-[11px] font-semibold text-brand">
                    {rights.jurisdiction}
                  </p>
                )}
              </div>
            </div>

            {rights.badges?.length > 0 && (
              <div className="mt-3 flex flex-wrap gap-1.5">
                {rights.badges.map((badge, idx) => (
                  <span
                    key={`${badge.label}-${idx}`}
                    className={`rounded-full border px-2.5 py-0.5 text-[11px] font-bold ${
                      BADGE_TONES[badge.tone] || BADGE_TONES.blue
                    }`}
                  >
                    {badge.label}
                  </span>
                ))}
              </div>
            )}

            {rights.rules?.length > 0 && (
              <ul className="mt-4 space-y-2 text-xs leading-relaxed text-ink">
                {rights.rules.map((rule, idx) => (
                  <li key={idx} className="flex items-start gap-2">
                    <Check className="mt-0.5 h-3.5 w-3.5 shrink-0 text-brand" />
                    <span>{rule}</span>
                  </li>
                ))}
              </ul>
            )}

            {rights.proof_to_save?.length > 0 && (
              <div className="mt-4 rounded-2xl border border-line bg-canvas p-3.5">
                <p className="inline-flex items-center gap-1.5 text-[11px] font-extrabold uppercase tracking-wider text-navy">
                  <Camera className="h-3.5 w-3.5 text-coral" />
                  Save This Proof Now
                </p>
                <ul className="mt-2 space-y-1.5 text-xs text-muted">
                  {rights.proof_to_save.map((item, idx) => (
                    <li key={idx} className="flex items-start gap-2">
                      <span className="mt-1.5 h-1.5 w-1.5 shrink-0 rounded-full bg-coral" />
                      <span>{item}</span>
                    </li>
                  ))}
                </ul>
              </div>
            )}
          </div>

          <div className="mt-4 space-y-2.5 border-t border-line pt-3.5">
            {rights.escalation_links?.length > 0 && (
              <div className="flex flex-wrap gap-2">
                {rights.escalation_links.map((link) => (
                  <a
                    key={link.url}
                    href={link.url}
                    target="_blank"
                    rel="noopener noreferrer"
                    className="inline-flex items-center gap-1.5 rounded-full border border-brand/35 bg-brand/10 px-3.5 py-1.5 text-xs font-bold text-brand transition hover:bg-brand hover:text-white"
                  >
                    {link.label}
                    <ExternalLink className="h-3.5 w-3.5" />
                  </a>
                ))}
              </div>
            )}

            {rights.disclaimer && (
              <p className="text-[10px] text-muted">{rights.disclaimer}</p>
            )}
          </div>
        </section>
      )}
    </div>
  );
}