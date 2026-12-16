-- Monthly Population Stability Index of the champion risk score
SELECT month, psi_risk_score, mean_risk_score, status, psi_hyd_press_z_24h, psi_coolant_z_24h
FROM fe_bar_cordillera.ml.risk_score_drift_monthly ORDER BY month
