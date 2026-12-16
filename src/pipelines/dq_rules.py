"""Data-quality rules shared by the Spark Declarative Pipeline (silver expectations), the quality gate
and the unit tests. Single source of truth: change a rule here and both the pipeline and tests follow.

Rules apply AFTER unit normalisation (degF -> degC, psi -> bar) and timestamp normalisation to UTC.
"""

TELEMETRY_RULES = {
    "valid_truck_id": "truck_id IS NOT NULL AND truck_id RLIKE '^T[0-9]{3}$'",
    "valid_event_ts": "event_ts IS NOT NULL",
    "coolant_in_range": "engine_coolant_temp_c BETWEEN -20 AND 130",
    "hydraulic_in_range": "hydraulic_pressure_bar BETWEEN 20 AND 400",
    "transmission_in_range": "transmission_oil_temp_c BETWEEN -20 AND 160",
    "brake_in_range": "brake_temp_c BETWEEN -20 AND 600",
    "vibration_in_range": "vibration_rms BETWEEN 0 AND 50",
    "payload_in_range": "payload_tons BETWEEN 0 AND 400",
    "speed_in_range": "speed_kph BETWEEN 0 AND 80",
}

# python equivalents used by unit tests (pandas) - must mirror the SQL above
TELEMETRY_RANGES = {
    "engine_coolant_temp_c": (-20, 130),
    "hydraulic_pressure_bar": (20, 400),
    "transmission_oil_temp_c": (-20, 160),
    "brake_temp_c": (-20, 600),
    "vibration_rms": (0, 50),
    "payload_tons": (0, 400),
    "speed_kph": (0, 80),
}

WORK_ORDER_DROP_RULES = {
    "valid_wo_id": "wo_id IS NOT NULL",
    "valid_truck_id": "truck_id RLIKE '^T[0-9]{3}$'",
    "valid_wo_type": "wo_type IN ('preventive', 'corrective', 'inspection')",
    "non_negative_cost": "parts_cost_usd >= 0 AND labor_hours >= 0",
    "valid_opened_ts": "opened_ts IS NOT NULL",
}
WORK_ORDER_WARN_RULES = {
    "closed_after_opened": "closed_ts IS NULL OR closed_ts >= opened_ts",
    "closed_status_has_close_ts": "status <> 'closed' OR closed_ts IS NOT NULL",
}

PSI_TO_BAR = 1 / 14.5038


def f_to_c(x):
    return (x - 32.0) * 5.0 / 9.0
