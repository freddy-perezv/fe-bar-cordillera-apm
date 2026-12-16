"""MLflow pyfunc wrapper served by the `apm-failure-risk` endpoint and used for batch scoring.

Input : one row per truck-hour with the feature columns from src/ml/features.feature_columns()
Output: risk_score (P(major failure within 72 h)), risk_band, likely_failure_mode and top-3 drivers with
        signed contributions (exact TreeSHAP via LightGBM pred_contrib for the champion; coefficient x
        standardised value for the logistic-regression baseline).
"""
from __future__ import annotations

import json

import joblib
import mlflow
import numpy as np
import pandas as pd

from src.ml.explain import likely_failure_mode
from src.ml.features import feature_columns


def contributions(model, X: pd.DataFrame) -> np.ndarray:
    if hasattr(model, "booster_"):
        return model.booster_.predict(X, pred_contrib=True)[:, :-1]
    # sklearn Pipeline(imputer, scaler, logreg)
    imp, sc, lr = model.steps[0][1], model.steps[1][1], model.steps[2][1]
    Z = sc.transform(imp.transform(X))
    return Z * lr.coef_[0]


class CordilleraRiskModel(mlflow.pyfunc.PythonModel):
    def load_context(self, context):
        self.model = joblib.load(context.artifacts["model"])
        with open(context.artifacts["meta"]) as fh:
            self.meta = json.load(fh)
        self.cols = feature_columns()

    def predict(self, context, model_input: pd.DataFrame, params=None) -> pd.DataFrame:
        X = model_input[self.cols].astype(float)
        p = self.model.predict_proba(X)[:, 1]
        thr = float(self.meta["alert_threshold"])
        c = contributions(self.model, X)
        order = np.argsort(-np.abs(c), axis=1)[:, :3]
        rows = np.arange(len(X))
        out = pd.DataFrame({
            "risk_score": p.round(5),
            "risk_band": np.where(p >= thr, "high", np.where(p >= thr * 0.5, "medium", "low")),
        })
        names = np.array(self.cols)
        for j in range(3):
            out[f"driver_{j + 1}"] = names[order[:, j]]
            out[f"driver_{j + 1}_shap"] = c[rows, order[:, j]].round(4)
            out[f"driver_{j + 1}_value"] = X.values[rows, order[:, j]].round(3)
        out["likely_failure_mode"] = [
            likely_failure_mode([r.driver_1, r.driver_2, r.driver_3], [r.driver_1_shap, r.driver_2_shap, r.driver_3_shap])
            for r in out.itertuples()]
        out["model_kind"] = self.meta["kind"]
        return out
