-- Governance tax: governance/DQ/monitoring compute as % of total product compute (system.billing.usage)
SELECT category, dbus, usd_list, share_of_total, method
FROM fe_bar_cordillera.ops.governance_cost_report ORDER BY dbus DESC
