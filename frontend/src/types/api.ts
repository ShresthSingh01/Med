export type RoleName = 'demo' | 'analyst' | 'reviewer' | 'admin';

export interface AuthSession {
  access_token: string;
  actor_id: string;
  role: RoleName;
}

export interface DrugNormalization {
  surface_form: string;
  canonical_name: string | null;
  drug_class: string | null;
  mapping_status: 'RESOLVED' | 'UNRESOLVED';
  mapping_source: string;
}

export interface EntityItem {
  entity_id: string;
  text: string;
  label: string;
  native_label: string;
  downstream_label: string;
  start: number;
  end: number;
  sentence_ordinal: number;
  score: number | null;
  match_source: string;
  model_version: string | null;
  origin: string;
  normalization: DrugNormalization | null;
}

export interface RelationItem {
  relation_id: string;
  db_relation_id: string | null;
  drug_entity_id: string;
  target_entity_id: string;
  drug_text: string;
  target_text: string;
  label: 'TREATMENT_FOR' | 'PATIENT_REPORTED_ASSOCIATION' | 'NO_RELATION' | 'UNCERTAIN';
  assertion: 'PRESENT' | 'NEGATED' | 'HYPOTHETICAL' | 'HISTORICAL' | 'PRE_EXISTING' | 'UNCERTAIN';
  assertion_cue: string | null;
  temporal_relation: 'BEFORE_MEDICATION' | 'AFTER_MEDICATION' | 'DURING_MEDICATION' | 'UNCLEAR';
  temporal_evidence: string | null;
  reported_outcome: 'IMPROVED' | 'WORSENED' | 'UNCHANGED' | 'MEDICATION_STOPPED' | 'UNKNOWN';
  outcome_evidence: string | null;
  score: number;
  evidence_start: number;
  evidence_end: number;
  evidence: string;
  pairing_rule: string;
  rationale: string;
  origin: string;
  model_version: string;
  review_state: string;
}

export interface DocClassification {
  ade_present: boolean;
  ade_score: number;
  ade_threshold: number;
  indication_present: boolean;
  indication_score: number;
  indication_threshold: number;
  model_version: string;
  origin: string;
}

export interface AnalyzeResponse {
  run_id: string;
  document_id: string | null;
  status: string;
  pipeline_version: string;
  model_versions: Record<string, string>;
  duration_ms: number;
  raw_text: string | null;
  sentences: Array<{ ordinal: number; start: number; end: number; text: string }>;
  doc_classification: DocClassification;
  entities: EntityItem[];
  relations: RelationItem[];
  warnings: string[];
  requires_human_review: boolean;
}

export interface SampleDiscussion {
  sample_id: string;
  title: string;
  source_type: 'manual_demo' | 'cadec_sample';
  provenance_badge: string;
  text: string;
}

export interface AnalyticsSummary {
  totals: {
    documents: number;
    analysis_runs: number;
    entities: number;
    relations: number;
    pending_reviews: number;
    reviewed_relations: number;
  };
  relation_breakdown: Record<string, number>;
  assertion_breakdown: Record<string, number>;
  temporal_breakdown: Record<string, number>;
  outcome_breakdown: Record<string, number>;
  review_state_breakdown: Record<string, number>;
  source_breakdown: Record<string, number>;
  board_breakdown: Record<string, number>;
  timeline: Array<{ date: string; relations: number }>;
  top_pairs: Array<{
    drug: string;
    target: string;
    label: string;
    count: number;
    denominator_relations: number;
  }>;
  dataset_sources: Array<{ name: string; version: string; licence: string; url_or_doi: string }>;
  caveats: string[];
}

export interface GraphPayload {
  nodes: Array<{ id: string; label: string; node_type: 'DRUG' | 'SYMPTOM_DISORDER' }>;
  edges: Array<{
    edge_id: string;
    source: string;
    target: string;
    drug: string;
    target_name?: string;
    targetLabel?: string;
    label: string;
    evidence_count: number;
    assertions: Record<string, number>;
    review_states: Record<string, number>;
    source_types: string[];
    evidences: Array<{
      relation_id: string;
      source_doc_key: string;
      quote: string;
      assertion: string;
      review_state: string;
      score: number;
      origin: string;
    }>;
  }>;
  semantic_notice: string;
}

export interface ReviewQueueItem {
  relation_id: string;
  run_id: string;
  document_id: string;
  source_doc_key: string;
  source_type: string;
  drug_text: string;
  target_text: string;
  predicted_label: string;
  predicted_assertion: string;
  temporal_relation: string;
  reported_outcome: string;
  score: number;
  evidence: string;
  model_version: string;
  origin: string;
  review_state: string;
  latest_review: {
    review_id: string;
    reviewer_id: string;
    decision: string;
    original_label: string;
    original_assertion: string;
    corrected_label: string;
    corrected_assertion: string;
    corrected_temporal: string;
    corrected_outcome: string;
    notes: string | null;
    created_at: string;
  } | null;
}

export interface BlindTaskItem {
  task_id: string;
  doc_id: string;
  dataset_split: string;
  raw_text: string;
  drug_text: string;
  drug_start: number;
  drug_end: number;
  target_text: string;
  target_start: number;
  target_end: number;
  status: string;
  submission_count: number;
  blind_mode: boolean;
  submissions?: Array<{
    submission_id: string;
    annotator_id: string;
    relation_label: string;
    assertion_label: string;
    temporal_label: string;
    outcome_label: string;
    evidence_text: string;
    notes: string | null;
  }>;
  adjudication?: {
    adjudicator_id: string;
    relation_label: string;
    assertion_label: string;
    temporal_label: string;
    outcome_label: string;
    evidence_text: string;
    dataset_version: string;
  };
}
