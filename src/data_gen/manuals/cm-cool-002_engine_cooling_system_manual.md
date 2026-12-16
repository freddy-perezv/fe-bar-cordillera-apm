# Engine Cooling System Manual: Ultra-Class Haul Trucks
Document ID: CM-COOL-002 | Revision: B | Owner: Reliability Engineering | Classification: Internal (synthetic)
> Fictional note: all content in this manual is synthetic, written for a RAG demo about the fictional customer Cordillera Minerals, and does not describe real equipment, companies or sites.

## 1. Scope and Purpose

### 1.1 Scope
This manual covers the engine coolant circuit, radiator core, fan drive and fan clutch, thermostat, coolant sampling and coolant analysis, and the effects of the 3,100 m operating altitude. It applies to trucks T001 to T060 at Pit Norte, Pit Sur and Pit Este.

### 1.2 Coolant Temperature Limits
The limits below are identical to the reference table in CM-COND-006, Section 2.1.

| Signal | Column | Normal | Warning | Alarm |
|---|---|---|---|---|
| Engine coolant temperature | engine_coolant_temp_c | 80–95 °C | > 98 °C (sustained 30 min) | > 105 °C |

Readings of 400 °C or higher are sensor spikes, not real temperatures. See CM-COND-006, Section 4.

### 1.3 Typical Precursor
Cooling degradation normally shows as a gradual temperature climb over 24 to 96 hours, and the climb is worse when the truck is loaded. The failure code is `cooling_degradation`. Mean unplanned repair time is 10 hours. A planned repair caught early takes about 50 % of that time.

## 2. Safety

### 2.1 Pressurised Hot Coolant
Coolant at operating temperature is under pressure and can scald. Before opening the pressure cap:
1. Stop the engine and let the coolant fall below 60 °C.
2. Rotate the cap to the first stop and allow the pressure to vent completely.
3. Remove the cap fully, keeping your face away from the opening.

Wear a face shield and gloves for every step.

### 2.2 Isolation Near the Fan
The fan and fan drive can move while the engine is being cranked. Apply LOTO at the starter before working near the fan, and keep hands clear of the blades (see CM-SAF-008, Section 2).

## 3. Diagnosing Temperature Rise

### 3.1 Diagnostic Steps
1. Pull the 24-hour trend of `engine_coolant_temp_c`. Separate loaded, empty and parked phases.
2. Compare the truck with the fleet baseline for the same ambient band. Ambient temperature moves the normal band; a hot afternoon raises readings by a fraction of the ambient rise.
3. With the engine cold, check the coolant level in the expansion tank.
4. Inspect the radiator core for dust (Section 4).
5. Check fan clutch engagement (Section 5) and thermostat opening (Section 6).
6. Take a coolant sample for analysis (Section 7).

### 3.2 Decision Table

| Observation | Likely cause | Next action |
|---|---|---|
| Gradual climb over days, worse when loaded | Radiator fouling or fan slip | Clean the core and test the fan clutch |
| Sudden step with coolant level low | External leak | Pressure-test the circuit and repair |
| Engine never reaches 80 °C | Thermostat stuck open | Replace thermostat |
| Temperature climbs within minutes of load | Thermostat stuck closed | Replace thermostat |
| Reading of 400 °C or higher | Sensor glitch | Verify with a handheld probe; raise a `sensor_fault` ticket |

### 3.3 Escalation
- Above 98 °C sustained for 30 minutes: warning. Inspect within the current shift.
- Above 105 °C: alarm. Move the truck out of loaded haul to cool. Raise a priority 2 work order.

## 4. Radiator Fouling with Dust
Dust from haul roads builds up on the outer faces of the core. Inspect the core at every 500-hour PM and after any heavy dust event. Clean with low-pressure compressed air (below 2 bar) blown from the fan side, against normal airflow, so that dust is pushed out. Do not use high-pressure washers, because they bend fins. If more than 10 % of the core fin area is bent flat, repair or replace the core.

## 5. Fan Clutch

### 5.1 Function and Symptoms
The fan clutch engages above a set temperature to pull more air through the core. A slipping clutch shows as coolant temperature climbing under load while fan speed stays low, and as a change in fan noise.

### 5.2 Test
With the engine warm and at rated speed, measure fan speed with a handheld tachometer. A fan speed below the value on the test card at engagement indicates slip. Replace the clutch if slip is confirmed.

## 6. Thermostat
The thermostat has a nominal opening band of 80–84 °C. A thermostat stuck closed causes the temperature to climb quickly under load. A thermostat stuck open means the engine never reaches its normal band. Replace the thermostat in either case, and record the failure against `cooling_degradation` if the temperature trend was also rising.

## 7. Coolant Analysis

### 7.1 Sampling
Take a coolant sample every 250 engine hours and at each 500-hour PM. Label the sample with truck ID, engine hours and date.

### 7.2 Parameters and Action Rules

| Parameter | Target | Action |
|---|---|---|
| Glycol concentration | About 50 % | Below 45 %: top up or replace coolant |
| Iron | Trend-based | Rise of more than 50 % between consecutive samples: inspect for corrosion |
| Chloride | Low | Above 100 ppm: investigate the source of contamination |
| pH | Above 7.5 | Below 7.5: additive depletion; plan a coolant change |

Do not mix coolant types. Record each sample result against the truck and attach the lab report to the work order.

## 8. High-Altitude Effects
At about 3,100 m the atmospheric pressure is roughly 70 % of sea-level pressure, so water boils at about 90 °C with no pressure in the system. The pressure cap is therefore critical. Use only the altitude-rated cap listed in the parts specification, and never fit a sea-level cap. Thinner air also rejects less heat from the core, which makes fouling more damaging than it would be at sea level. Compare readings with the fleet baseline at the same altitude, not with sea-level data sheets.

## 9. Records
Record failure code `cooling_degradation`, actual repair hours, the coolant sample ID and the pressure cap part fitted, where applicable. These records are used to update the mean-repair figures in CM-WO-007.
