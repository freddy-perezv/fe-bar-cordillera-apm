-- Governed KPI layer: fleet physical availability, utilisation, throughput, reliability.
-- Source of truth for the App KPI tiles, the AI/BI dashboard and the Genie Agent.
CREATE OR REPLACE VIEW ${catalog}.gold.apm_fleet_availability
WITH METRICS
LANGUAGE YAML
AS $$
version: 1.1
source: ${catalog}.gold.fleet_availability_daily
comment: "Haul-truck fleet availability KPIs (Cordillera Minerals, synthetic). Physical availability = (calendar - planned - unplanned maintenance hours) / calendar hours."
dimensions:
  - name: Date
    expr: date
    comment: "UTC calendar day"
    synonyms: ["day", "fecha", "dia"]
  - name: Week
    expr: DATE_TRUNC('WEEK', date)
    synonyms: ["semana"]
  - name: Month
    expr: DATE_TRUNC('MONTH', date)
    synonyms: ["mes"]
  - name: Pit
    expr: pit_id
    comment: "PIT_NORTE, PIT_SUR or PIT_ESTE"
    synonyms: ["site", "mine pit", "rajo", "tajo", "fase"]
  - name: Truck
    expr: truck_id
    comment: "Haul truck asset id T001-T060"
    synonyms: ["haul truck", "camion", "camión", "equipo", "asset", "CAEX"]
measures:
  - name: Calendar Hours
    expr: SUM(calendar_hours)
  - name: Available Hours
    expr: SUM(available_hours)
  - name: Planned Down Hours
    expr: SUM(planned_down_hours)
    synonyms: ["planned downtime", "detención programada"]
  - name: Unplanned Down Hours
    expr: SUM(unplanned_down_hours)
    synonyms: ["unplanned downtime", "breakdown hours", "detención no programada", "horas de falla"]
  - name: Physical Availability
    expr: SUM(available_hours) / SUM(calendar_hours)
    comment: "Share of calendar time the truck was not in maintenance"
    synonyms: ["availability", "fleet availability", "disponibilidad", "disponibilidad física", "DF"]
    format: {type: percentage, decimal_places: {type: exact, places: 1}}
  - name: Operating Hours
    expr: SUM(operating_hours)
    synonyms: ["horas operativas", "engine hours"]
  - name: Utilization of Availability
    expr: SUM(operating_hours) / NULLIF(SUM(available_hours), 0)
    synonyms: ["utilization", "use of availability", "utilización", "UEBD"]
    format: {type: percentage, decimal_places: {type: exact, places: 1}}
  - name: Tons Delivered
    expr: SUM(tons_delivered)
    comment: "Tonnes dumped at the primary crushers (sum of payload on dump events)"
    synonyms: ["tons moved", "tonnage", "tonelaje", "toneladas movidas"]
  - name: Haul Cycles
    expr: SUM(haul_cycles)
    synonyms: ["cycles", "ciclos"]
  - name: Major Failures
    expr: SUM(major_failures)
    comment: "Major unplanned failures (hydraulic leak, cooling degradation, transmission wear, brake fade)"
    synonyms: ["breakdowns", "failures", "fallas", "fallas mayores"]
  - name: MTBF Hours
    expr: SUM(operating_hours) / NULLIF(SUM(major_failures), 0)
    comment: "Mean time between major failures, operating hours"
    synonyms: ["MTBF", "mean time between failures", "tiempo medio entre fallas"]
  - name: Trucks
    expr: COUNT(DISTINCT truck_id)
    synonyms: ["fleet size", "number of trucks", "flota"]
$$;
