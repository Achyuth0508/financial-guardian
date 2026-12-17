"""Integration tests against the real Qdrant server (isolated `test_` collections)."""

from datetime import UTC, datetime

import pytest

from app.llm.fake import FakeLLM
from app.llm.provider import set_llm
from app.models.cases import CaseStatus, Investigation
from app.models.documents import Document
from app.models.monitoring import Customer
from app.rag import policy_qa
from app.rag.retrieval import search_case_evidence, search_policies
from app.rag.store import VectorStoreError, ensure_collections, get_client, get_store
from app.services import documents as docsvc


@pytest.fixture
def world(db, make_user):
    admin = make_user("admin", "admin@test.example")
    analyst = make_user("analyst", "a1@test.example")
    other = make_user("analyst", "a2@test.example")
    custs = []
    for ref in ("CUST-A", "CUST-B"):
        c = Customer(external_ref=ref, full_name=ref, segment="retail", country="GB", risk_rating="low",
                     onboarded_at=datetime(2024, 1, 1, tzinfo=UTC))
        db.add(c)
        custs.append(c)
    db.flush()
    inv_a = Investigation(case_ref="FG-A", customer_id=custs[0].id, review_type="TM", title="A", status=CaseStatus.new,
                          priority_score=50, risk_category="elevated", assigned_to=analyst.id)
    inv_b = Investigation(case_ref="FG-B", customer_id=custs[1].id, review_type="TM", title="B", status=CaseStatus.new,
                          priority_score=50, risk_category="elevated", assigned_to=other.id)
    db.add_all([inv_a, inv_b])
    db.commit()
    return {"admin": admin, "analyst": analyst, "other": other, "a": inv_a, "b": inv_b}


def ingest(db, **kw) -> Document:
    doc = docsvc.create_document(db, **kw)
    db.commit()
    docsvc.process_document(db, doc.id)
    db.refresh(doc)
    return doc


POLICY = (b"1 Escalation timeline\n\nEscalated cases must be reviewed by a senior reviewer within 48 hours of escalation.\n\n"
          b"2 Missing information\n\nWhen customer due diligence information is missing the reviewer requests it.")


def test_ingest_stores_vectors_with_metadata_and_chunks_in_postgres(db, world):
    doc = ingest(db, user=world["admin"], filename="esc.txt", data=POLICY, document_type="procedure")
    assert doc.status == "indexed" and doc.chunk_count == 2 and doc.access_scope == "global"
    store = get_store()
    assert store.count("policies") == 2
    pts, _ = get_client().scroll("test_policies", limit=10, with_payload=True)
    p = pts[0].payload
    for key in ("document_id", "document_type", "page_number", "section", "source_name", "access_scope", "chunk_index"):
        assert key in p
    hits = search_policies(db, "how fast must escalated cases be reviewed", min_score=0.1)
    assert hits[0].section == "1 Escalation timeline" and hits[0].source_id == "P1"


def test_relevance_threshold_filters_unrelated_queries(db, world):
    ingest(db, user=world["admin"], filename="esc.txt", data=POLICY, document_type="procedure")
    assert search_policies(db, "football results yesterday", min_score=0.3) == []


def test_metadata_filter_isolates_case_evidence(db, world):
    ingest(db, user=world["analyst"], filename="a.txt", data=b"Wire transfer to Northwind Holdings for equipment invoice 4471.",
           document_type="investigation_evidence", investigation=world["a"])
    ingest(db, user=world["other"], filename="b.txt", data=b"Wire transfer to Northwind Holdings for consulting invoice 9001.",
           document_type="investigation_evidence", investigation=world["b"])
    a_hits = search_case_evidence(db, world["a"], "wire transfer Northwind invoice", min_score=0.0)
    assert a_hits and {h.investigation_id for h in a_hits} == {world["a"].id}
    b_hits = search_case_evidence(db, world["b"], "wire transfer Northwind invoice", min_score=0.0)
    assert {h.investigation_id for h in b_hits} == {world["b"].id}


