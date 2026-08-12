import type { CareGapFlagRead } from "../types/api";

export function CareGapList({ flags }: { flags: CareGapFlagRead[] }) {
  if (flags.length === 0) {
    return <p className="empty-state">No care gaps flagged for this patient.</p>;
  }

  return (
    <div className="care-gap-list">
      {flags.map((flag) => (
        <div key={flag.id} className={`care-gap-item ${flag.severity}`}>
          <div className="title">{flag.title}</div>
          <div className="explanation">{flag.explanation}</div>
        </div>
      ))}
    </div>
  );
}
