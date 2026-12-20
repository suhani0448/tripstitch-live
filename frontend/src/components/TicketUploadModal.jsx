import { useState } from "react";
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

const TRAVEL_MODES = ["train", "flight", "bus", "hotel"];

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
  const [inputTab, setInputTab] = useState("pdf"); // "pdf" | "text"
  const [selectedFile, setSelectedFile] = useState(null);
  const [rawText, setRawText] = useState("");
  const [parsing, setParsing] = useState(false);
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState("");
  const [preview, setPreview] = useState(null);
  const [editableItems, setEditableItems] = useState([]);

  async function handleParse(event) {
    event.preventDefault();
    setError("");

    if (inputTab === "pdf" && !selectedFile) {
      setError("Please select a ticket PDF file first.");
      return;
    }
    if (inputTab === "text" && !rawText.trim()) {
      setError("Please paste confirmation text first.");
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
        setError("No travel legs could be extracted from that document.");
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
      setError(err.message || "Could not parse ticket.");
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
      setError("At least one leg is required to save.");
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
      setError(err.message || "Failed to save legs.");
    } finally {
      setSaving(false);
    }
  }

  const totalRedactions = preview?.redaction_counts
    ? Object.values(preview.redaction_counts).reduce((sum, n) => sum + Number(n || 0), 0)
    : 0;

  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center bg-slate-950/80 p-4 backdrop-blur-sm">
      <div className="flex max-h-[90vh] w-full max-w-3xl flex-col overflow-hidden rounded-2xl border border-slate-800 bg-slate-900 shadow-2xl">
        {/* Header */}
        <div className="flex items-center justify-between border-b border-slate-800 px-6 py-4">
          <div>
            <h2 className="text-lg font-semibold text-white">
              Add Ticket Leg — Parse & Discard
            </h2>
            <p className="text-xs text-slate-400">Target trip: {tripTitle}</p>
          </div>
          <button
            type="button"
            onClick={onClose}
            className="rounded-lg p-1.5 text-slate-400 transition hover:bg-slate-800 hover:text-white"
          >
            <X className="h-5 w-5" />
          </button>
        </div>

        {/* Body */}
        <div className="flex-1 overflow-y-auto p-6">
          <div className="mb-5 flex items-start gap-2.5 rounded-xl border border-emerald-500/30 bg-emerald-500/10 p-3 text-xs text-emerald-200">
            <ShieldCheck className="mt-0.5 h-4 w-4 shrink-0 text-emerald-400" />
            <span>
              <strong>Zero-PNR Guarantee:</strong> Uploaded PDFs are read strictly in RAM and
              discarded immediately. Passenger names, PNRs, phone numbers, and card digits are
              stripped before AI extraction.
            </span>
          </div>

          {!preview ? (
            <form onSubmit={handleParse} className="space-y-4">
              <div className="grid grid-cols-2 gap-2 rounded-xl bg-slate-950 p-1 text-sm">
                <button
                  type="button"
                  onClick={() => {
                    setInputTab("pdf");
                    setError("");
                  }}
                  className={`flex items-center justify-center gap-2 rounded-lg py-2 font-medium transition ${
                    inputTab === "pdf"
                      ? "bg-slate-800 text-white"
                      : "text-slate-400 hover:text-slate-200"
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
                  className={`flex items-center justify-center gap-2 rounded-lg py-2 font-medium transition ${
                    inputTab === "text"
                      ? "bg-slate-800 text-white"
                      : "text-slate-400 hover:text-slate-200"
                  }`}
                >
                  <FileText className="h-4 w-4" />
                  Paste Confirmation Text
                </button>
              </div>

              {inputTab === "pdf" ? (
                <label className="flex cursor-pointer flex-col items-center justify-center rounded-xl border-2 border-dashed border-slate-700 bg-slate-950/60 px-6 py-10 text-center transition hover:border-emerald-500/60">
                  <Upload className="mb-3 h-8 w-8 text-emerald-400" />
                  <span className="text-sm font-medium text-white">
                    {selectedFile ? selectedFile.name : "Click to choose a ticket PDF (max 5 MB)"}
                  </span>
                  <span className="mt-1 text-xs text-slate-400">
                    Try any synthetic file from sample_data/tickets/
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
                  placeholder="Paste flight, train, bus, or hotel confirmation SMS/email text here..."
                  className="w-full rounded-xl border border-slate-700 bg-slate-950 p-3 text-sm text-white placeholder-slate-500 focus:border-emerald-500 focus:outline-none"
                />
              )}

              {error && (
                <div className="rounded-xl border border-rose-500/40 bg-rose-500/10 px-3 py-2.5 text-xs text-rose-300">
                  {error}
                </div>
              )}

              <div className="flex justify-end gap-3 pt-2">
                <button
                  type="button"
                  onClick={onClose}
                  className="rounded-xl border border-slate-700 px-4 py-2 text-sm text-slate-300 hover:bg-slate-800"
                >
                  Cancel
                </button>
                <button
                  type="submit"
                  disabled={parsing}
                  className="flex items-center gap-2 rounded-xl bg-emerald-500 px-5 py-2 text-sm font-semibold text-slate-950 transition hover:bg-emerald-400 disabled:opacity-60"
                >
                  {parsing && <Loader2 className="h-4 w-4 animate-spin" />}
                  {parsing ? "Redacting & Parsing..." : "Parse Preview"}
                </button>
              </div>
            </form>
          ) : (
            <div className="space-y-4">
              {/* Privacy & Cache Status Strip */}
              <div className="flex flex-wrap items-center gap-2 text-xs">
                <span className="inline-flex items-center gap-1.5 rounded-full border border-emerald-500/40 bg-emerald-500/10 px-3 py-1 text-emerald-300">
                  <CheckCircle2 className="h-3.5 w-3.5" />
                  {totalRedactions} personal item(s) scrubbed before AI
                </span>
                {preview.cache_hit && (
                  <span className="inline-flex items-center gap-1 rounded-full border border-sky-500/40 bg-sky-500/10 px-3 py-1 text-sky-300">
                    Redis File-Hash Cache Hit (0 LLM tokens used)
                  </span>
                )}
              </div>

              {preview.warnings?.length > 0 && (
                <div className="rounded-xl border border-amber-500/40 bg-amber-500/10 p-3 text-xs text-amber-200">
                  <strong>Parser Notes:</strong> {preview.warnings.join(" • ")}
                </div>
              )}

              {/* Editable Extracted Legs */}
              <div className="space-y-4">
                {editableItems.map((item, idx) => (
                  <div
                    key={item.key}
                    className="rounded-xl border border-slate-800 bg-slate-950/80 p-4"
                  >
                    <div className="mb-3 flex items-center justify-between gap-2">
                      <div className="flex items-center gap-2">
                        <span className="text-xs font-semibold uppercase tracking-wider text-slate-400">
                          Extracted Leg #{idx + 1}
                        </span>
                        {item.is_duplicate && (
                          <span className="inline-flex items-center gap-1 rounded-full border border-amber-500/40 bg-amber-500/15 px-2.5 py-0.5 text-[11px] font-medium text-amber-300">
                            <AlertTriangle className="h-3 w-3" />
                            Duplicate detected (will update existing leg)
                          </span>
                        )}
                      </div>
                      {editableItems.length > 1 && (
                        <button
                          type="button"
                          onClick={() => removeLeg(idx)}
                          className="rounded-lg p-1 text-slate-400 hover:bg-slate-800 hover:text-rose-400"
                          title="Remove leg"
                        >
                          <Trash2 className="h-4 w-4" />
                        </button>
                      )}
                    </div>

                    <div className="grid grid-cols-1 gap-3 sm:grid-cols-3">
                      <div>
                        <label className="mb-1 block text-[11px] text-slate-400">Mode</label>
                        <select
                          value={item.leg.mode}
                          onChange={(e) => updateLegField(idx, "mode", e.target.value)}
                          className="w-full rounded-lg border border-slate-700 bg-slate-900 px-2.5 py-1.5 text-xs text-white"
                        >
                          {TRAVEL_MODES.map((m) => (
                            <option key={m} value={m}>
                              {m.toUpperCase()}
                            </option>
                          ))}
                        </select>
                      </div>

                      <div>
                        <label className="mb-1 block text-[11px] text-slate-400">Carrier</label>
                        <input
                          type="text"
                          value={item.leg.carrier_name || ""}
                          onChange={(e) => updateLegField(idx, "carrier_name", e.target.value)}
                          className="w-full rounded-lg border border-slate-700 bg-slate-900 px-2.5 py-1.5 text-xs text-white"
                        />
                      </div>

                      <div>
                        <label className="mb-1 block text-[11px] text-slate-400">
                          Service / Flight #
                        </label>
                        <input
                          type="text"
                          value={item.leg.service_number || ""}
                          onChange={(e) => updateLegField(idx, "service_number", e.target.value)}
                          className="w-full rounded-lg border border-slate-700 bg-slate-900 px-2.5 py-1.5 text-xs text-white"
                        />
                      </div>

                      <div>
                        <label className="mb-1 block text-[11px] text-slate-400">Origin Code</label>
                        <input
                          type="text"
                          value={item.leg.origin_code || ""}
                          onChange={(e) => updateLegField(idx, "origin_code", e.target.value)}
                          className="w-full rounded-lg border border-slate-700 bg-slate-900 px-2.5 py-1.5 text-xs text-white"
                        />
                      </div>

                      <div>
                        <label className="mb-1 block text-[11px] text-slate-400">
                          Destination Code
                        </label>
                        <input
                          type="text"
                          value={item.leg.destination_code || ""}
                          onChange={(e) => updateLegField(idx, "destination_code", e.target.value)}
                          className="w-full rounded-lg border border-slate-700 bg-slate-900 px-2.5 py-1.5 text-xs text-white"
                        />
                      </div>

                      <div>
                        <label className="mb-1 block text-[11px] text-slate-400">Fare Tier</label>
                        <input
                          type="text"
                          value={item.leg.fare_tier || ""}
                          onChange={(e) => updateLegField(idx, "fare_tier", e.target.value)}
                          placeholder="Optional"
                          className="w-full rounded-lg border border-slate-700 bg-slate-900 px-2.5 py-1.5 text-xs text-white"
                        />
                      </div>

                      <div>
                        <label className="mb-1 block text-[11px] text-slate-400">
                          Departure Local (YYYY-MM-DDTHH:MM)
                        </label>
                        <input
                          type="text"
                          value={item.leg.departure_local || ""}
                          onChange={(e) => updateLegField(idx, "departure_local", e.target.value)}
                          className="w-full rounded-lg border border-slate-700 bg-slate-900 px-2.5 py-1.5 text-xs text-white"
                        />
                      </div>

                      <div>
                        <label className="mb-1 block text-[11px] text-slate-400">
                          Arrival Local (YYYY-MM-DDTHH:MM)
                        </label>
                        <input
                          type="text"
                          value={item.leg.arrival_local || ""}
                          onChange={(e) => updateLegField(idx, "arrival_local", e.target.value)}
                          className="w-full rounded-lg border border-slate-700 bg-slate-900 px-2.5 py-1.5 text-xs text-white"
                        />
                      </div>

                      <div>
                        <label className="mb-1 block text-[11px] text-slate-400">
                          Verified Support Email
                        </label>
                        <input
                          type="text"
                          value={item.leg.support_email || ""}
                          onChange={(e) => updateLegField(idx, "support_email", e.target.value)}
                          placeholder="Optional"
                          className="w-full rounded-lg border border-slate-700 bg-slate-900 px-2.5 py-1.5 text-xs text-white"
                        />
                      </div>
                    </div>
                  </div>
                ))}
              </div>

              {error && (
                <div className="rounded-xl border border-rose-500/40 bg-rose-500/10 px-3 py-2.5 text-xs text-rose-300">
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
                  className="rounded-xl border border-slate-700 px-4 py-2 text-xs font-medium text-slate-300 hover:bg-slate-800"
                >
                  Back to Upload
                </button>
                <button
                  type="button"
                  onClick={handleConfirmSave}
                  disabled={saving}
                  className="flex items-center gap-2 rounded-xl bg-emerald-500 px-5 py-2 text-sm font-semibold text-slate-950 transition hover:bg-emerald-400 disabled:opacity-60"
                >
                  {saving && <Loader2 className="h-4 w-4 animate-spin" />}
                  {saving
                    ? "Saving & Calculating Buffers..."
                    : `Confirm & Save ${editableItems.length} Leg(s)`}
                </button>
              </div>
            </div>
          )}
        </div>
      </div>
    </div>
  );
}