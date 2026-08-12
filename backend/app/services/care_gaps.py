"""Care-gap clinical decision-support rules.

Each rule is a pure function: it takes plain data (lists of observations /
conditions, a reference "now") and returns a `CareGapResult | None`. No
database session, no HTTP, no side effects — this is what makes the rules
independently unit-testable and easy to reason about in isolation from how
the data got there or what happens to the result afterward.

`evaluate_all_rules` is the only place that knows the full list of rules;
adding a new rule means writing a new pure function and adding it to
`_ALL_RULES`, not touching a route handler.
"""

from dataclasses import dataclass
from datetime import datetime, timezone

from app.core.config import get_settings
from app.models.care_gap_flag import CareGapSeverity
from app.models.observation import VitalType
from app.services.fhir_models import ParsedObservation

settings = get_settings()


@dataclass(frozen=True)
class VitalReading:
    """Minimal shape a care-gap rule needs for one observation — decoupled
    from both the ORM `Observation` and `ParsedObservation` so rules can be
    tested with plain data and don't import SQLAlchemy."""

    vital_type: VitalType
    value: float
    effective_datetime: datetime | None


@dataclass(frozen=True)
class CareGapResult:
    rule_id: str
    title: str
    explanation: str
    severity: CareGapSeverity


def _latest_reading(readings: list[VitalReading], vital_type: VitalType) -> VitalReading | None:
    matching = [r for r in readings if r.vital_type == vital_type and r.effective_datetime is not None]
    if not matching:
        return None
    return max(matching, key=lambda r: r.effective_datetime)


def rule_stale_blood_pressure(readings: list[VitalReading], now: datetime) -> CareGapResult | None:
    """Flags patients with no BP reading in `care_gap_bp_stale_days` days
    (default 180) — including patients with no BP reading at all."""
    threshold_days = settings.care_gap_bp_stale_days
    latest = _latest_reading(readings, VitalType.BLOOD_PRESSURE_SYSTOLIC)

    if latest is None:
        return CareGapResult(
            rule_id="stale_blood_pressure",
            title="No blood pressure on record",
            explanation="No blood pressure reading found in the patient's synced history.",
            severity=CareGapSeverity.WARNING,
        )

    days_since = (now - latest.effective_datetime).days
    if days_since > threshold_days:
        return CareGapResult(
            rule_id="stale_blood_pressure",
            title="Blood pressure check overdue",
            explanation=(
                f"Last blood pressure reading was {days_since} days ago "
                f"(threshold: {threshold_days} days)."
            ),
            severity=CareGapSeverity.WARNING,
        )

    return None


def rule_high_a1c_without_followup(readings: list[VitalReading], now: datetime) -> CareGapResult | None:
    """Flags patients whose most recent A1c exceeds
    `care_gap_a1c_high_threshold` (default 9.0%) with no subsequent A1c
    recheck within `care_gap_a1c_followup_days` (default 90) — i.e. an
    elevated reading that hasn't been followed up on."""
    threshold = settings.care_gap_a1c_high_threshold
    followup_days = settings.care_gap_a1c_followup_days

    a1c_readings = sorted(
        (r for r in readings if r.vital_type == VitalType.A1C and r.effective_datetime is not None),
        key=lambda r: r.effective_datetime,
    )
    if not a1c_readings:
        return None

    latest = a1c_readings[-1]
    if latest.value <= threshold:
        return None

    days_since_latest = (now - latest.effective_datetime).days
    if days_since_latest < followup_days:
        # Still within the follow-up window — not yet a gap.
        return None

    return CareGapResult(
        rule_id="high_a1c_without_followup",
        title="Elevated A1c without timely follow-up",
        explanation=(
            f"Most recent A1c was {latest.value}% (threshold: {threshold}%), "
            f"recorded {days_since_latest} days ago with no follow-up A1c since."
        ),
        severity=CareGapSeverity.CRITICAL,
    )


def rule_missing_weight_history(readings: list[VitalReading], now: datetime) -> CareGapResult | None:
    """Flags patients with zero weight observations on record at all —
    a simple completeness check distinct from the staleness-based rules
    above, useful for catching patients who are missing baseline data
    entirely rather than merely overdue for a recheck."""
    has_weight = any(r.vital_type == VitalType.WEIGHT for r in readings)
    if has_weight:
        return None

    return CareGapResult(
        rule_id="missing_weight_history",
        title="No weight on record",
        explanation="No weight observation found in the patient's synced history.",
        severity=CareGapSeverity.INFO,
    )


_ALL_RULES = (
    rule_stale_blood_pressure,
    rule_high_a1c_without_followup,
    rule_missing_weight_history,
)


def evaluate_all_rules(
    readings: list[VitalReading], now: datetime | None = None
) -> list[CareGapResult]:
    reference_time = now or datetime.now(timezone.utc)
    results = []
    for rule in _ALL_RULES:
        result = rule(readings, reference_time)
        if result is not None:
            results.append(result)
    return results


def parsed_observations_to_readings(observations: list[ParsedObservation]) -> list[VitalReading]:
    return [
        VitalReading(
            vital_type=obs.vital_type,
            value=obs.value,
            effective_datetime=obs.effective_datetime,
        )
        for obs in observations
    ]
