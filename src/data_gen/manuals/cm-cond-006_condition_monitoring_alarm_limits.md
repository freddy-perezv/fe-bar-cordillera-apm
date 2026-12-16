# Condition Monitoring: Alarm Limits and Telemetry Reading Guide
Document ID: CM-COND-006 | Revision: D | Owner: Reliability Engineering | Classification: Internal (synthetic)
> Fictional note: all content in this manual is synthetic, written for a RAG demo about the fictional customer Cordillera Minerals, and does not describe real equipment, companies or sites.

## 1. Purpose
This is the reference for alarm limits on the telemetry from the 60 ultra-class rigid haul trucks (T001 to T060). It defines the limits, explains how to read the telemetry, lists the sensor fault sentinels and maps each alarm to a response. The other manuals repeat the same limit values for their own signals. If a value differs, this manual governs.

## 2. Alarm Limits

### 2.1 Reference Table
| Signal | Column | Normal | Warning | Alarm |
|---|---|---|---|---|
| Engine coolant temperature | engine_coolant_temp_c | 80–95 °C | > 98 °C (sustained 30 min) | > 105 °C |
| Hydraulic pressure (hoist/steering supply) | hydraulic_pressure_bar | 200–245 bar | < 185 bar | < 170 bar |
| Transmission oil temperature | transmission_oil_temp_c | 75–95 °C | > 100 °C | > 110 °C |
| Brake temperature | brake_temp_c | 120–240 °C (up to 260 °C on downhill) | > 280 °C | > 320 °C |
| Vibration RMS (frame/drivetrain) | vibration_rms | 2.0–3.2 mm/s | > 3.5 mm/s | > 4.5 mm/s |
| Fuel rate | fuel_rate_lph | 140–300 L/h | +8 % vs. truck baseline at same payload | +15 % |

### 2.2 Applying the Limits
- The alarm level overrides the warning level. A reading above an alarm limit is an alarm, whatever the trend.
- Only the coolant warning has a stated duration. It applies when the reading stays above 98 °C for 30 minutes.
- Fuel rate limits are relative. Compare the truck's fuel rate with its own baseline at the same payload. Do not compare an absolute fuel rate across trucks.

## 3. Reading Telemetry

### 3.1 24-Hour Trends Versus Single Spikes
A single sample that crosses a limit is never an alarm by itself. Look at the 24-hour trend first. A genuine condition shows a rise that persists across the day and is repeated in more than one haul phase. A one-off excursion that returns to the normal band within a short period is a spike, and it should be noted without a work order unless it recurs.

### 3.2 Z-Score Against the Truck Baseline
Each truck is compared with its own history, because each truck has a different offset and a slow drift. For a given signal and haul phase (loaded, empty or parked), compute:

z = (x − μ) / σ

where μ and σ are the mean and standard deviation of the same truck, the same signal and the same haul phase over the previous 30 days.

- A 24-hour rolling median with |z| of 3.0 or more is a watch flag.
- A watch flag that is accompanied by a rising trend over 24 to 96 hours opens a condition review.
- Where a truck has less than 30 days of history, compare it with the fleet baseline for the same haul phase and ambient band, and say so in the review.

### 3.3 Haul Phase
Always compare like with like. Loaded, empty and parked readings have different normal bands. Brake temperature and transmission oil temperature are highest during loaded uphill and empty downhill phases. Fuel rate must be read against payload.

## 4. Sensor Fault Sentinels
Some telemetry values are not real measurements. Recognise them before raising any alarm:

| Pattern | Meaning | Action |
|---|---|---|
| Hydraulic pressure reading of exactly -999 bar | Sensor fault sentinel. The sensor or its wiring is faulty; it is not a pressure. | Verify with a gauge and raise a `sensor_fault` ticket. Do not raise a hydraulic alarm. |
| Engine coolant temperature of 400 °C or higher | Spike or glitch. Engine coolant cannot reach this value in service. | Treat as invalid. Check the sensor. Do not raise a cooling alarm. |

Sentinels are excluded from the z-score baseline. A sentinel in the last 24 hours of data should be noted in the review.

## 5. Precursors and Lead Times
Most major failures are preceded by a detectable precursor in telemetry. About 12 % of failures are sudden and have no precursor, for example a hose burst or rock damage. The table below summarises the typical precursor for each failure mode.

| Failure code | Typical precursor | Typical lead time | Mean unplanned repair | Planned repair (about 50 %) |
|---|---|---|---|---|
| `hydraulic_leak` | Gradual hydraulic pressure decay | 24–96 h | 14 h | about 7 h |
| `cooling_degradation` | Gradual coolant temperature climb, worse when loaded | 24–96 h | 10 h | about 5 h |
| `transmission_wear` | Transmission oil temperature and vibration RMS rise together | Gradual; no fixed lead time in this release | 36 h | about 18 h |
| `brake_fade` | Brake temperature rise on downhill and empty return; operators slow down | Gradual; no fixed lead time in this release | 12 h | about 6 h |

Minor failure codes that are not covered by a precursor model are `tire_cut`, `electrical_fault`, `auto_lube_fault`, `cab_hvac` and `sensor_fault`.

## 6. Alarm Response Map

| Level | Typical response | Work order priority |
|---|---|---|
| Watch flag (z-score) | Review trend within the shift | None until the review concludes |
| Warning | Inspect within the current shift | Priority 3 or 4, as the planner decides |
| Alarm | Remove from loaded haul and inspect | Priority 2 |
| Loss of function (for example steering or braking) | Stop the truck safely | Priority 1 |

## 7. Records
Attach the telemetry trend reference, the baseline window used and the sentinel check result to every condition review. Review outcomes are recorded against the failure code, or as a false alarm, so that the alert precision can be tracked.
