-- Named expectation pass/fail per dataset (pipeline event log, written by the quality gate)
SELECT dataset, expectation, passed_records, failed_records, failure_rate, measured_at
FROM fe_bar_cordillera.ops.dq_expectation_results ORDER BY failed_records DESC, dataset, expectation
