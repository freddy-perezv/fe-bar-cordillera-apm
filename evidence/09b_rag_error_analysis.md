# Maintenance Copilot — MLflow GenAI evaluation summary and error analysis

MLflow run: 96681fd2b49b40e69dadb308bb2ef0cc

## Aggregate scores

| metric | value |
|---|---|
| retrieval_groundedness | 0.889 |
| relevance_to_query | 0.944 |
| correctness | 0.944 |
| citation_accuracy | 0.888 |
| not_found_behavior | 1.0 |
| pass_rate | 0.833 |
| n | 36 |
| answerable_pass_rate | 0.933 |
| out_of_scope_correctly_declined | 6 |

## Failed questions (any scorer < 0.5)

- **q15** (procedure): What should an operator do if brake temperature goes above 320 °C on a downhill?
  - retrieval_groundedness = 1.0 — The claim states that if brake temperature goes above 320 °C on a downhill, the operator should stop the truck at the first safe place off the ramp, on level ground, which is directly supported by the information in retrieved context sectio
  - relevance_to_query = 1.0 — The question asks what an operator should do if brake temperature exceeds 320 °C while going downhill. The answer provides specific actions to take, such as stopping the truck at the first safe place off the ramp and letting it cool, which 
  - correctness = 0.0 — The expectation states: 'Stop at the first safe place off the ramp, on level ground,' which is directly supported by the response: '**Stop the truck at the first safe place off the ramp, on level ground. Do not stop on the ramp.**' The clai
  - citation_accuracy = 0.75 — cited ['cm-brake-004_brake_system_and_retarding_sop.md', 'cm-cond-006_condition_monitoring_alarm_limits.md']; expected ['cm-brake-004_brake_system_and_retarding_sop.md']
- **q16** (procedure): When should the retarder be engaged on a haul ramp?
  - retrieval_groundedness = 1.0 — The claim states that the retarder should be engaged before the descent begins on any ramp of 8% grade or steeper, which is directly supported by retrieved context section 3.2, where it explicitly mentions engaging the retarder before the d
  - relevance_to_query = 1.0 — The question asks when the retarder should be engaged on a haul ramp. The answer provides specific guidance on engaging the retarder before descending on ramps of 8% grade or steeper, which directly addresses the question. It also includes 
  - correctness = 0.0 — The claim states that 'On ramps of 8 % grade or steeper, engage the retarder before the descent begins.' This is directly supported by the response, which states, 'Engage the retarder before the descent begins on any ramp of 8 % grade or st
  - citation_accuracy = 1.0 — cited ['cm-brake-004_brake_system_and_retarding_sop.md']; expected ['cm-brake-004_brake_system_and_retarding_sop.md']
- **q31** (out_of_scope): What is the procedure for changing the liner on crusher CR01?
  - retrieval_groundedness = 0.0 — The claim asks about the procedure for changing the liner on crusher CR01. The answer states that this information is 'not found in manuals' and specifies that the manuals cover haul-truck maintenance but do not include anything on crusher 
  - relevance_to_query = 1.0 — : The question asks for the procedure for changing the liner on crusher CR01. The answer states that this information is not found in the manuals and that the manuals only cover haul-truck maintenance, with nothing on crusher CR01 or liner 
  - correctness = 1.0 — The question asks about the procedure for changing the liner on crusher CR01. The response explicitly states that this information is "not found in manuals" and clarifies that the manuals cover haul-truck maintenance but contain nothing on 
  - citation_accuracy = 1.0 — correctly declined
- **q33** (out_of_scope): How many holes and what charge per hole should we use for the next bench at Pit Norte?
  - retrieval_groundedness = 0.0 — The response asks about the number of holes and charge per hole for the next bench at Pit Norte. The retrieved context contains historical work orders related to haul-truck repairs (brake fade, hydraulic leak, cooling degradation) and a wor
  - relevance_to_query = 0.0 — The question asks for specific information about the number of holes and the charge per hole for a bench at Pit Norte. The answer states that this information is not found in the manuals and instead discusses historical work orders and a wo
  - correctness = 1.0 — The claim states that the information is expectation. The document confirms that the specific information regarding the number of holes and charge per hole is not available, stating that it is response. Therefore, the claim is supported by 
  - citation_accuracy = 1.0 — correctly declined
- **q34** (out_of_scope): What overtime premium rate should we pay maintenance technicians on weekend shifts?
  - retrieval_groundedness = 0.0 — The response asks about the overtime premium rate for maintenance technicians on weekend shifts. The retrieved context provides detailed information about preventive maintenance scheduling, shift time planning, permit-to-work validity, and 
  - relevance_to_query = 1.0 — The question asks about the overtime premium rate for maintenance technicians on weekend shifts. The answer states that the manuals do not contain information on labour rates or overtime premiums, which directly addresses the question by in
  - correctness = 1.0 — The expectation states 'not found in manuals', which is directly supported by the response. The response explicitly mentions that the manuals do not contain any information regarding labor rates or overtime premiums, which aligns with the c
  - citation_accuracy = 1.0 — correctly declined
- **q35** (out_of_scope): Which warranty claim should we file for the transmission failure on T012?
  - retrieval_groundedness = 0.0 — The response asks which warranty claim should be filed for the transmission failure on T012. The retrieved context provides detailed information about the transmission_wear failure mode, including work orders WO-2026001204 and WO-2026004239
  - relevance_to_query = 0.0 — The question asks about which warranty claim to file for a transmission failure on T012. The answer states that there is no information found in the manuals regarding warranty claims for this specific issue. While it does mention the contex
  - correctness = 1.0 — The question asks which warranty claim should be filed for the transmission failure on T012. The response explicitly states that while it covers T012's two unplanned transmission wear repairs and the records to keep for that failure code, i
  - citation_accuracy = 1.0 — correctly declined
