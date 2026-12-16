# Brake System and Retarding Standard Operating Procedure: Ultra-Class Haul Trucks
Document ID: CM-BRAKE-004 | Revision: B | Owner: Reliability Engineering | Classification: Internal (synthetic)
> Fictional note: all content in this manual is synthetic, written for a RAG demo about the fictional customer Cordillera Minerals, and does not describe real equipment, companies or sites.

## 1. Scope and Purpose

### 1.1 Scope
This SOP covers the oil-cooled disc service brakes, the retarder, brake temperature monitoring and operator guidance for downhill haul ramps and empty returns on trucks T001 to T060. It applies at Pit Norte, Pit Sur and Pit Este, where the haul ramps run at altitude and the descents are long.

### 1.2 Brake Temperature Limits
The limits below are identical to the reference table in CM-COND-006, Section 2.1.

| Signal | Column | Normal | Warning | Alarm |
|---|---|---|---|---|
| Brake temperature | brake_temp_c | 120–240 °C (up to 260 °C on downhill) | > 280 °C | > 320 °C |

### 1.3 Typical Precursor
Brake fade develops as brake temperature rises during downhill runs and empty returns. Operators often respond by slowing down, which is visible in the speed trace. The failure code is `brake_fade`. Mean unplanned repair time is 12 hours. A planned repair caught early takes about 50 % of that time.

## 2. Why Brakes Fade
Descending a long ramp converts the truck's potential energy into heat in the brake discs. As brake temperature rises, friction material and oil film behaviour change, and the braking torque available for a given pedal input falls. This loss of torque is brake fade. Empty trucks descending a ramp still generate high brake heat, because the braking demand is set by the grade and speed, not by the load alone. Heat is removed by the brake cooling oil circuit, so a fouled cooler or a low cooling oil level shortens the margin before fade.

## 3. Retarder Use

### 3.1 Principle
The retarder is the primary speed control on a long descent. It absorbs energy without heating the service brakes. The service brakes are used for final stopping and for holding the truck.

### 3.2 Operating Rules
1. Before a descent, select the gear and retarder setting specified for the ramp in the site haul plan.
2. On ramps of 8 % grade or steeper, engage the retarder before the descent begins and keep the truck within the posted speed limit.
3. Do not stack the service brakes on top of the retarder to hold speed. If the retarder is at its set level and the speed is still rising, reduce the speed by lowering the retarder setting only after checking the route ahead.
4. Use the service brakes firmly for the final stop, then hold the truck in place with the park brake.

## 4. Brake Temperature Monitoring
Brake temperature is monitored from telemetry as `brake_temp_c`. Review the trend for each downhill phase separately from the flat-haul phases, because the normal band is higher on downhill. A brake temperature that stays above 260 °C on a downhill is above the normal band and should be reviewed in the shift handover.

## 5. Operator Guidance

### 5.1 Before a Loaded Descent
- Check the brake temperature display at the top of the ramp. Note the value.
- Confirm the retarder is available and set as required by the haul plan.
- Confirm the ramp is clear and the road is in good condition (see CM-TYRE-009, Section 4).

### 5.2 During a Descent
- If brake temperature reaches the warning level (above 280 °C), reduce speed, use the retarder fully and avoid repeated service brake applications.
- If brake temperature reaches the alarm level (above 320 °C), stop the truck at the first safe place off the ramp, on level ground. Do not stop on the ramp.

### 5.3 After an Alarm Stop
- Keep the engine running only as long as needed to hold the air and brake supply.
- Apply the park brake and chock the wheels before leaving the cab.
- Let the brakes cool. Do not spray water on hot discs, because the thermal shock can crack them.
- Report the stop to the shift supervisor. Raise a work order for brake inspection.

## 6. Brake Cooling Oil Circuit
The oil-cooled disc brakes rely on a closed cooling oil circuit with a cooler and a filter. At each PM, check the cooling oil level with the truck on level ground and the oil at operating temperature. Contaminated or discoloured oil points to seal wear in the brake housing and must be investigated before the oil is replaced. A blocked cooler reduces heat removal and is a common cause of early fade.

## 7. Safety
- Brake discs and housings can exceed 200 °C after a descent. Do not touch them until they have cooled, and mark the area when it is hot.
- Before working on brakes, apply LOTO and wheel chocks as set out in CM-SAF-008, Section 2.
- Never work under a truck whose body is raised without the mechanical prop in place.

## 8. Escalation
- Brake temperature above 280 °C: warning. Brief the operator and review the trend.
- Brake temperature above 320 °C: alarm. Stop the truck safely, let it cool, and raise a priority 2 work order.
- If the truck has lost braking response, raise a priority 1 work order and remove the truck from service immediately.

## 9. Records
Record failure code `brake_fade`, actual repair hours, the brake temperature trace reference and the cooling oil sample ID where taken. These records feed the mean-repair figures used in CM-WO-007.
