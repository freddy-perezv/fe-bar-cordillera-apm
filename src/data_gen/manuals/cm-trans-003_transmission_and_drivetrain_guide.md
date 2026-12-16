# Transmission and Drivetrain Guide: Ultra-Class Haul Trucks
Document ID: CM-TRANS-003 | Revision: B | Owner: Reliability Engineering | Classification: Internal (synthetic)
> Fictional note: all content in this manual is synthetic, written for a RAG demo about the fictional customer Cordillera Minerals, and does not describe real equipment, companies or sites.

## 1. Scope and Purpose

### 1.1 Scope
This guide covers the transmission, torque converter, clutch packs, driveshafts and frame-mounted drivetrain components on trucks T001 to T060. It explains how to read transmission oil temperature and vibration telemetry, how to interpret oil analysis for wear metals, how to identify clutch slippage and how to diagnose vibration.

### 1.2 Transmission Oil Temperature Limits
The limits below are identical to the reference table in CM-COND-006, Section 2.1.

| Signal | Column | Normal | Warning | Alarm |
|---|---|---|---|---|
| Transmission oil temperature | transmission_oil_temp_c | 75–95 °C | > 100 °C | > 110 °C |

### 1.3 Vibration Limits
| Signal | Column | Normal | Warning | Alarm |
|---|---|---|---|---|
| Vibration RMS (frame/drivetrain) | vibration_rms | 2.0–3.2 mm/s | > 3.5 mm/s | > 4.5 mm/s |

### 1.4 Typical Precursor
Transmission wear develops as a combined rise in transmission oil temperature and vibration RMS. Wear metals in oil analysis rise at the same time. The failure code is `transmission_wear`. Mean unplanned repair time is 36 hours, the longest of the four major failure modes. When the wear is caught early and repaired as a planned job, the repair takes about 50 % of those hours, which is about 18 hours.

## 2. Safety

### 2.1 Hot Oil and Stored Energy
Transmission oil at operating temperature can exceed 80 °C. Before opening a filler, drain or sampling port, park the truck, apply the park brake, chock the wheels and let the oil cool. Follow the isolation steps in CM-SAF-008, Section 2, before working under the truck.

### 2.2 Drivetrain Rotation
Driveshafts can rotate while the engine is running or after a stop, because stored rotational energy takes time to decay. Keep the engine off and the drive locked before any work on driveshafts, universal joints or the transmission mounts.

## 3. Transmission Oil Temperature Diagnosis

### 3.1 Steps
1. Pull the 24-hour trend of `transmission_oil_temp_c` and split it by haul phase (loaded uphill, loaded downhill, empty return and parked).
2. Check the oil level with the engine at warm idle, on level ground, using the dipstick.
3. Inspect the transmission oil cooler fins for dust and mud. Clean them with low-pressure air from the fan side.
4. Check whether the rise coincides with a rise in vibration RMS. If both rise together, go to Section 6 of this guide.
5. Check for clutch slippage (Section 5) if the temperature rise is linked to a specific gear or to a specific load.

### 3.2 Escalation
- Above 100 °C: warning. Inspect within the current shift and sample the oil.
- Above 110 °C: alarm. Move the truck to the maintenance bay. Raise a priority 2 work order.

## 4. Oil Analysis and Wear Metals

### 4.1 Sampling
Take a transmission oil sample every 250 engine hours and at each 500-hour PM. Use the same sampling port and the same method every time, so the trend is comparable.

### 4.2 Wear Metal Action Limits

| Wear metal | Action limit | Typical source |
|---|---|---|
| Iron | 150 ppm | Gears, bearings, shafts |
| Copper | 50 ppm | Bushings and thrust washers |
| Chromium | 15 ppm | Seal and ring wear |
| Aluminium | 20 ppm | Thrust washers and housings |

Any sample above an action limit requires investigation. Independently of absolute values, a rise of more than 50 % in any wear metal between two consecutive samples also triggers investigation, even when the value is still below its action limit. Attach the lab report to the work order and record the sample ID.

## 5. Clutch Slippage

### 5.1 Symptoms
Clutch slippage shows as transmission oil temperature rising under load in a specific gear, with engine speed higher than the ground speed would predict. Operators may also report a delayed or harsh shift.

### 5.2 Test
At the clutch test port, measure clutch pressure at rated engagement. A reading below 90 % of the specification value indicates slippage. Inspect the clutch filter and the valve body if pressure is low. Plan a clutch pack inspection if the low pressure persists after the filter has been replaced.

## 6. Vibration Diagnosis

### 6.1 Measurement Points
Vibration RMS is measured on the frame and drivetrain. Compare readings at the driveshaft bearing support and at the transmission mount with the frame-mounted reference point. The telemetry signal is `vibration_rms`.

### 6.2 Causes and Checks
| Pattern | Likely cause | Check |
|---|---|---|
| Vibration rising with oil temperature | Transmission bearing or gear wear | Oil analysis trend (Section 4) |
| Vibration rising only at speed | Driveshaft imbalance | Check driveshaft balance and dents |
| Vibration rising, with play at a joint | Worn universal joint | Measure joint play and replace if worn |
| Vibration rising, with mount movement | Loose transmission mount | Torque mount bolts to the repair card |

After any universal joint or driveshaft replacement, recheck vibration at the same measurement points during a loaded run.

## 7. Limits Summary and Escalation
- Transmission oil temperature above 100 °C is a warning; above 110 °C is an alarm (Section 1.2).
- Vibration RMS above 3.5 mm/s is a warning; above 4.5 mm/s is an alarm (Section 1.3).
- A combined rise in both signals is the typical transmission wear pattern. Raise a priority 2 work order and plan the repair before the next scheduled PM where possible.

## 8. Records
Record failure code `transmission_wear`, actual repair hours, the oil analysis sample IDs and any clutch pressure readings. These records feed the mean-repair figures used in CM-WO-007.
