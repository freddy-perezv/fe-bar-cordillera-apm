"""Framework-agnostic training core (no Spark / MLflow imports) so it can be unit-tested locally and
reused by the Databricks job notebook (src/jobs/04_train_failure_model.py), which adds MLflow logging."""
from __future__ import annotations

import lightgbm as lgb
import numpy as np
import pandas as pd
from sklearn.impute import SimpleImputer
from sklearn.linear_model import LogisticRegression
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler

from .features import feature_columns
from .metrics import event_metrics, pr_auc, precision_recall_at, threshold_at_precision

LGBM_PARAMS = dict(
    n_estimators=800, learning_rate=0.02, num_leaves=63, min_child_samples=150, subsample=0.8,
    subsample_freq=1, colsample_bytree=0.6, reg_lambda=1.0, random_state=42, verbose=-1,
)


def fit_lgbm(train: pd.DataFrame, val: pd.DataFrame, params: dict | None = None) -> lgb.LGBMClassifier:
    cols = feature_columns()
    pos = max(train["label"].mean(), 1e-6)
    model = lgb.LGBMClassifier(**{**LGBM_PARAMS, **(params or {})}, scale_pos_weight=float((1 - pos) / pos) ** 0.5)
    model.fit(train[cols], train["label"], eval_set=[(val[cols], val["label"])], eval_metric="average_precision",
              callbacks=[lgb.early_stopping(60, verbose=False)])
    return model


def fit_logreg(train: pd.DataFrame):
    cols = feature_columns()
    model = make_pipeline(SimpleImputer(strategy="median"), StandardScaler(),
                          LogisticRegression(max_iter=2000, C=0.5, class_weight="balanced"))
    model.fit(train[cols], train["label"])
    return model


def predict(model, df: pd.DataFrame) -> np.ndarray:
    return model.predict_proba(df[feature_columns()])[:, 1]


def evaluate(model, val: pd.DataFrame, test: pd.DataFrame, failures: pd.DataFrame, precision_target: float = 0.8) -> dict:
    """Threshold chosen on validation at the precision target, then applied unchanged to test."""
    pv, pt = predict(model, val), predict(model, test)
    thr, vprec, vrec = threshold_at_precision(val["label"].values, pv, precision_target)
    tprec, trec = precision_recall_at(test["label"].values, pt, thr)
    # recall@80%P measured directly on test as well (oracle threshold) for transparency
    _, oprec, orec = threshold_at_precision(test["label"].values, pt, precision_target)
    scored = test[["truck_id", "hour_ts"]].assign(score=pt)
    ev = event_metrics(scored, failures, thr)
    return {
        "val_pr_auc": pr_auc(val["label"], pv),
        "test_pr_auc": pr_auc(test["label"], pt),
        "alert_threshold": thr,
        "val_precision_at_thr": vprec, "val_recall_at_thr": vrec,
        "test_precision_at_thr": tprec, "test_recall_at_thr": trec,
        "test_recall_at_80_precision": orec, "test_precision_at_oracle_thr": oprec,
        "test_event_recall": ev["event_recall"],
        "test_actionable_event_recall_24h": ev["actionable_event_recall"],
        "test_median_lead_time_hours": ev["median_lead_time_hours"],
        "test_false_alarm_rate_per_truck_week": ev["false_alarm_rate_per_truck_week"],
        "test_events_evaluated": ev["events_evaluated"],
        "test_events_detected": ev["events_detected"],
        "test_alert_episodes": ev["alert_episodes"],
        "test_false_alarm_episodes": ev["false_alarm_episodes"],
        "_per_event": ev["per_event"],
    }


def shap_top_drivers(model: lgb.LGBMClassifier, df: pd.DataFrame, k: int = 3) -> pd.DataFrame:
    """Exact TreeSHAP contributions via LightGBM pred_contrib (log-odds units). Returns top-k by |SHAP|
    with direction, which is what planners see as 'why is this truck at risk'."""
    cols = feature_columns()
    contrib = model.booster_.predict(df[cols], pred_contrib=True)[:, :-1]
    order = np.argsort(-np.abs(contrib), axis=1)[:, :k]
    out = {}
    for j in range(k):
        idx = order[:, j]
        out[f"driver_{j + 1}"] = np.array(cols)[idx]
        out[f"driver_{j + 1}_shap"] = contrib[np.arange(len(df)), idx].round(4)
        out[f"driver_{j + 1}_value"] = df[cols].values[np.arange(len(df)), idx].round(3)
    return pd.DataFrame(out, index=df.index)