def test_customer_level_documents_are_shared_only_with_that_customers_cases(db, world):
    ingest(db, user=world["admin"], filename="kyc.txt", data=b"Customer verification record: occupation not provided.",
           document_type="customer_verification", customer_id=world["a"].customer_id)
    assert search_case_evidence(db, world["a"], "customer verification occupation", min_score=0.0)
    assert search_case_evidence(db, world["b"], "customer verification occupation", min_score=0.0) == []


def test_duplicate_upload_same_scope_rejected_other_scope_allowed(db, world):
    data = b"Identical bank statement content for duplicate handling."
    ingest(db, user=world["analyst"], filename="s.txt", data=data, document_type="investigation_evidence", investigation=world["a"])
    with pytest.raises(docsvc.DocumentError) as e:
        docsvc.create_document(db, user=world["analyst"], filename="s2.txt", data=data,
                               document_type="investigation_evidence", investigation=world["a"])
    assert e.value.status_code == 409
    db.rollback()
    ingest(db, user=world["other"], filename="s.txt", data=data, document_type="investigation_evidence", investigation=world["b"])
    assert get_store().count("evidence") == 2  # distinct point ids per scope


def test_reprocessing_is_idempotent(db, world):
    doc = ingest(db, user=world["admin"], filename="esc.txt", data=POLICY, document_type="procedure")
    docsvc.process_document(db, doc.id)
    assert get_store().count("policies") == 2


def test_deletion_removes_vectors_chunks_and_file_but_keeps_tombstone(db, world):
    doc = ingest(db, user=world["analyst"], filename="a.txt", data=b"Evidence text about a supplier payment.",
                 document_type="investigation_evidence", investigation=world["a"])
    assert docsvc.deletion_block_reason(db, doc, world["analyst"]) is None
    docsvc.delete_document(db, doc, world["analyst"], "uploaded to wrong case")
    db.commit()
    assert get_store().count("evidence") == 0
    db.refresh(doc)
    assert doc.status == "deleted" and doc.storage_path is None and doc.deletion_reason
    assert search_case_evidence(db, world["a"], "supplier payment", min_score=0.0) == []


def test_escalated_case_places_retention_hold(db, world):
    doc = ingest(db, user=world["analyst"], filename="a.txt", data=b"Evidence text about a supplier payment.",
                 document_type="investigation_evidence", investigation=world["a"])
    world["a"].status = CaseStatus.escalated
    db.commit()
    assert "hold" in docsvc.deletion_block_reason(db, doc, world["admin"]).lower()


def test_stale_vectors_are_never_returned(db, world):
    """If a vector survives in Qdrant but the document is deleted in Postgres, it must not surface."""
    doc = ingest(db, user=world["analyst"], filename="a.txt", data=b"Evidence text about a supplier payment.",
                 document_type="investigation_evidence", investigation=world["a"])
    doc.deleted_at = datetime.now(UTC)
    db.commit()
    assert search_case_evidence(db, world["a"], "supplier payment", min_score=0.0) == []


def test_dimension_mismatch_is_refused(db):
    with pytest.raises(VectorStoreError, match="vector size"):
        ensure_collections(384, get_client(), prefix="test_")  # test_ collections are 128-d


def test_failed_extraction_marks_document_failed(db, world):
    doc = docsvc.create_document(db, user=world["admin"], filename="x.pdf", data=b"%PDF-1.4 broken",
                                 document_type="procedure")
    db.commit()
    with pytest.raises(Exception):
        docsvc.process_document(db, doc.id)
    db.refresh(doc)
    assert doc.status == "failed" and doc.error


# ---------- policy assistant ----------

def _seed_policy(db, world):
    ingest(db, user=world["admin"], filename="esc.txt", data=POLICY, document_type="procedure")


