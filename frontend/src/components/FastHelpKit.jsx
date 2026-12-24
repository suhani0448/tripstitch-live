import { Fragment, useEffect, useState } from "react";
import {
  Check,
  Copy,
  ExternalLink,
  Globe,
  Mail,
  MessageCircle,
  Phone,
  PhoneCall,
  ShieldCheck,
} from "lucide-react";

const DRAFT_BADGE_STYLES = {
  grounded_policy_request: {
    label: "Matches Carrier Policy",
    style: "border-safe/30 bg-safe-tint text-safe",
  },
  late_checkin_notice: {
    label: "Hotel Room Hold",
    style: "border-brand/30 bg-brand/12 text-brand",
  },
  neutral_inquiry: {
    label: "General Help Request",
    style: "border-tight/35 bg-tight-tint text-tight",
  },
};

const CHANNEL_TABS = [
  { id: "whatsapp", label: "WhatsApp / Chat", badge: "Fastest", Icon: MessageCircle },
  { id: "script", label: "30-Sec Counter / Call Script", badge: null, Icon: PhoneCall },
  { id: "email", label: "Written Proof / Refund Email", badge: "Paper Trail", Icon: Mail },
];

const PLACEHOLDER_REGEX = /(\[INSERT [^\]]+\])/g;

function renderHighlightedPlaceholders(text) {
  const parts = String(text || "").split(PLACEHOLDER_REGEX);
  return parts.map((part, idx) =>
    idx % 2 === 1 ? (
      <span
        key={idx}
        className="rounded bg-coral/15 px-1.5 py-0.5 font-mono text-[11px] font-bold text-coral"
      >
        {part}
      </span>
    ) : (
      <Fragment key={idx}>{part}</Fragment>
    )
  );
}

