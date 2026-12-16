-- Unity Catalog table lineage within the product catalog (system.access.table_lineage snapshot)
SELECT DISTINCT source, target, entity_type
FROM fe_bar_cordillera.ops.lineage_table_edges
WHERE source LIKE 'fe_bar_cordillera.%' AND target LIKE 'fe_bar_cordillera.%'
ORDER BY target, source
