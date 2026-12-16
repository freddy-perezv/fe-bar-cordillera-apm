-- Weekly physical availability per pit + fleet (metric view)
SELECT `Week` AS week, `Pit` AS pit, MEASURE(`Physical Availability`) AS availability,
       MEASURE(`Unplanned Down Hours`) AS unplanned_down_hours
FROM fe_bar_cordillera.gold.apm_fleet_availability
GROUP BY ALL ORDER BY week, pit
