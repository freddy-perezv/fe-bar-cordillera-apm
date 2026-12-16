-- Fleet KPIs over the last 30 days of data (governed metric view = same numbers as dashboard & Genie)
SELECT MEASURE(`Physical Availability`) AS availability,
       MEASURE(`Unplanned Down Hours`) AS unplanned_down_hours,
       MEASURE(`Major Failures`) AS major_failures,
       MEASURE(`MTBF Hours`) AS mtbf_hours,
       MEASURE(`Tons Delivered`) AS tons_delivered,
       MEASURE(`Utilization of Availability`) AS utilization
FROM fe_bar_cordillera.gold.apm_fleet_availability
WHERE `Date` > (SELECT max(date) FROM fe_bar_cordillera.gold.fleet_availability_daily) - INTERVAL 30 DAYS
