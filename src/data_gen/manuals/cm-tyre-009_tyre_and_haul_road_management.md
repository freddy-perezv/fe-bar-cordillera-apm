# Tyre and Haul Road Management
Document ID: CM-TYRE-009 | Revision: B | Owner: Reliability Engineering | Classification: Internal (synthetic)
> Fictional note: all content in this manual is synthetic, written for a RAG demo about the fictional customer Cordillera Minerals, and does not describe real equipment, companies or sites.

## 1. Scope and Purpose
This manual covers tyre condition and cut classification, inflation practice, haul road maintenance and the effect of ramp grade on brakes and transmissions. It applies to the 60 ultra-class rigid haul trucks (T001 to T060) and to the haul roads at Pit Norte, Pit Sur and Pit Este. Tyre inflation and handling safety is covered in CM-SAF-008, Section 3.

## 2. Tyre Cut Classification
Inspect tyres at each pre-start check and at each 500-hour PM. Classify every cut by its depth and length:

| Class | Description | Action |
|---|---|---|
| A | Superficial cut, less than 25 mm long, with no cord exposed | Record and monitor at each pre-start |
| B | Cut with cord exposed | Repair within 24 hours, or remove the tyre from service |
| C | Cut through to the carcass or belt | Remove the tyre from service immediately |

A cut that is recorded as a Class B or Class C cut raises the minor failure code `tire_cut` on the work order. Record the position, the class, the length and a photograph reference.

## 3. Inflation

### 3.1 Target Pressure
The target cold pressure is printed on the tyre data plate for the truck's tyre specification. Check the pressure with the tyre cold, at the pre-start check and after any tyre repair.

### 3.2 Tolerance
Inflate to within ±3 % of the target cold pressure. A tyre under-inflated beyond the tolerance heats up under load and risks sidewall damage. A tyre over-inflated beyond the tolerance risks the rim and the bead. Inflation must follow the safety rules in CM-SAF-008, Section 3.

### 3.3 Records
Record pressure, the tyre position and the target value at each check. Repeated low readings on one position point to a valve, rim or bead leak and should be raised as a work order, not simply topped up.

## 4. Haul Road Maintenance

### 4.1 Ruts and Surface
- Grade any rut deeper than 150 mm within the shift in which it is found.
- Clear spillage, loose rock and standing water from the travel lane at the end of each shift.
- Maintain a drainage crown across the road so that water runs off to the drains rather than across the surface.
- Apply dust control at the frequency set in the site haul plan. Dust reduces visibility and clogs cooling cores (CM-COOL-002, Section 4).

### 4.2 Berms
Maintain a berm along the outer edge of every ramp and haul road. The berm height must be at least 0.5 times the outer diameter of the largest tyre using the road. Inspect berms after rain and after grading, because both can change their height and profile.

### 4.3 Ramp Grade
The design maximum grade for haul ramps is 10 %. Ramps steeper than the design value, or ramps that have worn into a steeper section, must be reported to the mine planning team at once.

## 5. Effect of Grade on Brakes and Transmission

| Condition | Effect on brakes | Effect on transmission |
|---|---|---|
| Loaded uphill on a steep grade | Little brake heat; brakes hold the truck at the stop | Transmission oil temperature rises under sustained load |
| Loaded downhill on a steep grade | Brake temperature rises quickly; retarder is the primary control | Transmission oil temperature rises during retarding in some gears |
| Empty return downhill | Brake heat is high; operators often slow down, which can mask the trend | Lower load, but gearing and speed still drive the rise |
| Wet or rutted ramp | Longer stopping distance; greater reliance on the retarder and service brakes | Vibration rises with uneven surface |

Each additional percent of downhill grade increases the braking demand. The brake fade behaviour and the operator guidance are set out in CM-BRAKE-004. The transmission temperature and vibration limits are set out in CM-TRANS-003 and the alarm limits are in CM-COND-006.

## 6. Escalation and Records
- A Class C cut, or a Class B cut that is not repaired within 24 hours, is escalated to the planner and raised as a priority 2 work order.
- Haul road defects that affect the stopping distance on a ramp are escalated to the operations supervisor at once.
- Record tyre cuts against the minor code `tire_cut`, and record any haul road defect that contributed to a brake or transmission alarm against the relevant major failure code.
