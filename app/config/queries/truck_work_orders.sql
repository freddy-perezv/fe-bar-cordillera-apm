-- @param truck_id STRING = T001
-- Open and recent work orders for one truck (CMMS, silver)
SELECT wo_id, wo_type, priority, status, failure_code, opened_ts, closed_ts, due_ts, duration_hours, parts_cost_usd
FROM fe_bar_cordillera.silver.work_orders_clean
WHERE truck_id = :truck_id
ORDER BY CASE WHEN status IN ('in_progress', 'scheduled') THEN 0 ELSE 1 END, opened_ts DESC
LIMIT 12
