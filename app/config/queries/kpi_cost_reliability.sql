-- Cost & MTTR KPIs (last full month + whole period), USD figures are simulated assumptions
SELECT MEASURE(`Unplanned Downtime Cost USD`) AS unplanned_downtime_cost_usd,
       MEASURE(`Total Unplanned Cost USD`) AS total_unplanned_cost_usd,
       MEASURE(`MTTR Hours`) AS mttr_hours,
       MEASURE(`Unplanned Down Hours`) AS unplanned_down_hours
FROM fe_bar_cordillera.gold.apm_downtime_cost
WHERE `Month` = (SELECT add_months(max(month), -1) FROM fe_bar_cordillera.gold.downtime_cost_by_site)