def test_policy_qa_no_match_never_calls_llm(db, world):
    _seed_policy(db, world)
    fake = FakeLLM(json_responder=lambda *a: pytest.fail("LLM must not be called"))
    set_llm(fake)
    r = policy_qa.answer_question(db, "football results from yesterday evening", None)
    assert r["mode"] == "no_match" and r["answer_status"] == "insufficient_evidence" and fake.prompts == []


def test_policy_qa_accepts_verified_citations(db, world):
    _seed_policy(db, world)
    set_llm(FakeLLM(json_responder=lambda s, p, sc: {
        "answer_status": "answered", "answer": "Within 48 hours.",
        "citations": [{"source_id": "P1", "quote": "reviewed by a senior reviewer within 48 hours"}]}))
    r = _ask(db, "How quickly must escalated cases be reviewed by a senior reviewer?")
    assert r["mode"] == "generated" and r["answer_status"] == "answered"
    assert r["citations"][0]["valid"] and r["citations"][0]["section"] == "1 Escalation timeline"


def test_policy_qa_downgrades_answer_with_fabricated_citation(db, world):
    _seed_policy(db, world)
    set_llm(FakeLLM(json_responder=lambda s, p, sc: {
        "answer_status": "answered", "answer": "Within 2 hours.",
        "citations": [{"source_id": "P1", "quote": "reviewed by a senior reviewer within 2 hours"},
                      {"source_id": "P7", "quote": "a source that was never retrieved at all"}]}))
    r = _ask(db, "How quickly must escalated cases be reviewed by a senior reviewer?")
    assert r["answer_status"] == "insufficient_evidence" and r["citations"] == []
    assert {c["reason"] for c in r["rejected_citations"]} == {"quote_not_in_source", "unknown_source"}


def test_policy_qa_untrusted_text_is_delimited_in_prompt(db, world):
    _seed_policy(db, world)
    fake = FakeLLM(json_responder=lambda s, p, sc: {"answer_status": "insufficient_evidence", "answer": "n/a", "citations": []})
    set_llm(fake)
    _ask(db, "How quickly must escalated cases be reviewed by a senior reviewer?")
    assert '<source id="P1"' in fake.prompts[0] and "</source>" in fake.prompts[0]


def test_policy_qa_without_llm_returns_passages_only(db, world):
    _seed_policy(db, world)
    r = _ask(db, "How quickly must escalated cases be reviewed by a senior reviewer?")
    assert r["mode"] == "extractive" and r["passages"]


def _ask(db, q):
    from app.config import get_settings

    s = get_settings()
    old = s.retrieval_min_score
    s.retrieval_min_score = 0.1  # the hash embedder's scores are not on the same scale as BGE's
    try:
        return policy_qa.answer_question(db, q, None)
    finally:
        s.retrieval_min_score = old


def test_hybrid_keyword_gate_finds_exact_phrase_that_dense_ranks_low(db, world):
    """A passage containing the query's words passes the gate even when its cosine score is below threshold."""
    for i in range(5):
        ingest(db, user=world["analyst"], filename=f"r{i}.txt",
               data=f"Row {i}: amount: 1{i}0.00; channel: wire; category: transfer; counterparty: Supplier {i}".encode(),
               document_type="transaction_report", investigation=world["a"])
    ingest(db, user=world["analyst"], filename="letter.txt",
           data=b"Subject: explanation. The transfers were payments to family members abroad.",
           document_type="investigation_evidence", investigation=world["a"])
    hits = search_case_evidence(db, world["a"], "payments to family members", min_score=0.99)
    assert hits and "family members" in hits[0].text
    assert hits[0].match == "keyword" and hits[0].keyword_coverage == 1.0


def test_gate_rejects_passages_that_fail_both_tests(db, world):
    _seed_policy(db, world)
    assert search_policies(db, "chocolate cake recipe", min_score=0.99) == []
