export type Page<T> = { items: T[]; total: number; page: number; page_size: number };
export type UserRef = { id: number; full_name: string };
export type Me = { id: number; email: string; full_name: string; role: string; permissions: string[] };

export type CaseStatus =
  | "new" | "under_investigation" | "awaiting_human_review"
  | "more_information_required" | "escalated" | "closed";

export type CustomerRef = {
  id: number; external_ref: string; full_name: string; segment: string; country: string; risk_rating: string;
};

export type CaseListItem = {
  id: number; case_ref: string; customer: CustomerRef; review_type: string; title: string;
  status: CaseStatus; priority_score: number; risk_category: "high" | "elevated" | "moderate";
  assignee: UserRef | null; created_at: string; updated_at: string; indicator_count: number;
  sla_due_at: string | null;
};

export type Transaction = {
  id: number; external_id: string; customer_ref: string; counterparty_name: string;
  counterparty_on_watchlist: boolean; amount: number; currency: string; ts: string; direction: string;
  channel: string; category: string; anomaly_score: number | null; score_percentile: number | null;
  is_anomaly: boolean | null; rule_ids: string[];
};

export type Explanation = {
  feature: string; label: string; value: number; training_percentile: number; training_median: number;
};

export type Indicator = {
  id: number; source: "rule" | "ml"; rule_id: string | null; severity: "high" | "medium" | "low";
  title: string; detail: string; evidence: Record<string, unknown> & { explanation?: Explanation[] };
  transaction_id: number | null; created_at: string;
};

export type ReviewAction = {
  id: number; action: string; reason: string; notes: string | null; outcome: string | null;
  previous_status: string; new_status: string; created_at: string; reviewer: UserRef; case_ref?: string;
};

export type Escalation = {
  id: number; case_ref: string; investigation_id: number; customer_ref: string; reason: string;
  status: "open" | "resolved"; due_at: string; resolution: string | null; resolved_at: string | null;
  created_at: string; raised_by: UserRef; assignee: UserRef | null; risk_category: string; priority_score: number;
};

export type CaseDetail = {
  case: CaseListItem;
  customer: CustomerRef & {
    onboarded_at: string; occupation: string | null; expected_monthly_volume: string | null;
    expected_monthly_txn_count: number | null; missing_fields: string[];
  };
  indicators: Indicator[];
  flagged_transactions: Transaction[];
  activity: { day: string; count: number; total: number; flagged: number }[];
  actions: ReviewAction[];
  escalation: Escalation | null;
  available_actions: string[];
  outcomes: Record<string, string>;
  detection_window_start: string | null;
  detection_window_end: string | null;
};

export type MethodMetrics = {
  precision: number; recall: number; f1: number; pr_auc: number | null;
  confusion_matrix: { tn: number; fp: number; fn: number; tp: number };
  per_pattern_recall?: Record<string, { positives: number; detected: number; recall: number | null }>;
};

export type PilotMetrics = {
  data_notice: string; cases_total: number; cases_by_status: Record<CaseStatus, number>;
  cases_reviewed: number; cases_escalated: number; avg_review_duration_hours: number | null;
  closed_by_outcome: Record<string, number>; human_decisions: Record<string, number>;
  human_approval_rate: number | null; false_positive_rate: number | null; false_positive_rate_note: string;
  transactions_total: number;
  model_evaluation: null | {
    version: string; trained_at: string; mlflow_run_id: string | null; label_source: string;
    split: { train_end: string; train_rows: number; test_rows: number; test_positive_rows: number };
    methods: Record<"isolation_forest" | "rules_engine" | "union" | "intersection", MethodMetrics>;
  };
};

export type Boundary = Record<
  "data_boundary" | "ai_processing" | "retention" | "access_control",
  { status: "ok" | "warn"; label: string; detail: string }
>;

export type Rule = {
  id: string; name: string; description: string; severity: string; scope: string;
  config: Record<string, unknown>; enabled: boolean; version: number; updated_at: string;
};

export type ModelRun = {
  id: number; model_type: string; version: string; params: Record<string, unknown>;
  metrics: { methods: Record<string, MethodMetrics>; split: Record<string, number | string>; threshold: number; label_source: string; mlflow_error?: string };
  feature_names: string[]; mlflow_run_id: string | null; is_active: boolean; trained_at: string;
};

export type AuditEvent = {
  id: number; ts: string; actor_id: number | null; event_type: string; entity_type: string; entity_id: string;
  payload: Record<string, unknown>; prev_hash: string; hash: string;
};

export type Job = {
  id: string; job_type: string; status: "queued" | "running" | "succeeded" | "failed"; attempts: number;
  result: Record<string, unknown> | null; error: string | null; created_at: string; started_at: string | null;
  finished_at: string | null;
};

export type DocumentItem = {
  doc_uuid: string; title: string; original_filename: string; document_type: string; source: string;
  mime_type: string; size_bytes: number; sha256: string; access_scope: "global" | "customer" | "investigation";
  status: "uploaded" | "processing" | "indexed" | "failed" | "deleted"; verification_status: string;
  page_count: number | null; chunk_count: number | null; injection_flags: string[]; error: string | null;
  uploaded_at: string; processed_at: string | null; retention_until: string | null; deleted_at: string | null;
  deletion_reason: string | null; uploaded_by_name: string | null; case_ref: string | null;
  customer_ref: string | null; policy_code: string | null;
};

export type DocumentChunk = {
  id: number; chunk_index: number; page_number: number | null; section: string | null; text: string;
  injection_suspected: boolean;
};

export type DocumentDetail = DocumentItem & { chunks: DocumentChunk[]; deletion_blocked_reason: string | null };

export type Passage = {
  source_id: string; chunk_id: number; document_uuid: string; title: string; document_type: string;
  page_number: number | null; section: string | null; text: string; score: number;
  injection_suspected: boolean; case_ref?: string | null;
  match: "semantic" | "keyword" | "both"; keyword_coverage: number;
};

export type CitationCheck = {
  source_id: string; quote: string; valid: boolean; reason: string; chunk_id: number | null;
  document_id: number | null; title?: string; page_number?: number | null; section?: string | null;
};

export type PolicyAnswer = {
  question: string; mode: "generated" | "extractive" | "no_match";
  answer_status: "answered" | "insufficient_evidence" | "passages_only"; answer: string;
  citations: CitationCheck[]; rejected_citations: CitationCheck[]; passages: (Passage & { document_uuid: string })[];
  model: string | null;
};
