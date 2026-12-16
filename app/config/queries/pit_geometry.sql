-- Site geometry for the control-tower map (GeoJSON geometry per feature)
SELECT feature_id, feature_type, name, pit_id, geometry_type, geometry_json
FROM fe_bar_cordillera.silver.pit_geometry
