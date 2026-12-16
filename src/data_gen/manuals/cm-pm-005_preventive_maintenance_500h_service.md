# Preventive Maintenance: 500 Engine-Hour Service
Document ID: CM-PM-005 | Revision: C | Owner: Reliability Engineering | Classification: Internal (synthetic)
> Fictional note: all content in this manual is synthetic, written for a RAG demo about the fictional customer Cordillera Minerals, and does not describe real equipment, companies or sites.

## 1. Purpose and Interval

### 1.1 Purpose
This manual defines the 500 engine-hour preventive maintenance (PM) service for the 60 ultra-class rigid haul trucks (T001 to T060). The PM is the planned inspection and service that keeps the four major failure modes (`hydraulic_leak`, `cooling_degradation`, `transmission_wear` and `brake_fade`) detectable before they become unplanned failures.

### 1.2 Interval and Duration
The 500-hour PM is scheduled on a 21-day calendar interval, which corresponds to about 500 engine hours at the fleet's average utilisation. The job takes about 10 hours of workshop time for one truck and is a priority 3 (planned/PM) work order, as defined in CM-WO-007.

## 2. PM Compliance and Due Dates

### 2.1 Due Date
The due date is the last PM completion plus 21 days. The planning system displays it on the truck's maintenance card.

### 2.2 PM Compliance Definition
A PM is compliant when it is completed within the due date plus or minus 72 hours. A PM completed more than 72 hours before the due date, or more than 72 hours after it, is non-compliant. Compliance is reported monthly by truck and by pit.

### 2.3 Overdue PM
A PM becomes overdue when its due date has passed without completion. An overdue PM has these consequences:
- The truck is flagged on the daily planning board as overdue.
- The planner must raise the PM with the maintenance superintendent at the next planning meeting.
- Reliability Engineering's failure-risk model assumes the hazard of a major failure rises by about 6 % per day after the due date. The model is used to rank the truck in the next planning cycle (see CM-WO-007).
- A PM that is still not completed 72 hours after its due date is recorded as non-compliant, even if it is completed later.

## 3. Checklist
Complete each item and initial the card. Any item that cannot be completed must be recorded with the reason and raised as a separate work order.

| No. | Task | Pass criterion |
|---|---|---|
| 1 | Engine oil and filter change | Oil sample taken; filter replaced |
| 2 | Fuel filters | Replaced; no water in the separator |
| 3 | Air filter service | Primary element cleaned or replaced; restriction indicator reset |
| 4 | Coolant sample and radiator core inspection | Sample labelled; core clear of dust (CM-COOL-002, Section 4) |
| 5 | Hydraulic reservoir and accumulator precharge | Level at full mark; precharge within 5 % of data plate (CM-HYD-001, Section 5) |
| 6 | Hose inspection | No hose meets the replacement criteria in CM-HYD-001, Section 4.2 |
| 7 | Transmission oil sample and level | Sample taken; level correct at warm idle |
| 8 | Brake cooling oil level and condition | Level correct; oil not discoloured (CM-BRAKE-004, Section 6) |
| 9 | Tyre condition and pressure | Pressures at target cold; no Class B or Class C cuts (CM-TYRE-009, Section 2) |
| 10 | Lubrication system check | Auto-lubrication cycles complete; no fault codes |
| 11 | Sensor check | Telemetry values valid; no sentinel values in the last 24 h |
| 12 | Structural and suspension bolts | Torque check to the repair card values |

## 4. Procedure

### 4.1 Time Plan
The job is planned as a single 10-hour shift block. Allocate the time as follows:
- 0 to 1 hour: preparation, LOTO and the truck inspection walk-round.
- 1 to 4 hours: fluids, samples and filters.
- 4 to 7 hours: inspections, hoses, accumulators and brake cooling.
- 7 to 9 hours: torque checks, tyre checks and sensor checks.
- 9 to 10 hours: test run, close-out and records.

### 4.2 Steps
1. Confirm the truck is on the planning board for this PM and that the due date has not been passed by more than 72 hours.
2. Park the truck on a level pad, apply LOTO and chock the wheels (CM-SAF-008, Section 2).
3. Complete the checklist items in order, taking samples before any fluid is changed.
4. Perform the test run on a short loaded route, watching the telemetry for the five signals in CM-COND-006, Section 2.1.
5. Close the work order with the actual hours, the checklist sign-off and the sample IDs.

## 5. Records and Handover
The PM work order must carry the checklist sign-off, the actual hours used, the sample IDs and any deferred items. Deferred items are raised as separate work orders and are ranked under CM-WO-007. The completion time is the value used to determine PM compliance under Section 2.2.
