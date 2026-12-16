-- @param truck_id STRING = T001
-- Hourly sensor means + risk score for the last 7 days of data (one truck)
SELECT f.hour_ts, f.coolant_mean_1h AS coolant_c, f.hyd_press_mean_1h AS hyd_press_bar,
       f.trans_temp_mean_1h AS trans_temp_c, f.brake_temp_mean_1h AS brake_temp_c,
       f.vibration_mean_1h AS vibration_rms, r.risk_score
FROM fe_bar_cordillera.ml.truck_features_hourly f
LEFT JOIN fe_bar_cordillera.ml.risk_scores_hourly r ON r.truck_id = f.truck_id AND r.hour_ts = f.hour_ts
WHERE f.truck_id = :truck_id
  AND f.hour_ts > (SELECT max(hour_ts) FROM fe_bar_cordillera.ml.truck_features_hourly) - INTERVAL 7 DAYS
ORDER BY f.hour_ts
