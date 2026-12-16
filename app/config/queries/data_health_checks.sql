-- Latest result per SLA / data-health check
SELECT `check` AS check_name, max_by(value, checked_at) AS value, max_by(rule, checked_at) AS rule,
       max_by(pass, checked_at) AS pass, max(checked_at) AS checked_at
FROM fe_bar_cordillera.ops.data_health_checks GROUP BY `check` ORDER BY pass, check_name
