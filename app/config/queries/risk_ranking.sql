-- @param pit STRING = ALL
-- Prescriptive ranking: latest risk per truck ordered by USD avoided if actioned (simulated)
SELECT s.priority_rank, s.truck_id, s.pit_id, s.risk_score, s.risk_band, s.likely_failure_mode,
       s.usd_avoided_if_actioned, s.recommended_action, h.current_status, h.pm_overdue_days,
       concat_ws(' · ', collect_list(d.feature_label)) AS top_drivers
FROM fe_bar_cordillera.gold.failure_risk_scores s
JOIN fe_bar_cordillera.gold.truck_health_snapshot h ON s.truck_id = h.truck_id
LEFT JOIN fe_bar_cordillera.gold.failure_risk_drivers d
  ON d.truck_id = s.truck_id AND d.score_date = s.score_date AND d.direction = 'raises_risk'
WHERE s.is_latest AND (:pit = 'ALL' OR s.pit_id = :pit)
GROUP BY ALL
ORDER BY s.priority_rank
LIMIT 20
