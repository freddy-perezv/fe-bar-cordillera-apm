# Work Order Prioritization Standard Operating Procedure
Document ID: CM-WO-007 | Revision: B | Owner: Reliability Engineering | Classification: Internal (synthetic)
> Fictional note: all content in this manual is synthetic, written for a RAG demo about the fictional customer Cordillera Minerals, and does not describe real equipment, companies or sites.

## 1. Purpose and Scope
This SOP defines how maintenance planners classify, rank and decide on work orders for the 60 ultra-class rigid haul trucks (T001 to T060) at Pit Norte, Pit Sur and Pit Este. It covers the four priority levels, the ranking method, the decision and reason codes, and the audit trail that every decision must leave.

## 2. Priority Definitions

| Priority | Name | Definition | Typical examples |
|---|---|---|---|
| 1 | Emergency | Unplanned failure that has stopped the truck or removed a safety function | Loss of steering or braking; hydraulic failure during haul; hose burst |
| 2 | Urgent | Condition has reached an alarm, or the truck is degraded and must be fixed before the next haul cycle or within the current shift | Coolant above 105 °C; transmission oil above 110 °C; brake temperature above 320 °C |
| 3 | Planned / PM | Scheduled work, including the 500-hour PM and planned repairs of a confirmed condition | 500-hour PM (CM-PM-005); planned hydraulic hose replacement |
| 4 | Inspection | Inspection or condition review without a confirmed fault | Review of a z-score watch flag; sensor check after a sentinel value |

Priority is set on the basis of the condition and the safety effect, not the cost. Any work order that involves a safety function is at least priority 2.

## 3. Ranking Method

### 3.1 Ranking Score
Planners rank open work orders by:

**Ranking score = risk score × cost of downtime**

- **Risk score** is a number from 1 to 5. A score of 1 means no condition signal and no precursor. A score of 3 means a warning, or a watch flag with a rising trend. A score of 5 means an alarm sustained with a confirmed precursor, or loss of a safety function.
- **Cost of downtime** is the expected truck downtime in hours multiplied by the planning default of USD 3,500 per truck-hour. This default is an assumption to be validated in the pilot with the customer's baseline. The expected downtime uses the mean unplanned repair hours for the failure mode (CM-COND-006, Section 5), or the planned hours if the repair can be scheduled early.

### 3.2 Worked Example
A truck shows a transmission oil alarm with a confirmed precursor (risk score 5). The expected unplanned repair is 36 hours, so the downtime cost is 36 × USD 3,500 = USD 126,000. The ranking score is 5 × USD 126,000 = 630,000. A hydraulic watch flag with a risk score of 2 and an expected planned repair of 7 hours has a downtime cost of USD 24,500 and a ranking score of USD 49,000. The transmission work order is ranked first.

### 3.3 Overrides
- Priority 1 work orders are always scheduled first, regardless of score.
- A safety concern overrides the score. The planner must not defer any work that the safety standard (CM-SAF-008) requires.

## 4. Decision Codes and Reason Codes

### 4.1 Decision Codes
Every reviewed work order receives one of three decision codes:
- **APPROVE**: the work is scheduled in the next available window.
- **RESCHEDULE**: the work is approved but moved to a later window, with a new date.
- **DEFER**: the work is not scheduled. It remains open and is re-ranked at the next planning meeting.

### 4.2 Reason Codes

| Reason code | Meaning | Allowed decisions |
|---|---|---|
| `PARTS_UNAVAILABLE` | Required part is not in stock and cannot arrive before the planned window | RESCHEDULE or DEFER |
| `CREW_UNAVAILABLE` | No qualified crew for the job in the window | RESCHEDULE or DEFER |
| `PRODUCTION_PRIORITY` | The truck is needed for a higher-ranked production task; the work is moved to protect output | RESCHEDULE or DEFER, priority 3 or 4 only |
| `RISK_ACCEPTED` | The risk is accepted for a documented period, with sign-off by the maintenance superintendent and the operations manager | DEFER, with a review date |
| `FALSE_ALARM` | The inspection found no fault and the condition review is closed | Closed; no scheduled work |

Use `PARTS_UNAVAILABLE` with RESCHEDULE when the part is expected before the new date. Use DEFER with the same reason when the part is not expected before the next PM. A priority 1 or priority 2 work order cannot be deferred for `PRODUCTION_PRIORITY` or `CREW_UNAVAILABLE`; escalate to the superintendent instead.

## 5. Failure and Minor Codes
Work orders carry one failure code for the major failure modes and may carry a minor code:
- Major: `hydraulic_leak`, `cooling_degradation`, `transmission_wear`, `brake_fade`.
- Minor: `tire_cut`, `electrical_fault`, `auto_lube_fault`, `cab_hvac`, `sensor_fault`.

## 6. Audit Trail
Each decision must leave a record with these fields:
1. Work order ID and truck ID (T001 to T060).
2. Priority, risk score and the downtime estimate used.
3. Ranking score and the rank at the time of decision.
4. Decision code and reason code.
5. Planner name or ID, and the date and time of the decision.
6. For `RISK_ACCEPTED`, the approver names, the review date and the reason for the acceptance.
7. For `FALSE_ALARM`, the inspection result and the sensor check reference.

Records cannot be deleted. A changed decision creates a new entry that refers to the original.

## 7. Planning Cadence
Priority 1 and 2 work is reviewed at every shift handover. Priority 3 and 4 work is ranked at the daily planning meeting. The planner reviews any `DEFER` entry older than seven days and records whether the reason still applies.
