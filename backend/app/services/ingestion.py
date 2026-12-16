"""Transaction CSV ingestion and synthetic reference-data loading.

Uploaded CSVs are untrusted: every row is validated, invalid rows are
rejected with a reason (first 50 kept), and valid rows are inserted. Rows
whose external_id already exists are skipped as duplicates.
"""

import hashlib
import io

import pandas as pd
from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session

from app.audit.writer import append_event
from app.data_gen.generator import PATTERNS, SyntheticDataset
from app.models.monitoring import Counterparty, Customer, CustomerProfile, IngestionBatch, Transaction

MAX_CSV_BYTES = 25 * 1024 * 1024
MAX_ROWS = 500_000
REQUIRED_COLUMNS = ["external_id", "customer_ref", "counterparty_ref", "amount", "currency",
                    "timestamp", "direction", "channel", "category"]
OPTIONAL_COLUMNS = ["counterparty_name", "synthetic_anomaly_pattern"]
CHANNELS = {"card", "wire", "ach", "cash"}
DIRECTIONS = {"debit", "credit"}


class IngestionError(ValueError):
    """The file as a whole is unacceptable (wrong format, too large...)."""


def load_reference_data(session: Session, ds: SyntheticDataset) -> dict:
    """Insert synthetic customers, profiles and counterparties (idempotent)."""
    existing = set(session.scalars(select(Customer.external_ref)))
    profiles = ds.profiles.set_index("external_ref")
    added = 0
    for c in ds.customers.to_dict("records"):
        if c["external_ref"] in existing:
            continue
        cust = Customer(**c)
        p = profiles.loc[c["external_ref"]]
        cust.profile = CustomerProfile(
            occupation=p["occupation"], expected_monthly_volume=p["expected_monthly_volume"],
            expected_monthly_txn_count=int(p["expected_monthly_txn_count"]), missing_fields=list(p["missing_fields"]),
        )
        session.add(cust)
        added += 1
    existing_cp = set(session.scalars(select(Counterparty.external_ref)))
    cps = [c for c in ds.counterparties.to_dict("records") if c["external_ref"] not in existing_cp]
    if cps:
        session.execute(insert(Counterparty), cps)
    session.flush()
    return {"customers_added": added, "counterparties_added": len(cps)}


def _validate(df: pd.DataFrame, customer_ids: dict[str, int]) -> tuple[pd.DataFrame, list[dict]]:
    errors: list[dict] = []
    bad = pd.Series(False, index=df.index)

    def reject(mask: pd.Series, msg: str) -> None:
        nonlocal bad
        new = mask & ~bad
        for i in df.index[new][: max(0, 50 - len(errors))]:
            errors.append({"row": int(i) + 2, "external_id": str(df.at[i, "external_id"])[:40], "error": msg})
        bad |= mask

    for col in REQUIRED_COLUMNS:
        reject(df[col].isna() | (df[col].astype(str).str.strip() == ""), f"missing {col}")
    reject(df["external_id"].astype(str).str.len() > 40, "external_id longer than 40 characters")
    reject(df["external_id"].duplicated(keep="first"), "duplicate external_id within file")

    amount = pd.to_numeric(df["amount"], errors="coerce")
    reject(amount.isna() | (amount <= 0) | (amount >= 1e9), "amount must be a number between 0 and 1e9")
    ts = pd.to_datetime(df["timestamp"], errors="coerce", utc=True, format="ISO8601")
    reject(ts.isna(), "timestamp must be ISO-8601")
    reject(~df["currency"].astype(str).str.fullmatch(r"[A-Z]{3}"), "currency must be a 3-letter code")
    reject(~df["direction"].isin(DIRECTIONS), f"direction must be one of {sorted(DIRECTIONS)}")
    reject(~df["channel"].isin(CHANNELS), f"channel must be one of {sorted(CHANNELS)}")
    reject(df["category"].astype(str).str.len() > 40, "category longer than 40 characters")
    reject(~df["customer_ref"].isin(customer_ids.keys()), "unknown customer_ref")
    pattern = df["synthetic_anomaly_pattern"].fillna("").astype(str)
    reject(~pattern.isin(PATTERNS + [""]), "unknown synthetic_anomaly_pattern")

    ok = df[~bad].copy()
    ok["amount"] = amount[~bad].round(2)
    ok["ts"] = ts[~bad]
    ok["pattern"] = pattern[~bad]  # "" means unlabelled; converted to NULL per row below
    return ok, errors


