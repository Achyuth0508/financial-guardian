# Qdrant and RAG Guide

PostgreSQL is the **source of truth** for documents and chunk text. Qdrant holds **vectors plus a
payload copy** of the metadata needed for filtered retrieval. Every Qdrant hit is re-checked
against PostgreSQL before its text is used.

## Pipeline (`app/services/documents.py`)

```
upload (API) -> validate type+content+size -> store file under a UUID name -> documents row (status=uploaded)
  -> job "documents.ingest":
     extract (pypdf / text / CSV rows) -> clean -> chunk (sections, page numbers)
     -> prompt-injection scan -> dense embeddings (FastEmbed bge-small, 384-d)
     -> sparse BM25 vectors -> Qdrant upsert -> document_chunks rows -> status=indexed
```

- **Embeddings run locally** (ONNX through FastEmbed). No document text leaves the host to be embedded.
- **The dimension is measured**: `FastEmbedEmbedder.dimension` embeds a probe string at startup. The
  collections are created with that size, and a mismatch raises `VectorStoreError` instead of
  silently corrupting the index.
- **Idempotent**: re-processing deletes the document's previous points and chunks first.

## Collections (`app/rag/store.py`)

| Collection | Content | Scope |
|---|---|---|
| `policies` | chunks of policies/procedures | `access_scope = global` |
| `evidence` | chunks of case and customer documents | `investigation` or `customer` |
| `case_history` | one summary per **closed** case | filtered by customer for analysts |

Each point carries two **named vectors**:
- `dense`: cosine distance, HNSW (`m=16, ef_construct=100`)
- `sparse`: BM25 term weights, with IDF applied by Qdrant (`Modifier.IDF`)

**Payload:** `document_id, document_uuid, chunk_index, customer_id, investigation_id, document_type,
page_number, section, source_name, access_scope, injection_suspected, text, embedding_model`.
The fields we filter on have **payload indexes** (integer/keyword).

**Point IDs** are `UUIDv5(sha256 : scope : chunk_index)`. The same file in the same scope always maps to
the same points, so re-ingesting can't duplicate vectors. Upload also rejects a duplicate
(same SHA-256, same scope) with HTTP 409.

## Retrieval (`app/rag/retrieval.py`): hybrid search with a relevance gate

1. Embed the query twice: dense (meaning) and BM25 (terms).
2. Query Qdrant **twice with the same access filter**: dense top-N and sparse top-N.
3. Merge the two lists with **Reciprocal Rank Fusion**: `Σ 1/(60 + rank)`.
4. **Gate:** keep a passage only if `cosine ≥ RETRIEVAL_MIN_SCORE` **or** it contains ≥ 60% of the
   query's content words. Each result reports `match = semantic | keyword | both`.
5. **Re-check in PostgreSQL:** the chunk must still exist and its document must be `indexed` and not deleted.

**Why hybrid:** with dense retrieval alone, the synthetic CSV transaction rows scored 0.64–0.75 against
*any* banking question. A letter containing the exact phrase "payments to family members" was outranked and fell
below the threshold. With BM25, it is found through the keyword test (coverage 1.0).

### Threshold calibration (measured on the seeded policy library, bge-small-en-v1.5)

| Question type | Top-1 cosine |
|---|---|
| 7 on-topic policy questions | 0.757 – 0.868 (correct section first in 7/7) |
| 5 off-topic questions | 0.444 – 0.622 |

`RETRIEVAL_MIN_SCORE = 0.66` sits between the two groups. After adding the keyword gate, all 5 off-topic
questions still return nothing. This is a small, hand-made calibration set, not a benchmark.

## Access control by metadata filtering

The filter is **always built on the server** from the authenticated user, never taken from the request:

| Search | Filter |
|---|---|
| Policies | `access_scope = global` |
| One case's evidence | `investigation_id = case` **OR** (`access_scope = customer` AND `customer_id = case.customer`). The case itself is checked with `can_view` first. |
| Evidence across cases | users with `cases:read_all`: none. Others: `investigation_id ∈ visible cases` OR customer docs of visible customers. |
| Case history | `must_not investigation_id = current`. Analysts also need `customer_id = current customer`. |

Tests (`tests/rag/`) check that case A's search never returns case B's passages. They also check that another
analyst gets 404 for the document, the file, the listing and the search, and that a vector whose document was
deleted in PostgreSQL never surfaces.

## Policy assistant (`app/rag/policy_qa.py`)

- **No passage passes the gate:** it answers "insufficient evidence" **without calling the LLM**.
- **Otherwise:** Gemini gets the passages inside `<source id="P1">…</source>` blocks, labelled as untrusted
  data, and must return JSON: `answer_status`, `answer`, and `citations[{source_id, quote}]`.
- **Every citation is validated** (`app/rag/citations.py`). The source id must be one that was retrieved, and the
  quote must appear **verbatim** (after whitespace and quote normalisation) in that passage. Invalid citations are
  shown as rejected. If none survive, the answer is downgraded to insufficient evidence.
- **The LLM is unreachable or not configured:** it returns the passages only (extractive mode).

## Deletion and retention

Deletion removes the Qdrant points, the chunk text and the file. It keeps a tombstone row and writes
`document.deleted` to the audit chain. Deletion is refused in these cases:
- policies, unless you are an admin
- evidence linked to an **escalated** case (retention hold)
- evidence for closed cases still inside the retention period, unless you are an admin

The job `documents.retention_purge` deletes expired documents that are not held by an open case.

## Operations

```bash
docker compose exec api python -m app.scripts.seed_documents            # policies, evidence, case history
docker compose exec api python -m app.scripts.seed_documents --reindex  # rebuild all vectors from Postgres
```

The dashboard is at http://localhost:6333/dashboard. Tests use separate `test_*` collections.

## Limitations

- Small embedding model (384-d), chosen for local CPU speed. Quality is lower than large hosted models.
- No OCR: scanned PDFs are rejected with a clear error.
- The keyword gate is lexical. It can admit a passage that shares words but not meaning. Results show why
  each passage matched so the reviewer can judge.
- The prompt-injection scan is heuristic. The real defences are structural (see SECURITY.md).
