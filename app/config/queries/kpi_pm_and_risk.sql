-- PM compliance (last 8 weeks) + today's alert workload and USD avoidable (simulated)
WITH pm AS (
  SELECT sum(pm_on_time) / sum(pm_due) AS pm_compliance
  FROM fe_bar_cordillera.gold.pm_compliance_weekly
  WHERE week_start > (SELECT max(week_start) FROM fe_bar_cordillera.gold.pm_compliance_weekly) - INTERVAL 56 DAYS),
r AS (
  SELECT count_if(alert) AS alerts_today, count_if(risk_band = 'medium') AS watchlist_today,
         sum(CASE WHEN alert THEN usd_avoided_if_actioned ELSE 0 END) AS usd_avoidable_today,
         max(score_date) AS score_date, max(model_version) AS model_version
  FROM fe_bar_cordillera.gold.failure_risk_scores WHERE is_latest)
SELECT pm.pm_compliance, r.alerts_today, r.watchlist_today, r.usd_avoidable_today, r.score_date, r.model_version
FROM pm CROSS JOIN r
