import { useState } from "react";
import {
  AlertTriangle,
  Check,
  CheckCircle2,
  Copy,
  ExternalLink,
  Loader2,
  Mail,
  ShieldAlert,
  ShieldCheck,
  Sparkles,
} from "lucide-react";
import { api } from "../lib/api";

const DRAFT_BADGE_STYLES = {
  grounded_policy_request: {
    label: "Grounded in Carrier Policy",
    style: "border-emerald-500/40 bg-emerald-500/15 text-emerald-300",
  },
  late_checkin_notice: {
    label: "Hotel Late Check-In Notice",
    style: "border-sky-500/40 bg-sky-500/15 text-sky-300",
  },
  neutral_inquiry: {
    label: "Neutral Inquiry (No Policy Claimed)",
    style: "border-amber-500/40 bg-amber-500/15 text-amber-300",
  },
};

export default function RecoveryPlanPanel({ trip, onPlanChanged }) {
  const [generating, setGenerating] = useState(false);
  const [resolving, setResolving] = useState(false);
  const [copiedKey, setCopiedKey] = useState("");
  const [error, setError] = useState("");

  const plan = trip?.active_recovery_plan || null;
  const isRed = trip?.overall_status === "RED";

  if (!isRed && !plan) return null;

  async function handleGeneratePlan() {
    setGenerating(true);
    setError("");
    try {
      const result = await api.triggerRecovery(trip.id);
      await onPlanChanged(result.recovery_plan);
    } catch (err) {
      setError(err.message || "Could not generate recovery plan.");
    } finally {
      setGenerating(false);
    }
  }

  async function handleResolvePlan() {
    if (!plan?.id) return;
    setResolving(true);
    setError("");
    try {
      await api.resolveRecoveryPlan(plan.id);
      await onPlanChanged(null);
    } catch (err) {
      setError(err.message || "Could not resolve recovery plan.");
    } finally {
      setResolving(false);
    }
  }

  async function handleCopyDraft(draft, idx) {
    const textToCopy = [
      draft.recipient_email ? `To: ${draft.recipient_email}` : null,
      `Subject: ${draft.subject}`,
      "",
      draft.body,
    ]
      .filter((line) => line !== null)
      .join("\n");

    try {
      await navigator.clipboard.writeText(textToCopy);
      setCopiedKey(`draft-${idx}`);
      setTimeout(() => setCopiedKey(""), 2000);
    } catch {
      setError("Clipboard access was blocked by the browser. Select and copy the text manually.");
    }
  }

  return (
    <section className="rounded-2xl border border-rose-500/40 bg-slate-900/90 p-5 shadow-lg">
      {/* Header */}
      <div className="flex flex-wrap items-start justify-between gap-3">
        <div className="flex items-start gap-3">
          <div className="mt-0.5 flex h-10 w-10 shrink-0 items-center justify-center rounded-xl bg-rose-500/15 text-rose-400">
            <ShieldAlert className="h-5 w-5" />
          </div>
          <div>
            <h3 className="text-base font-bold text-white">
              AI Disruption Recovery Plan (LangGraph + pgvector RAG)
            </h3>
            <p className="text-xs text-slate-400">
              Deterministic backup timing + verified carrier policy search + zero-PNR email drafts.
            </p>
          </div>
        </div>

        <div className="flex flex-wrap items-center gap-2">
          {isRed && (
            <button
              type="button"
              disabled={generating || resolving}
              onClick={handleGeneratePlan}
              className="inline-flex items-center gap-2 rounded-xl bg-emerald-500 px-4 py-2 text-xs font-semibold text-slate-950 transition hover:bg-emerald-400 disabled:opacity-60"
            >
              {generating ? (
                <Loader2 className="h-4 w-4 animate-spin" />
              ) : (
                <Sparkles className="h-4 w-4" />
              )}
              {generating
                ? "Running 4-Node Agent..."
                : plan
                ? "Regenerate Plan"
                : "Generate AI Recovery Plan"}
            </button>
          )}

          {plan && (
            <button
              type="button"
              disabled={resolving || generating}
              onClick={handleResolvePlan}
              className="inline-flex items-center gap-1.5 rounded-xl border border-slate-700 bg-slate-800 px-3.5 py-2 text-xs font-medium text-slate-200 transition hover:bg-slate-700 disabled:opacity-60"
            >
              {resolving ? (
                <Loader2 className="h-3.5 w-3.5 animate-spin" />
              ) : (
                <CheckCircle2 className="h-3.5 w-3.5 text-emerald-400" />
              )}
              Mark Resolved
            </button>
          )}
        </div>
      </div>

      {error && (
        <div className="mt-4 rounded-xl border border-rose-500/40 bg-rose-500/10 px-3 py-2.5 text-xs text-rose-300">
          {error}
        </div>
      )}

      {generating && !plan && (
        <div className="mt-4 rounded-xl border border-slate-800 bg-slate-950/70 p-4 text-xs text-slate-300">
          <div className="flex items-center gap-2 font-medium text-emerald-300">
            <Loader2 className="h-4 w-4 animate-spin" />
            Running LangGraph Recovery Pipeline...
          </div>
          <p className="mt-1.5 text-slate-400">
            1. Analyzing broken connection → 2. Calculating catchable backups & searching Supabase
            pgvector policies → 3. Drafting support emails via Groq → 4. Verifying PNR placeholders
            & allowlisted emails.
          </p>
        </div>
      )}

      {!plan && !generating && isRed && (
        <div className="mt-4 rounded-xl border border-dashed border-rose-500/30 bg-rose-500/5 p-5 text-center text-xs text-slate-300">
          A <strong>RED</strong> domino disruption was detected on this trip. Click{" "}
          <strong>Generate AI Recovery Plan</strong> above to find catchable replacement flights
          and draft policy-grounded support emails.
        </div>
      )}

      {plan && (
        <div className="mt-5 space-y-6">
          {/* Impact Summary */}
          <div className="rounded-xl border border-slate-800 bg-slate-950/80 p-4 text-sm text-slate-200">
            <span className="mb-1 block text-[11px] font-bold uppercase tracking-wider text-rose-300">
              Disruption Summary & Recommended Action
            </span>
            <p className="leading-relaxed">{plan.impact_summary}</p>
          </div>

          {plan.fallback_warnings?.length > 0 && (
            <div className="rounded-xl border border-amber-500/40 bg-amber-500/10 p-3 text-xs text-amber-200">
              <strong className="inline-flex items-center gap-1">
                <AlertTriangle className="h-3.5 w-3.5" /> Anti-Hallucination Notice:
              </strong>{" "}
              {plan.fallback_warnings.join(" • ")}
            </div>
          )}

          {/* Catchable Backup Options */}
          <div>
            <h4 className="mb-3 text-xs font-bold uppercase tracking-wider text-slate-400">
              Mathematically Catchable Backup Options ({(plan.backup_options || []).length})
            </h4>
            <div className="grid grid-cols-1 gap-3 md:grid-cols-3">
              {(plan.backup_options || []).map((opt) => (
                <div
                  key={opt.option_id || opt.service_number}
                  className="flex flex-col justify-between rounded-xl border border-slate-800 bg-slate-950/75 p-4"
                >
                  <div>
                    <div className="flex items-center justify-between gap-2">
                      <span className="text-sm font-bold text-white">
                        {opt.carrier_name}{" "}
                        <span className="text-emerald-400">{opt.service_number}</span>
                      </span>
                      {opt.catch_buffer_mins !== null && opt.catch_buffer_mins !== undefined && (
                        <span className="rounded-full border border-emerald-500/35 bg-emerald-500/15 px-2 py-0.5 text-[10px] font-bold text-emerald-300">
                          +{opt.catch_buffer_mins}m buffer
                        </span>
                      )}
                    </div>

                    <p className="mt-1 text-xs text-slate-300">
                      {opt.origin_code} → {opt.destination_code}
                    </p>
                    <p className="mt-1 text-xs text-slate-400">
                      {opt.departure_local.replace("T", " ")} →{" "}
                      {opt.arrival_local.replace("T", " ")} IST
                    </p>

                    {opt.estimated_extra_cost_inr ? (
                      <p className="mt-2 text-xs font-semibold text-amber-300">
                        Est. Fare: ₹{Number(opt.estimated_extra_cost_inr).toLocaleString("en-IN")}
                      </p>
                    ) : (
                      <p className="mt-2 text-xs text-slate-400">Check live carrier fare</p>
                    )}
                  </div>

                  <p className="mt-3 border-t border-slate-800 pt-2.5 text-[11px] leading-relaxed text-slate-400">
                    {opt.downstream_note}
                  </p>
                </div>
              ))}
            </div>
          </div>

          {/* Grounded Email Drafts */}
          <div>
            <div className="mb-3 flex flex-wrap items-center justify-between gap-2">
              <h4 className="text-xs font-bold uppercase tracking-wider text-slate-400">
                Human-in-the-Loop Email Drafts ({(plan.email_drafts || []).length})
              </h4>
              <span className="inline-flex items-center gap-1 text-[11px] text-emerald-300">
                <ShieldCheck className="h-3.5 w-3.5" />
                Fill in [INSERT YOUR PNR HERE] & [INSERT PASSENGER NAME] before sending
              </span>
            </div>

            <div className="space-y-4">
              {(plan.email_drafts || []).map((draft, idx) => {
                const badgeInfo =
                  DRAFT_BADGE_STYLES[draft.draft_type] || DRAFT_BADGE_STYLES.neutral_inquiry;
                const isCopied = copiedKey === `draft-${idx}`;
                const mailtoHref = draft.recipient_email
                  ? `mailto:${encodeURIComponent(draft.recipient_email)}?subject=${encodeURIComponent(
                      draft.subject
                    )}&body=${encodeURIComponent(draft.body)}`
                  : null;

                return (
                  <div
                    key={`${draft.target_leg_service}-${idx}`}
                    className="rounded-xl border border-slate-800 bg-slate-950/80 p-4"
                  >
                    <div className="flex flex-wrap items-start justify-between gap-3">
                      <div>
                        <div className="flex flex-wrap items-center gap-2">
                          <span className="inline-flex items-center gap-1.5 text-sm font-bold text-white">
                            <Mail className="h-4 w-4 text-emerald-400" />
                            {draft.recipient_name} ({draft.target_leg_service})
                          </span>
                          <span
                            className={`rounded-full border px-2.5 py-0.5 text-[10px] font-semibold ${badgeInfo.style}`}
                          >
                            {badgeInfo.label}
                          </span>
                        </div>
                        <p className="mt-1 text-xs text-slate-400">
                          To:{" "}
                          <span className="text-slate-200">
                            {draft.recipient_email || "Verify official carrier email before sending"}
                          </span>
                          {draft.cited_policy ? ` • Cited Policy: ${draft.cited_policy}` : ""}
                        </p>
                      </div>

                      <div className="flex items-center gap-2">
                        <button
                          type="button"
                          onClick={() => handleCopyDraft(draft, idx)}
                          className="inline-flex items-center gap-1.5 rounded-lg border border-slate-700 bg-slate-800 px-3 py-1.5 text-xs font-medium text-white transition hover:bg-slate-700"
                        >
                          {isCopied ? (
                            <>
                              <Check className="h-3.5 w-3.5 text-emerald-400" />
                              Copied!
                            </>
                          ) : (
                            <>
                              <Copy className="h-3.5 w-3.5" />
                              Copy Email
                            </>
                          )}
                        </button>

                        {mailtoHref && (
                          <a
                            href={mailtoHref}
                            className="inline-flex items-center gap-1.5 rounded-lg border border-emerald-500/40 bg-emerald-500/15 px-3 py-1.5 text-xs font-medium text-emerald-300 transition hover:bg-emerald-500/25"
                          >
                            <ExternalLink className="h-3.5 w-3.5" />
                            Open Mail App
                          </a>
                        )}
                      </div>
                    </div>

                    <div className="mt-3 rounded-lg border border-slate-800 bg-slate-900/90 p-3">
                      <p className="border-b border-slate-800 pb-2 text-xs font-semibold text-white">
                        Subject: {draft.subject}
                      </p>
                      <pre className="mt-2.5 whitespace-pre-wrap font-sans text-xs leading-relaxed text-slate-300">
                        {draft.body}
                      </pre>
                    </div>
                  </div>
                );
              })}
            </div>
          </div>
        </div>
      )}
    </section>
  );
}