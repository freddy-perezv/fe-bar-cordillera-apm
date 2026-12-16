-- Governed cost & reliability layer. All USD values derive from config/business_assumptions.yml
-- (assumptions; simulated, to be validated in pilot with customer baseline).
CREATE OR REPLACE VIEW ${catalog}.gold.apm_downtime_cost
WITH METRICS
LANGUAGE YAML
AS $$
version: 1.1
source: ${catalog}.gold.downtime_cost_by_site
comment: "Monthly unplanned downtime cost, maintenance cost and reliability (MTBF/MTTR) per pit. USD figures are simulated assumptions."
dimensions:
  - name: Month
    expr: month
    synonyms: ["mes", "period"]
  - name: Pit
    expr: pit_id
    synonyms: ["site", "rajo", "tajo"]
measures:
  - name: Unplanned Down Hours
    expr: SUM(unplanned_down_hours)
    synonyms: ["unplanned downtime", "horas de detención no programada"]
  - name: Unplanned Downtime Cost USD
    expr: SUM(unplanned_downtime_cost_usd)
    comment: "Unplanned down hours x assumed cost per hour (USD 3,500/h assumption)"
    synonyms: ["cost of downtime", "downtime cost", "costo de detención", "lost production cost", "USD at risk"]
    format: {type: currency, currency_code: USD, decimal_places: {type: exact, places: 0}}
  - name: Unplanned Repair Cost USD
    expr: SUM(unplanned_repair_cost_usd)
    synonyms: ["corrective cost", "costo correctivo"]
    format: {type: currency, currency_code: USD, decimal_places: {type: exact, places: 0}}
  - name: Total Unplanned Cost USD
    expr: SUM(total_unplanned_cost_usd)
    synonyms: ["total cost of failures", "costo total de fallas"]
    format: {type: currency, currency_code: USD, decimal_places: {type: exact, places: 0}}
  - name: Maintenance Cost USD
    expr: SUM(parts_cost_usd + labor_cost_usd)
    synonyms: ["maintenance spend", "costo de mantenimiento"]
    format: {type: currency, currency_code: USD, decimal_places: {type: exact, places: 0}}
  - name: Major Failures
    expr: SUM(major_failures)
    synonyms: ["breakdowns", "fallas"]
  - name: MTBF Hours
    expr: SUM(operating_hours) / NULLIF(SUM(major_failures), 0)
    synonyms: ["MTBF", "mean time between failures"]
  - name: MTTR Hours
    expr: SUM(mttr_hours * major_failures) / NULLIF(SUM(CASE WHEN mttr_hours IS NOT NULL THEN major_failures END), 0)
    comment: "Mean time to repair (downtime hours per major failure), failure-weighted"
    synonyms: ["MTTR", "mean time to repair", "tiempo medio de reparación"]
  - name: Tons Delivered
    expr: SUM(tons_delivered)
    synonyms: ["tonelaje"]
  - name: Physical Availability
    expr: 1 - SUM(planned_down_hours + unplanned_down_hours) / SUM(calendar_hours)
    synonyms: ["availability", "disponibilidad"]
    format: {type: percentage, decimal_places: {type: exact, places: 1}}
$$;