export default function FastHelpKit({ tripId, plan }) {
  const [activeContactIdx, setActiveContactIdx] = useState(0);
  const [activeChannel, setActiveChannel] = useState("whatsapp");
  const [copiedKey, setCopiedKey] = useState("");
  const [copyError, setCopyError] = useState("");

  const items = Array.isArray(plan?.fast_help_kit) ? plan.fast_help_kit : [];

  useEffect(() => {
    setActiveContactIdx(0);
    setActiveChannel("whatsapp");
    setCopiedKey("");
    setCopyError("");
  }, [tripId, plan?.id]);

  if (items.length === 0) return null;

  const selected = items[activeContactIdx] || items[0];
  const badge =
    DRAFT_BADGE_STYLES[selected.draft_type] || DRAFT_BADGE_STYLES.neutral_inquiry;
  const emailDraft = selected.email || null;
  const mailtoHref = emailDraft?.recipient_email
    ? `mailto:${encodeURIComponent(emailDraft.recipient_email)}?subject=${encodeURIComponent(
        emailDraft.subject
      )}&body=${encodeURIComponent(emailDraft.body)}`
    : null;

  async function copyText(text, key) {
    setCopyError("");
    try {
      await navigator.clipboard.writeText(text);
      setCopiedKey(key);
      setTimeout(() => setCopiedKey(""), 2000);
    } catch {
      setCopyError("Could not copy automatically. Please select and copy the text.");
    }
  }

  function handleCopyEmail() {
    if (!emailDraft) return;
    const textToCopy = [
      emailDraft.recipient_email ? `To: ${emailDraft.recipient_email}` : null,
      `Subject: ${emailDraft.subject}`,
      "",
      emailDraft.body,
    ]
      .filter((line) => line !== null)
      .join("\n");
    copyText(textToCopy, `email-${activeContactIdx}`);
  }

  return (
    <section className="rounded-3xl border border-line bg-surface p-6 shadow-xs">
      {/* Section Header */}
      <div className="mb-4 flex flex-wrap items-start justify-between gap-3">
        <div>
          <h2 className="text-sm font-extrabold uppercase tracking-wider text-muted">
            Fast Help Kit ({items.length})
          </h2>
          <p className="mt-0.5 text-xs text-muted">
            Ordered from fastest real-world channel first — use the portal or WhatsApp during a
            live delay, and keep email for written proof.
          </p>
        </div>

        <span className="inline-flex items-center gap-1.5 rounded-full bg-brand/10 px-3 py-1 text-[11px] font-semibold text-brand">
          <ShieldCheck className="h-3.5 w-3.5" />
          Fill in [INSERT YOUR PNR HERE] locally before sending
        </span>
      </div>

      {copyError && (
        <div className="mb-4 rounded-xl border border-missed/40 bg-missed-tint px-3.5 py-2.5 text-xs font-medium text-missed">
          {copyError}
        </div>
      )}

      {/* Contact Switcher (e.g., IndiGo Support + Kochi Transit Hotel) */}
      {items.length > 1 && (
        <div className="mb-4 flex flex-wrap gap-2">
          {items.map((item, idx) => (
            <button
              key={`${item.target_leg_service}-${idx}`}
              type="button"
              onClick={() => {
                setActiveContactIdx(idx);
                setActiveChannel("whatsapp");
              }}
              className={`rounded-xl px-4 py-2 text-xs font-semibold transition ${
                idx === activeContactIdx
                  ? "bg-navy-tint text-navy shadow-2xs"
                  : "border border-line bg-canvas text-muted hover:text-ink"
              }`}
            >
              {item.recipient_name} ({item.target_leg_service})
            </button>
          ))}
        </div>
      )}

      <div className="space-y-4 rounded-2xl border border-line bg-canvas p-5">
        {/* Recipient Summary + Fastest Action: Official Self-Service Portal */}
        <div className="flex flex-wrap items-start justify-between gap-4 border-b border-line pb-4">
          <div>
            <div className="flex flex-wrap items-center gap-2">
              <span className="text-sm font-bold text-ink">
                {selected.recipient_name}{" "}
                <span className="font-mono text-brand">({selected.target_leg_service})</span>
              </span>
              <span
                className={`rounded-full border px-2.5 py-0.5 text-[10px] font-bold ${badge.style}`}
              >
                {badge.label}
              </span>
            </div>

            {selected.portal?.quick_target_label && (
              <p className="mt-1.5 text-xs font-semibold text-ink">
                {selected.portal.quick_target_label}
              </p>
            )}
            {selected.portal?.note && (
              <p className="mt-1 text-xs text-muted">{selected.portal.note}</p>
            )}
          </div>

          <div className="flex flex-wrap items-center gap-2">
            {selected.portal?.url && (
              <a
                href={selected.portal.url}
                target="_blank"
                rel="noopener noreferrer"
                className="inline-flex items-center gap-1.5 rounded-full bg-brand px-4 py-2 text-xs font-bold text-white shadow-2xs transition hover:bg-brand-hover"
              >
                <Globe className="h-3.5 w-3.5" />
                {selected.portal.label}
                <ExternalLink className="h-3.5 w-3.5" />
              </a>
            )}

            {selected.call_script?.tel_href && (
              <a
                href={selected.call_script.tel_href}
                className="inline-flex items-center gap-1.5 rounded-full border border-line bg-surface px-3.5 py-2 text-xs font-semibold text-navy transition hover:border-brand/50 hover:bg-pill"
              >
                <Phone className="h-3.5 w-3.5 text-brand" />
                {selected.call_script.helpline_display}
              </a>
            )}
          </div>
        </div>

        {/* Speed-Ordered Channel Tabs */}
        <div className="flex flex-wrap gap-2">
          {CHANNEL_TABS.map(({ id, label, badge: tabBadge, Icon }) => {
            if (id === "email" && !emailDraft) return null;
            const active = activeChannel === id;
            return (
              <button
                key={id}
                type="button"
                onClick={() => setActiveChannel(id)}
                className={`inline-flex items-center gap-1.5 rounded-xl px-3.5 py-2 text-xs font-semibold transition ${
                  active
                    ? "bg-surface text-ink shadow-xs ring-1 ring-brand/45"
                    : "border border-line bg-canvas text-muted hover:bg-pill hover:text-ink"
                }`}
              >
                <Icon className={`h-3.5 w-3.5 ${active ? "text-brand" : "text-muted"}`} />
                <span>{label}</span>
                {tabBadge && (
                  <span
                    className={`rounded-full px-1.5 py-0.5 text-[10px] font-bold ${
                      id === "whatsapp"
                        ? "bg-safe-tint text-safe"
                        : "bg-pill text-muted"
                    }`}
                  >
                    {tabBadge}
                  </span>
                )}
              </button>
            );
          })}
        </div>

        {/* Tab 1: 1-Tap WhatsApp / Chat Message */}
        {activeChannel === "whatsapp" && selected.whatsapp && (
          <div className="rounded-xl border border-line bg-surface p-4">
            <div className="flex flex-wrap items-center justify-between gap-2 border-b border-line pb-3">
              <div>
                <p className="text-xs font-bold text-ink">
                  {selected.whatsapp.bot_name
                    ? `${selected.whatsapp.bot_name}${
                        selected.whatsapp.phone_display
                          ? ` (${selected.whatsapp.phone_display})`
                          : ""
                      }`
                    : "Short Chat Message"}
                </p>
                <p className="mt-0.5 text-[11px] text-muted">
                  Ready to paste into WhatsApp or live chat — replace the highlighted code before
                  pressing send.
                </p>
              </div>

              <div className="flex flex-wrap items-center gap-2">
                <button
                  type="button"
                  onClick={() =>
                    copyText(selected.whatsapp.message, `wa-${activeContactIdx}`)
                  }
                  className="inline-flex items-center gap-1.5 rounded-full border border-line bg-canvas px-3.5 py-1.5 text-xs font-semibold text-ink transition hover:bg-pill"
                >
                  {copiedKey === `wa-${activeContactIdx}` ? (
                    <>
                      <Check className="h-3.5 w-3.5 text-safe" />
                      Copied!
                    </>
                  ) : (
                    <>
                      <Copy className="h-3.5 w-3.5" />
                      Copy for WhatsApp
                    </>
                  )}
                </button>

                <a
                  href={selected.whatsapp.url}
                  target="_blank"
                  rel="noopener noreferrer"
                  className="inline-flex items-center gap-1.5 rounded-full bg-safe px-4 py-1.5 text-xs font-bold text-white shadow-2xs transition hover:opacity-90"
                >
                  <MessageCircle className="h-3.5 w-3.5" />
                  {selected.whatsapp.label}
                  <ExternalLink className="h-3.5 w-3.5" />
                </a>
              </div>
            </div>

            <pre className="mt-3 whitespace-pre-wrap font-sans text-xs leading-relaxed text-ink">
              {renderHighlightedPlaceholders(selected.whatsapp.message)}
            </pre>
          </div>
        )}

        {/* Tab 2: 30-Second Counter & Call Script */}
        {activeChannel === "script" && selected.call_script && (
          <div className="rounded-xl border border-line bg-surface p-4">
            <div className="flex flex-wrap items-center justify-between gap-2 border-b border-line pb-3">
              <div>
                <p className="text-xs font-bold text-ink">
                  What to Say at the Counter or on the Phone
                </p>
                <p className="mt-0.5 text-[11px] text-muted">
                  3 short points so you can ask clearly without reading a long paragraph.
                </p>
              </div>

              <div className="flex flex-wrap items-center gap-2">
                <button
                  type="button"
                  onClick={() =>
                    copyText(selected.call_script.copy_text, `script-${activeContactIdx}`)
                  }
                  className="inline-flex items-center gap-1.5 rounded-full border border-line bg-canvas px-3.5 py-1.5 text-xs font-semibold text-ink transition hover:bg-pill"
                >
                  {copiedKey === `script-${activeContactIdx}` ? (
                    <>
                      <Check className="h-3.5 w-3.5 text-safe" />
                      Copied!
                    </>
                  ) : (
                    <>
                      <Copy className="h-3.5 w-3.5" />
                      Copy Script
                    </>
                  )}
                </button>

                {selected.call_script.tel_href && (
                  <a
                    href={selected.call_script.tel_href}
                    className="inline-flex items-center gap-1.5 rounded-full bg-brand px-4 py-1.5 text-xs font-bold text-white transition hover:bg-brand-hover"
                  >
                    <PhoneCall className="h-3.5 w-3.5" />
                    {selected.call_script.helpline_label ||
                      `Call ${selected.call_script.helpline_display}`}
                  </a>
                )}
              </div>
            </div>

            <div className="mt-3 grid gap-2.5 sm:grid-cols-3">
              {(selected.call_script.bullets || []).map((bullet) => (
                <div
                  key={bullet.heading}
                  className="rounded-xl border border-line bg-canvas p-3"
                >
                  <p className="text-[11px] font-extrabold uppercase tracking-wider text-brand">
                    {bullet.heading}
                  </p>
                  <p className="mt-1.5 text-xs leading-relaxed text-ink">
                    {bullet.text}
                  </p>
                </div>
              ))}
            </div>
          </div>
        )}

        {/* Tab 3: Written Proof / Refund Email (Secondary Paper Trail) */}
        {activeChannel === "email" && emailDraft && (
          <div className="rounded-xl border border-line bg-surface p-4">
            <div className="flex flex-wrap items-start justify-between gap-3 border-b border-line pb-3">
              <div>
                <p className="text-xs font-bold text-ink">
                  Subject: {emailDraft.subject}
                </p>
                <p className="mt-1 text-[11px] text-muted">
                  To:{" "}
                  <span className="font-medium text-ink">
                    {emailDraft.recipient_email ||
                      "Use carrier support portal or confirm official email before sending"}
                  </span>
                  {emailDraft.cited_policy ? ` • Policy: ${emailDraft.cited_policy}` : ""}
                </p>
              </div>

              <div className="flex flex-wrap items-center gap-2">
                <button
                  type="button"
                  onClick={handleCopyEmail}
                  className="inline-flex items-center gap-1.5 rounded-full border border-line bg-canvas px-3.5 py-1.5 text-xs font-semibold text-ink transition hover:bg-pill"
                >
                  {copiedKey === `email-${activeContactIdx}` ? (
                    <>
                      <Check className="h-3.5 w-3.5 text-safe" />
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
                    className="inline-flex items-center gap-1.5 rounded-full bg-brand px-4 py-1.5 text-xs font-semibold text-white transition hover:bg-brand-hover"
                  >
                    <ExternalLink className="h-3.5 w-3.5" />
                    Open Mail App
                  </a>
                )}
              </div>
            </div>

            <pre className="mt-3 whitespace-pre-wrap font-sans text-xs leading-relaxed text-muted">
              {renderHighlightedPlaceholders(emailDraft.body)}
            </pre>
          </div>
        )}
      </div>
    </section>
  );
}