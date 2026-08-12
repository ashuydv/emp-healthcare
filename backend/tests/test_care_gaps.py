from datetime import datetime, timedelta, timezone

from app.models.observation import VitalType
from app.services.care_gaps import (
    VitalReading,
    evaluate_all_rules,
    rule_high_a1c_without_followup,
    rule_missing_weight_history,
    rule_stale_blood_pressure,
)

NOW = datetime(2026, 8, 11, tzinfo=timezone.utc)


def _reading(vital_type: VitalType, value: float, days_ago: int) -> VitalReading:
    return VitalReading(
        vital_type=vital_type,
        value=value,
        effective_datetime=NOW - timedelta(days=days_ago),
    )


class TestStaleBloodPressureRule:
    def test_flags_when_no_bp_reading_exists(self):
        result = rule_stale_blood_pressure([], NOW)

        assert result is not None
        assert result.rule_id == "stale_blood_pressure"
        assert "No blood pressure" in result.title

    def test_flags_when_last_bp_reading_older_than_threshold(self):
        readings = [_reading(VitalType.BLOOD_PRESSURE_SYSTOLIC, 130, days_ago=200)]

        result = rule_stale_blood_pressure(readings, NOW)

        assert result is not None
        assert "200 days ago" in result.explanation

    def test_does_not_flag_when_recent_bp_reading_exists(self):
        readings = [_reading(VitalType.BLOOD_PRESSURE_SYSTOLIC, 120, days_ago=30)]

        result = rule_stale_blood_pressure(readings, NOW)

        assert result is None

    def test_uses_most_recent_reading_when_multiple_exist(self):
        readings = [
            _reading(VitalType.BLOOD_PRESSURE_SYSTOLIC, 150, days_ago=300),
            _reading(VitalType.BLOOD_PRESSURE_SYSTOLIC, 118, days_ago=10),
        ]

        result = rule_stale_blood_pressure(readings, NOW)

        assert result is None

    def test_boundary_exactly_at_threshold_does_not_flag(self):
        readings = [_reading(VitalType.BLOOD_PRESSURE_SYSTOLIC, 120, days_ago=180)]

        result = rule_stale_blood_pressure(readings, NOW)

        assert result is None


class TestHighA1cWithoutFollowupRule:
    def test_flags_high_a1c_with_no_recent_followup(self):
        readings = [_reading(VitalType.A1C, 9.8, days_ago=120)]

        result = rule_high_a1c_without_followup(readings, NOW)

        assert result is not None
        assert result.rule_id == "high_a1c_without_followup"
        assert "9.8%" in result.explanation

    def test_does_not_flag_when_a1c_within_normal_range(self):
        readings = [_reading(VitalType.A1C, 6.5, days_ago=120)]

        result = rule_high_a1c_without_followup(readings, NOW)

        assert result is None

    def test_does_not_flag_high_a1c_within_followup_window(self):
        readings = [_reading(VitalType.A1C, 9.8, days_ago=30)]

        result = rule_high_a1c_without_followup(readings, NOW)

        assert result is None

    def test_does_not_flag_when_no_a1c_readings_exist(self):
        result = rule_high_a1c_without_followup([], NOW)

        assert result is None

    def test_uses_most_recent_a1c_reading(self):
        readings = [
            _reading(VitalType.A1C, 9.9, days_ago=200),
            _reading(VitalType.A1C, 7.0, days_ago=20),
        ]

        result = rule_high_a1c_without_followup(readings, NOW)

        assert result is None


class TestMissingWeightHistoryRule:
    def test_flags_when_no_weight_observation_exists(self):
        readings = [_reading(VitalType.A1C, 6.0, days_ago=10)]

        result = rule_missing_weight_history(readings, NOW)

        assert result is not None
        assert result.rule_id == "missing_weight_history"

    def test_does_not_flag_when_weight_exists(self):
        readings = [_reading(VitalType.WEIGHT, 180, days_ago=10)]

        result = rule_missing_weight_history(readings, NOW)

        assert result is None


class TestEvaluateAllRules:
    def test_returns_multiple_flags_for_patient_with_several_gaps(self):
        readings = [_reading(VitalType.A1C, 10.2, days_ago=150)]

        results = evaluate_all_rules(readings, NOW)
        rule_ids = {r.rule_id for r in results}

        assert "stale_blood_pressure" in rule_ids
        assert "high_a1c_without_followup" in rule_ids
        assert "missing_weight_history" in rule_ids

    def test_returns_empty_list_for_patient_with_no_gaps(self):
        readings = [
            _reading(VitalType.BLOOD_PRESSURE_SYSTOLIC, 118, days_ago=10),
            _reading(VitalType.A1C, 6.1, days_ago=10),
            _reading(VitalType.WEIGHT, 165, days_ago=10),
        ]

        results = evaluate_all_rules(readings, NOW)

        assert results == []
