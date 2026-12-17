"""Job handlers. Imported once at startup so they register themselves."""

from sqlalchemy.orm import Session

from app.jobs.registry import register
from app.models.cases import Investigation
from app.services import case_history, documents, monitoring


@register("ml.train_model")
def train_model(payload: dict, session: Session) -> dict:
    run = monitoring.train_and_evaluate(session, payload.get("user_id"), payload.get("params"))
    m = run.metrics["methods"]
    return {"model_run_id": run.id, "version": run.version, "mlflow_run_id": run.mlflow_run_id,
            "isolation_forest_f1": m["isolation_forest"]["f1"], "rules_engine_f1": m["rules_engine"]["f1"]}


@register("monitoring.run_detection")
def run_detection(payload: dict, session: Session) -> dict:
    return monitoring.run_detection(session, payload.get("user_id"), int(payload.get("window_days", 30)))


@register("documents.ingest")
def ingest_document(payload: dict, session: Session) -> dict:
    return documents.process_document(session, int(payload["document_id"]))


@register("documents.retention_purge")
def retention_purge(payload: dict, session: Session) -> dict:
    return documents.purge_expired(session)


@register("case_history.index")
def index_case_history(payload: dict, session: Session) -> dict:
    inv = session.get(Investigation, int(payload["investigation_id"]))
    return {"indexed": bool(inv and case_history.index_case(session, inv))}


@register("agent.investigate")
def agent_investigate(payload: dict, session: Session) -> dict:
    from app.agent.runner import execute_run

    return execute_run(session, int(payload["run_id"]))
