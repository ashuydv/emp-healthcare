import type { CareGapFlagRead } from "../types/api";

const SEVERITY_LABEL: Record<CareGapFlagRead["severity"], string> = {
  critical: "Critical",
  warning: "Warning",
  info: "Info",
};

export function CareGapBadge({ flag }: { flag: CareGapFlagRead }) {
  return (
    <span className={`badge ${flag.severity}`} title={flag.explanation}>
      {SEVERITY_LABEL[flag.severity]}: {flag.title}
    </span>
  );
}

export function CareGapBadgeRow({ flags }: { flags: CareGapFlagRead[] }) {
  if (flags.length === 0) {
    return <span className="badge info">No gaps flagged</span>;
  }

  return (
    <div className="badge-row">
      {flags.map((flag) => (
        <CareGapBadge key={flag.id} flag={flag} />
      ))}
    </div>
  );
}
