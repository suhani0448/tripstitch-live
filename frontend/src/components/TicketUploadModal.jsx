import { useEffect, useState } from "react";
import {
  AlertTriangle,
  CheckCircle2,
  FileText,
  Loader2,
  ShieldCheck,
  Trash2,
  Upload,
  X,
} from "lucide-react";
import { api } from "../lib/api";

const TRAVEL_MODES = [
  { value: "train", label: "Train" },
  { value: "flight", label: "Flight" },
  { value: "bus", label: "Bus" },
  { value: "hotel", label: "Hotel Stay" },
];

function sanitizeLegForConfirm(leg) {
  const cutoffRaw = leg.checkin_cutoff_mins;
  const cutoffParsed =
    cutoffRaw === "" || cutoffRaw === null || cutoffRaw === undefined
      ? null
      : Number(cutoffRaw);

  return {
    mode: leg.mode,
    carrier_name: String(leg.carrier_name || "").trim(),
    service_number: String(leg.service_number || "").trim(),
    origin_code: String(leg.origin_code || "").trim(),
    destination_code: String(leg.destination_code || "").trim(),
    departure_local: String(leg.departure_local || "").trim(),
    arrival_local: String(leg.arrival_local || "").trim(),
    timezone: String(leg.timezone || "Asia/Kolkata").trim(),
    fare_tier: leg.fare_tier && String(leg.fare_tier).trim() ? String(leg.fare_tier).trim() : null,
    support_email:
      leg.support_email && String(leg.support_email).trim()
        ? String(leg.support_email).trim()
        : null,
    checkin_cutoff_mins: Number.isFinite(cutoffParsed) ? cutoffParsed : null,
  };
}