def ingest_transactions_csv(session: Session, content: bytes, filename: str, user_id: int | None) -> IngestionBatch:
    if len(content) > MAX_CSV_BYTES:
        raise IngestionError(f"File exceeds {MAX_CSV_BYTES // (1024 * 1024)} MB")
    sha = hashlib.sha256(content).hexdigest()
    try:
        df = pd.read_csv(io.BytesIO(content), dtype=str, keep_default_na=False, na_values=[""], nrows=MAX_ROWS + 1)
    except (pd.errors.ParserError, UnicodeDecodeError) as exc:
        raise IngestionError(f"Not a readable CSV file: {type(exc).__name__}") from None
    if len(df) > MAX_ROWS:
        raise IngestionError(f"File has more than {MAX_ROWS} rows")
    missing = [c for c in REQUIRED_COLUMNS if c not in df.columns]
    if missing:
        raise IngestionError(f"Missing required columns: {', '.join(missing)}")
    for col in OPTIONAL_COLUMNS:
        if col not in df.columns:
            df[col] = None

    customer_ids = dict(session.execute(select(Customer.external_ref, Customer.id)).all())
    ok, errors = _validate(df, customer_ids)

    # Resolve counterparties, creating unknown ones (name required for those).
    cp_ids = dict(session.execute(select(Counterparty.external_ref, Counterparty.id)).all())
    unknown = ok[~ok["counterparty_ref"].isin(cp_ids.keys())].drop_duplicates("counterparty_ref")
    new_cps = [{"external_ref": str(r.counterparty_ref)[:30],
                "name": str(r.counterparty_name or r.counterparty_ref)[:160], "kind": "business"}
               for r in unknown.itertuples()]
    if new_cps:
        session.execute(insert(Counterparty).on_conflict_do_nothing(index_elements=["external_ref"]), new_cps)
        cp_ids = dict(session.execute(select(Counterparty.external_ref, Counterparty.id)).all())

    batch = IngestionBatch(filename=filename[:255], sha256=sha, row_count=len(df), uploaded_by=user_id)
    session.add(batch)
    session.flush()

    def label(value: object) -> str | None:
        # pandas 3 string columns turn None into NaN, so test explicitly for a non-empty str.
        return value if isinstance(value, str) and value else None

    rows = [{
        "external_id": r.external_id, "customer_id": customer_ids[r.customer_ref],
        "counterparty_id": cp_ids[str(r.counterparty_ref)[:30]], "amount": r.amount, "currency": r.currency,
        "ts": r.ts.to_pydatetime(), "direction": r.direction, "channel": r.channel, "category": r.category,
        "batch_id": batch.id, "is_injected_anomaly": label(r.pattern) is not None, "anomaly_pattern": label(r.pattern),
    } for r in ok.itertuples()]

    inserted = 0
    for i in range(0, len(rows), 5000):
        res = session.execute(
            insert(Transaction).on_conflict_do_nothing(index_elements=["external_id"]).returning(Transaction.id),
            rows[i:i + 5000],
        )
        inserted += len(res.all())
    duplicates = len(rows) - inserted
    if duplicates and len(errors) < 50:
        errors.append({"row": None, "external_id": None, "error": f"{duplicates} rows skipped: external_id already ingested"})

    batch.accepted_count = inserted
    batch.rejected_count = len(df) - inserted
    batch.errors = errors
    append_event(session, event_type="transactions.ingested", entity_type="ingestion_batch", entity_id=batch.id,
                 actor_id=user_id, payload={"filename": batch.filename, "sha256": sha, "rows": len(df),
                                            "accepted": inserted, "rejected": batch.rejected_count})
    session.flush()
    return batch
