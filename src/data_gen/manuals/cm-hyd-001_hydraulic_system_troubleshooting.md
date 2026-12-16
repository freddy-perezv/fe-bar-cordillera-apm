# Hydraulic System Troubleshooting: Ultra-Class Haul Trucks
Document ID: CM-HYD-001 | Revision: C | Owner: Reliability Engineering | Classification: Internal (synthetic)
> Fictional note: all content in this manual is synthetic, written for a RAG demo about the fictional customer Cordillera Minerals, and does not describe real equipment, companies or sites.

## 1. Scope and Purpose

### 1.1 Scope
This manual covers the hoist, steering supply and brake-supply hydraulic circuits on the 60 ultra-class rigid haul trucks (T001 to T060) working at Pit Norte, Pit Sur and Pit Este, at about 3,100 m above sea level. It describes how to diagnose pressure drops, locate leaks, inspect hoses and check accumulators. Other systems are covered in their own documents: cooling (CM-COOL-002), transmission (CM-TRANS-003), brakes (CM-BRAKE-004) and condition-monitoring limits (CM-COND-006).

### 1.2 Pressure Limits
The limits below are identical to the reference table in CM-COND-006, Section 2.1.

| Signal | Column | Normal | Warning | Alarm |
|---|---|---|---|---|
| Hydraulic pressure (hoist/steering supply) | hydraulic_pressure_bar | 200–245 bar | < 185 bar | < 170 bar |

A reading of exactly -999 bar is a sensor fault sentinel, not a real pressure. Handle it as described in CM-COND-006, Section 4.

### 1.3 Typical Precursor
Hydraulic leaks usually show 24 to 96 hours of gradual pressure decay before a hose, fitting or seal fails. The failure code is `hydraulic_leak`. Mean unplanned repair time is 14 hours. When the leak is caught early and repaired as a planned job, the repair takes about 50 % of those hours.

## 2. Safety

### 2.1 Stored Energy
Hoist cylinders and accumulators keep stored energy with the engine off. Before opening any hydraulic line, complete these steps in order:

1. Lower the body onto the frame rest and park the truck on a level surface.
2. Stop the engine, turn the key off, apply the park brake and chock the front and rear wheels on both sides.
3. Apply lockout/tagout (LOTO) as defined in CM-SAF-008, Section 2.
4. Wait at least 15 minutes for accumulator bleed-down.
5. Open the service bleed valve and confirm the gauge reads zero before loosening any fitting.

### 2.2 Hot Oil
Hydraulic oil at operating temperature can exceed 70 °C. Let the circuit cool before opening it, and wear a face shield and heat-resistant gloves when you do.

### 2.3 Prohibited Actions
- Never work under a raised body that is not held by its mechanical prop.
- Never check for a leak with a bare hand. Use a card or a piece of cardboard, because pressurised oil can penetrate skin and cause an injection injury.

## 3. Diagnosing a Pressure Drop

### 3.1 Confirm the Trend
A single low sample is not a diagnosis. Review the 24-hour trend of `hydraulic_pressure_bar` for the truck and compare it with the fleet baseline for the same haul phase (loaded, empty or parked). Rule out a sentinel value first (CM-COND-006, Section 4).

### 3.2 Diagnostic Steps
1. Compare the truck's pressure trace with the baseline at the same haul phase.
2. Check the reservoir level on the sight glass with the engine at warm idle.
3. Inspect for external leaks at the hoist manifold, the steering cylinder ports and the accumulator charging valve.
4. Connect a calibrated gauge to the supply test port. Record pressure at idle and at full steering lock.
5. Match the observation to the likely cause:

| Observation | Likely cause | Next action |
|---|---|---|
| Pressure falls over several days; reservoir low | External leak | Locate and repair (Section 4) |
| Pressure falls only during hoist cycles | Internal leak in hoist valve or cylinder seal | Pressure-test the cylinder and plan repair |
| Low at idle, normal under load | Accumulator precharge loss | Check precharge (Section 5) |
| Scatter widens and pressure falls | Pump wear or air in suction line | Inspect suction line and inlet seal |
| Reading is -999 | Sensor fault | Verify with gauge; raise a `sensor_fault` ticket |

### 3.3 Escalation
- Below 185 bar: warning. Schedule an inspection within the current shift.
- Below 170 bar: alarm. Take the truck out of loaded haul and move it to the maintenance bay. Raise a priority 2 work order. If steering response is degraded, raise priority 1 instead.

## 4. Leak Repair and Hose Inspection

### 4.1 Locating a Leak
Clean the suspect area with a degreaser and let it dry. Run the circuit at idle, then cycle the hoist through a short stroke, and inspect again. Mark the leak point. Fluid often travels along a hose and appears several fittings away from the true source.

### 4.2 Hose Replacement Criteria
Replace the hose when any of the following is true:
- The outer cover is abraded down to the reinforcement.
- The hose shows a bulge, a kink or a flattened section.
- A fitting weeps after a torque check.
- The hose rubs against a frame member, a brake line or an exhaust component.
- The hose has reached the service date on its tag, as set by Reliability Engineering.

Torque fittings to the value on the repair card. Do not reuse crimped fittings.

### 4.3 Return to Service
Refill to the full mark, bleed air from the circuit by cycling the hoist and steering through full travel, and recheck the reservoir level. Confirm pressure is within 200–245 bar at idle before release.

## 5. Accumulator Checks

### 5.1 Precharge Check
At each 500-hour PM, bleed the hydraulic side to zero and check the nitrogen precharge with the accumulator gauge. Precharge must be within 5 % of the value on the accumulator data plate. Recharge or replace any accumulator outside that band.

### 5.2 Checks After Leak Repair
Check precharge after any repair that opened the accumulator circuit. A precharge loss often appears as low pressure at idle with normal pressure under load.

## 6. Records
Record failure code `hydraulic_leak` for unplanned repairs, together with actual repair hours, parts used and a reference to the pressure trace. Planned repairs use the same code with the planned flag set. These fields feed the mean-repair figures used in CM-WO-007.