export default function TicketUploadModal({ tripId, tripTitle, onClose, onConfirmed }) {
  const [inputTab, setInputTab] = useState("pdf");
  const [selectedFile, setSelectedFile] = useState(null);
  const [rawText, setRawText] = useState("");
  const [parsing, setParsing] = useState(false);
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState("");
  const [preview, setPreview] = useState(null);
  const [editableItems, setEditableItems] = useState([]);

  useEffect(() => {
    function handleKeyDown(event) {
      if (event.key === "Escape") onClose();
    }
    window.addEventListener("keydown", handleKeyDown);
    return () => window.removeEventListener("keydown", handleKeyDown);
  }, [onClose]);

  async function handleParse(event) {
    event.preventDefault();
    setError("");

    if (inputTab === "pdf" && !selectedFile) {
      setError("Please choose a ticket PDF file first.");
      return;
    }
    if (inputTab === "text" && !rawText.trim()) {
      setError("Please paste your confirmation text first.");
      return;
    }

    setParsing(true);
    try {
      const result = await api.parsePreview({
        file: inputTab === "pdf" ? selectedFile : null,
        rawText: inputTab === "text" ? rawText : null,
        tripId,
      });

      if (!result.legs || result.legs.length === 0) {
        setError("No travel details could be found in that file or message.");
        return;
      }

      setPreview(result);
      setEditableItems(
        result.legs.map((item, idx) => ({
          key: `${item.leg_fingerprint || idx}-${idx}`,
          is_duplicate: Boolean(item.is_duplicate),
          leg: { ...item.leg },
        }))
      );
    } catch (err) {
      setError(err.message || "Could not read that ticket. Please try again.");
    } finally {
      setParsing(false);
    }
  }

  function updateLegField(index, field, value) {
    setEditableItems((prev) =>
      prev.map((item, idx) =>
        idx === index ? { ...item, leg: { ...item.leg, [field]: value } } : item
      )
    );
  }

  function removeLeg(index) {
    setEditableItems((prev) => prev.filter((_, idx) => idx !== index));
  }

  async function handleConfirmSave() {
    if (editableItems.length === 0) {
      setError("Keep at least one travel stop before saving.");
      return;
    }
    setError("");
    setSaving(true);
    try {
      const payloadLegs = editableItems.map((item) => sanitizeLegForConfirm(item.leg));
      await api.confirmLegs(tripId, payloadLegs);
      onConfirmed();
      onClose();
    } catch (err) {
      setError(err.message || "Could not save your ticket details.");
    } finally {
      setSaving(false);
    }
  }

  const totalRedactions = preview?.redaction_counts
    ? Object.values(preview.redaction_counts).reduce((sum, n) => sum + Number(n || 0), 0)
    : 0;
  const currentStep = preview ? 2 : 1;

  return (
    <div
      className="fixed inset-0 z-50 flex items-center justify-center bg-ink/55 p-4 backdrop-blur-xs"
      onClick={(e) => {
        if (e.target === e.currentTarget) onClose();
      }}
    >
      <div className="flex max-h-[90vh] w-full max-w-3xl flex-col overflow-hidden rounded-3xl border border-line bg-surface shadow-2xl">
        {/* Modal Header */}
        <div className="flex items-center justify-between border-b border-line px-6 py-4">
          <div>
            <h2 className="text-lg font-extrabold text-ink">Private Ticket Upload</h2>
            <p className="text-xs text-muted">
              Adding to: <strong className="text-ink">{tripTitle}</strong>
            </p>
          </div>
          <button
            type="button"
            onClick={onClose}
            aria-label="Close upload dialog"
            className="rounded-xl p-1.5 text-muted transition hover:bg-pill hover:text-ink"
          >
            <X className="h-5 w-5" />
          </button>
        </div>

        {/* 2-Step Progress Indicator */}
        <div className="flex items-center gap-3 border-b border-line bg-canvas px-6 py-2.5 text-xs font-semibold">
          <span
            className={`inline-flex items-center gap-1.5 ${
              currentStep === 1 ? "text-brand" : "text-safe"
            }`}
          >
            <span
              className={`flex h-5 w-5 items-center justify-center rounded-full text-[11px] font-bold text-white ${
                currentStep === 1 ? "bg-brand" : "bg-safe"
              }`}
            >
              1
            </span>
            Add Ticket
          </span>
          <span className="h-px w-8 bg-line" />
          <span
            className={`inline-flex items-center gap-1.5 ${
              currentStep === 2 ? "text-brand" : "text-muted"
            }`}
          >
            <span
              className={`flex h-5 w-5 items-center justify-center rounded-full text-[11px] font-bold ${
                currentStep === 2
                  ? "bg-brand text-white"
                  : "border border-line bg-surface text-muted"
              }`}
            >
              2
            </span>
            Review & Save
          </span>
        </div>

        {/* Modal Body */}
        <div className="flex-1 overflow-y-auto p-6">
          <div className="mb-5 flex items-start gap-2.5 rounded-2xl border border-brand/25 bg-brand/10 p-3.5 text-xs text-ink">
            <ShieldCheck className="mt-0.5 h-4 w-4 shrink-0 text-brand" />
            <span>
              <strong className="text-brand">Your Privacy Comes First:</strong> We read your
              schedule in memory and erase your file right away. Names, phone numbers, and booking
              codes are hidden before anything is processed.
            </span>
          </div>

          {!preview ? (
            <form onSubmit={handleParse} className="space-y-4">
              <div className="grid grid-cols-2 gap-1.5 rounded-xl bg-pill p-1 text-sm">
                <button
                  type="button"
                  onClick={() => {
                    setInputTab("pdf");
                    setError("");
                  }}
                  className={`flex items-center justify-center gap-2 rounded-lg py-2 font-semibold transition ${
                    inputTab === "pdf"
                      ? "bg-surface text-ink shadow-xs"
                      : "text-muted hover:text-ink"
                  }`}
                >
                  <Upload className="h-4 w-4" />
                  Upload Ticket PDF
                </button>
                <button
                  type="button"
                  onClick={() => {
                    setInputTab("text");
                    setError("");
                  }}
                  className={`flex items-center justify-center gap-2 rounded-lg py-2 font-semibold transition ${
                    inputTab === "text"
                      ? "bg-surface text-ink shadow-xs"
                      : "text-muted hover:text-ink"
                  }`}
                >
                  <FileText className="h-4 w-4" />
                  Paste Confirmation Text
                </button>
              </div>

              {inputTab === "pdf" ? (
                <label className="flex cursor-pointer flex-col items-center justify-center rounded-2xl border-2 border-dashed border-line bg-canvas px-6 py-10 text-center transition hover:border-brand">
                  <div className="mb-3 flex h-12 w-12 items-center justify-center rounded-2xl bg-brand/12 text-brand">
                    <Upload className="h-6 w-6" />
                  </div>
                  <span className="text-sm font-bold text-ink">
                    {selectedFile
                      ? selectedFile.name
                      : "Click to choose a ticket PDF (up to 5 MB)"}
                  </span>
                  <span className="mt-1 text-xs text-muted">
                    Works with train, flight, bus, and hotel confirmations
                  </span>
                  <input
                    type="file"
                    accept="application/pdf,.pdf"
                    className="hidden"
                    onChange={(e) => setSelectedFile(e.target.files?.[0] || null)}
                  />
                </label>
              ) : (
                <textarea
                  rows={6}
                  value={rawText}
                  onChange={(e) => setRawText(e.target.value)}
                  placeholder="Paste your train, flight, bus, or hotel confirmation email or SMS here..."
                  className="w-full rounded-2xl border border-line bg-canvas p-3.5 text-sm text-ink placeholder-muted/75 focus:border-brand focus:bg-surface focus:outline-none"
                />
              )}

              {error && (
                <div className="rounded-xl border border-missed/40 bg-missed-tint px-3.5 py-2.5 text-xs font-medium text-missed">
                  {error}
                </div>
              )}

              <div className="flex justify-end gap-3 pt-2">
                <button
                  type="button"
                  onClick={onClose}
                  className="rounded-full border border-line bg-canvas px-4 py-2 text-sm font-semibold text-ink transition hover:bg-pill"
                >
                  Cancel
                </button>
                <button
                  type="submit"
                  disabled={parsing}
                  className="inline-flex items-center gap-2 rounded-full bg-brand px-5 py-2 text-sm font-semibold text-white shadow-xs transition hover:bg-brand-hover disabled:opacity-60"
                >
                  {parsing && <Loader2 className="h-4 w-4 animate-spin" />}
                  {parsing ? "Reading Ticket..." : "Preview Travel Details"}
                </button>
              </div>
            </form>
          ) : (
            <div className="space-y-4">
              {/* Privacy & Instant Reuse Badges */}
              <div className="flex flex-wrap items-center gap-2 text-xs">
                <span className="inline-flex items-center gap-1.5 rounded-full border border-safe/30 bg-safe-tint px-3 py-1 font-semibold text-safe">
                  <CheckCircle2 className="h-3.5 w-3.5" />
                  {totalRedactions} personal detail(s) hidden automatically
                </span>
                {preview.cache_hit && (
                  <span className="inline-flex items-center gap-1 rounded-full bg-navy-tint px-3 py-1 font-semibold text-navy">
                    Instant cached match
                  </span>
                )}
              </div>

              {preview.warnings?.length > 0 && (
                <div className="rounded-xl border border-tight/40 bg-tight-tint p-3 text-xs text-tight">
                  <strong>Quick Check:</strong> {preview.warnings.join(" • ")}
                </div>
              )}

              {/* Editable Stops */}
              <div className="space-y-4">
                {editableItems.map((item, idx) => (
                  <div
                    key={item.key}
                    className="rounded-2xl border border-line bg-canvas p-4"
                  >
                    <div className="mb-3 flex items-center justify-between gap-2">
                      <div className="flex flex-wrap items-center gap-2">
                        <span className="text-xs font-bold uppercase tracking-wider text-muted">
                          Travel Stop #{idx + 1}
                        </span>
                        {item.is_duplicate && (
                          <span className="inline-flex items-center gap-1 rounded-full border border-tight/40 bg-tight-tint px-2.5 py-0.5 text-[11px] font-semibold text-tight">
                            <AlertTriangle className="h-3 w-3" />
                            Already in this trip (will update existing stop)
                          </span>
                        )}
                      </div>
                      {editableItems.length > 1 && (
                        <button
                          type="button"
                          onClick={() => removeLeg(idx)}
                          className="rounded-lg p-1 text-muted transition hover:bg-pill hover:text-missed"
                          title="Remove stop"
                        >
                          <Trash2 className="h-4 w-4" />
                        </button>
                      )}
                    </div>

                    <div className="grid grid-cols-1 gap-3 sm:grid-cols-3">
                      <div>
                        <label className="mb-1 block text-[11px] font-medium text-muted">
                          Travel Type
                        </label>
                        <select
                          value={item.leg.mode}
                          onChange={(e) => updateLegField(idx, "mode", e.target.value)}
                          className="w-full rounded-lg border border-line bg-surface px-2.5 py-1.5 text-xs text-ink focus:border-brand focus:outline-none"
                        >
                          {TRAVEL_MODES.map((m) => (
                            <option key={m.value} value={m.value}>
                              {m.label}
                            </option>
                          ))}
                        </select>
                      </div>

                      <div>
                        <label className="mb-1 block text-[11px] font-medium text-muted">
                          Carrier / Hotel Name
                        </label>
                        <input
                          type="text"
                          value={item.leg.carrier_name || ""}
                          onChange={(e) => updateLegField(idx, "carrier_name", e.target.value)}
                          className="w-full rounded-lg border border-line bg-surface px-2.5 py-1.5 text-xs text-ink focus:border-brand focus:outline-none"
                        />
                      </div>

                      <div>
                        <label className="mb-1 block text-[11px] font-medium text-muted">
                          Train / Flight Number
                        </label>
                        <input
                          type="text"
                          value={item.leg.service_number || ""}
                          onChange={(e) => updateLegField(idx, "service_number", e.target.value)}
                          className="w-full rounded-lg border border-line bg-surface px-2.5 py-1.5 font-mono text-xs text-ink focus:border-brand focus:outline-none"
                        />
                      </div>

                      <div>
                        <label className="mb-1 block text-[11px] font-medium text-muted">
                          From Code (e.g., JP)
                        </label>
                        <input
                          type="text"
                          value={item.leg.origin_code || ""}
                          onChange={(e) => updateLegField(idx, "origin_code", e.target.value)}
                          className="w-full rounded-lg border border-line bg-surface px-2.5 py-1.5 font-mono text-xs text-ink focus:border-brand focus:outline-none"
                        />
                      </div>

                      <div>
                        <label className="mb-1 block text-[11px] font-medium text-muted">
                          To Code (e.g., NDLS)
                        </label>
                        <input
                          type="text"
                          value={item.leg.destination_code || ""}
                          onChange={(e) => updateLegField(idx, "destination_code", e.target.value)}
                          className="w-full rounded-lg border border-line bg-surface px-2.5 py-1.5 font-mono text-xs text-ink focus:border-brand focus:outline-none"
                        />
                      </div>

                      <div>
                        <label className="mb-1 block text-[11px] font-medium text-muted">
                          Seat / Fare Class
                        </label>
                        <input
                          type="text"
                          value={item.leg.fare_tier || ""}
                          onChange={(e) => updateLegField(idx, "fare_tier", e.target.value)}
                          placeholder="Optional"
                          className="w-full rounded-lg border border-line bg-surface px-2.5 py-1.5 text-xs text-ink focus:border-brand focus:outline-none"
                        />
                      </div>

                      <div>
                        <label className="mb-1 block text-[11px] font-medium text-muted">
                          Departure (YYYY-MM-DDTHH:MM)
                        </label>
                        <input
                          type="text"
                          value={item.leg.departure_local || ""}
                          onChange={(e) => updateLegField(idx, "departure_local", e.target.value)}
                          className="w-full rounded-lg border border-line bg-surface px-2.5 py-1.5 font-mono text-xs text-ink focus:border-brand focus:outline-none"
                        />
                      </div>

                      <div>
                        <label className="mb-1 block text-[11px] font-medium text-muted">
                          Arrival (YYYY-MM-DDTHH:MM)
                        </label>
                        <input
                          type="text"
                          value={item.leg.arrival_local || ""}
                          onChange={(e) => updateLegField(idx, "arrival_local", e.target.value)}
                          className="w-full rounded-lg border border-line bg-surface px-2.5 py-1.5 font-mono text-xs text-ink focus:border-brand focus:outline-none"
                        />
                      </div>

                      <div>
                        <label className="mb-1 block text-[11px] font-medium text-muted">
                          Carrier Support Email
                        </label>
                        <input
                          type="text"
                          value={item.leg.support_email || ""}
                          onChange={(e) => updateLegField(idx, "support_email", e.target.value)}
                          placeholder="Optional"
                          className="w-full rounded-lg border border-line bg-surface px-2.5 py-1.5 text-xs text-ink focus:border-brand focus:outline-none"
                        />
                      </div>
                    </div>
                  </div>
                ))}
              </div>

              {error && (
                <div className="rounded-xl border border-missed/40 bg-missed-tint px-3.5 py-2.5 text-xs font-medium text-missed">
                  {error}
                </div>
              )}

              <div className="flex items-center justify-between pt-2">
                <button
                  type="button"
                  onClick={() => {
                    setPreview(null);
                    setEditableItems([]);
                    setError("");
                  }}
                  className="rounded-full border border-line bg-canvas px-4 py-2 text-xs font-semibold text-ink transition hover:bg-pill"
                >
                  Back to Upload
                </button>
                <button
                  type="button"
                  onClick={handleConfirmSave}
                  disabled={saving}
                  className="inline-flex items-center gap-2 rounded-full bg-coral px-5 py-2.5 text-sm font-bold text-white shadow-xs transition hover:bg-coral-hover disabled:opacity-60"
                >
                  {saving && <Loader2 className="h-4 w-4 animate-spin" />}
                  {saving
                    ? "Saving to Your Trip..."
                    : `Confirm & Save ${editableItems.length} Stop(s)`}
                </button>
              </div>
            </div>
          )}
        </div>
      </div>
    </div>
  );
}