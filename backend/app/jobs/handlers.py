"""Job handlers. Imported once at startup so they register themselves."""

from sqlalchemy.orm import Session

from app.jobs.registry import register
from app.services import monitoring


@register("ml.train_model")
def train_model(payload: dict, session: Session) -> dict:
    run = monitoring.train_and_evaluate(session, payload.get("user_id"), payload.get("params"))
    m = run.metrics["methods"]
    return {"model_run_id": run.id, "version": run.version, "mlflow_run_id": run.mlflow_run_id,
            "isolation_forest_f1": m["isolation_forest"]["f1"], "rules_engine_f1": m["rules_engine"]["f1"]}


@register("monitoring.run_detection")
def run_detection(payload: dict, session: Session) -> dict:
    return monitoring.run_detection(session, payload.get("user_id"), int(payload.get("window_days", 30)))
