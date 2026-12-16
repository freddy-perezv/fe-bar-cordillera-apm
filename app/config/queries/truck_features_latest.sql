-- @param truck_id STRING = T001
-- Latest feature vector for a truck (sent to the real-time apm-failure-risk endpoint)
SELECT * EXCEPT (label, hours_to_failure, next_failure_mode, split, obs_count_24h)
FROM fe_bar_cordillera.ml.truck_features_hourly
WHERE truck_id = :truck_id
ORDER BY hour_ts DESC LIMIT 1
