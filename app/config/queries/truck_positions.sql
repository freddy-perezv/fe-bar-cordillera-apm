-- Last reported GNSS position per truck + current risk band (for the map)
WITH last AS (
  SELECT truck_id, max_by(lat, event_ts) AS lat, max_by(lon, event_ts) AS lon, max(event_ts) AS last_seen
  FROM fe_bar_cordillera.silver.telemetry_clean
  WHERE event_date >= (SELECT max(event_date) FROM fe_bar_cordillera.silver.telemetry_clean) - INTERVAL 2 DAYS
  GROUP BY truck_id)
SELECT s.truck_id, s.pit_id, s.risk_band, s.risk_score, l.lat, l.lon, l.last_seen, h.current_status
FROM fe_bar_cordillera.gold.failure_risk_scores s
JOIN fe_bar_cordillera.gold.truck_health_snapshot h ON s.truck_id = h.truck_id
LEFT JOIN last l ON l.truck_id = s.truck_id
WHERE s.is_latest
