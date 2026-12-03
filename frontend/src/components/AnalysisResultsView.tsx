import { useState } from 'react';
import { Check, Clock, FileCheck2, Info, Sparkles } from 'lucide-react';
import { api } from '../services/apiClient';
import type { AnalyzeResponse, EntityItem, RelationItem, RoleName } from '../types/api';
import { AssertionBadge, ProvenanceBadge, RelationBadge } from './ProvenanceBadge';

interface Props {
  result: AnalyzeResponse;
  sourceText: string;
  role: RoleName;
  onUpdated?: () => void;
}

export function AnalysisResultsView({ result, sourceText, role, onUpdated }: Props) {
  const [selectedRelationId, setSelectedRelationId] = useState<string | null>(
    result.relations[0]?.relation_id ?? null
  );
  const [selectedEntityId, setSelectedEntityId] = useState<string | null>(null);
  const [reviewNotice, setReviewNotice] = useState<string | null>(null);

  const activeRelation: RelationItem | undefined = result.relations.find(
    (r) => r.relation_id === selectedRelationId
  );

  const canReview = role === 'reviewer' || role === 'admin';

  const handleQuickReview = async (rel: RelationItem, decision: 'ACCEPT' | 'REJECT') => {
    if (!rel.db_relation_id) return;
    try {
      await api.submitReview({
        relation_id: rel.db_relation_id,
        decision,
        corrected_label: rel.label,
        corrected_assertion: rel.assertion,
        corrected_temporal: rel.temporal_relation,
        corrected_outcome: rel.reported_outcome,
        notes: `Quick ${decision.toLowerCase()} from Analyzer Results`,
      });
      setReviewNotice(`Saved ${decision} decision for ${rel.drug_text} → ${rel.target_text} (original prediction preserved).`);
      onUpdated?.();
    } catch (e: any) {
      setReviewNotice(`Review failed: ${e.message}`);
    }
  };

  // Render original text with highlighted evidence span + entity highlights
  const renderHighlightedText = () => {
    const text = result.raw_text ?? sourceText;
    if (!text) return null;

    const evStart = activeRelation?.evidence_start ?? -1;
    const evEnd = activeRelation?.evidence_end ?? -1;

    // Collect sorted non-overlapping entity highlights
    const sortedEnts = [...result.entities].sort((a, b) => a.start - b.start);
    const segments: Array<{ start: number; end: number; ent?: EntityItem; inEvidence: boolean }> = [];
    let cursor = 0;

    for (const ent of sortedEnts) {
      if (ent.start < cursor) continue;
      if (ent.start > cursor) {
        segments.push({
          start: cursor,
          end: ent.start,
          inEvidence: evStart >= 0 && cursor >= evStart && ent.start <= evEnd,
        });
      }
      segments.push({
        start: ent.start,
        end: ent.end,
        ent,
        inEvidence: evStart >= 0 && ent.start >= evStart && ent.end <= evEnd,
      });
      cursor = ent.end;
    }
    if (cursor < text.length) {
      segments.push({
        start: cursor,
        end: text.length,
        inEvidence: evStart >= 0 && cursor >= evStart && text.length <= evEnd,
      });
    }

    return (
      <div className="rounded-lg border border-[#DCE3E8] bg-[#FAFBFD] p-4 font-sans text-[15px] leading-7 text-[#14222B]">
        {segments.map((seg, i) => {
          const slice = text.slice(seg.start, seg.end);
          const overlapsEvidence =
            evStart >= 0 && !(seg.end <= evStart || seg.start >= evEnd);

          if (!seg.ent) {
            return (
              <span
                key={i}
                className={overlapsEvidence ? 'bg-[#FEF3C7]/70 underline decoration-[#D97706]/50 decoration-2 underline-offset-4' : ''}
              >
                {slice}
              </span>
            );
          }

          const isDrug = seg.ent.downstream_label === 'DRUG';
          const isSelected =
            selectedEntityId === seg.ent.entity_id ||
            activeRelation?.drug_entity_id === seg.ent.entity_id ||
            activeRelation?.target_entity_id === seg.ent.entity_id;

          return (
            <button
              type="button"
              key={seg.ent.entity_id}
              onClick={() => setSelectedEntityId(seg.ent!.entity_id)}
              title={`${seg.ent.native_label} (${seg.ent.downstream_label}) [${seg.ent.start}:${seg.ent.end}]`}
              className={`mx-0.5 inline-flex items-baseline gap-1 rounded px-1.5 py-0.5 text-sm font-medium transition ${
                isDrug
                  ? 'border border-[#99F6E4] bg-[#CCFBF1] text-[#115E59]'
                  : 'border border-[#C7D2FE] bg-[#E0E7FF] text-[#312E81]'
              } ${isSelected ? 'ring-2 ring-[#0F766E] ring-offset-1' : ''} ${
                overlapsEvidence ? 'underline decoration-[#D97706] decoration-2 underline-offset-2' : ''
              }`}
            >
              <span>{slice}</span>
              <span className="font-mono text-[10px] uppercase opacity-75">{seg.ent.native_label}</span>
            </button>
          );
        })}
      </div>
    );
  };

  return (
    <div className="space-y-6">
      {/* Run Provenance & Independent Multi-Label Document Classification */}
      <div className="grid gap-4 md:grid-cols-3">
        <div className="rounded-xl border border-[#DCE3E8] bg-white p-4">
          <div className="flex items-center justify-between">
            <span className="text-xs font-medium uppercase tracking-wider text-[#526573]">Run Provenance</span>
            <span className="font-mono text-xs text-[#0F766E]">{result.duration_ms} ms</span>
          </div>
          <div className="mt-2 font-mono text-xs text-[#14222B]">{result.run_id}</div>
          <div className="mt-2 flex flex-wrap gap-1.5 text-[11px] text-[#526573]">
            <span>NER: {result.model_versions.ner}</span>
            <span>•</span>
            <span>Context: {result.model_versions.relation}</span>
          </div>
        </div>

        <div className="rounded-xl border border-[#DCE3E8] bg-white p-4">
          <div className="flex items-center justify-between">
            <span className="text-xs font-medium uppercase tracking-wider text-[#526573]">ADE Present (Doc)</span>
            <ProvenanceBadge origin={result.doc_classification.origin} />
          </div>
          <div className="mt-2 flex items-baseline gap-2">
            <span className="text-lg font-semibold text-[#14222B]">
              {result.doc_classification.ade_present ? 'Positive' : 'Negative'}
            </span>
            <span className="font-mono text-xs text-[#526573]">
              model score {result.doc_classification.ade_score.toFixed(2)} (thr {result.doc_classification.ade_threshold})
            </span>
          </div>
          <p className="mt-1 text-[11px] text-[#64748B]">Independent binary head (CADECv2 ADR supervision)</p>
        </div>

        <div className="rounded-xl border border-[#DCE3E8] bg-white p-4">
          <div className="flex items-center justify-between">
            <span className="text-xs font-medium uppercase tracking-wider text-[#526573]">Indication Present (Doc)</span>
            <ProvenanceBadge origin={result.doc_classification.origin} />
          </div>
          <div className="mt-2 flex items-baseline gap-2">
            <span className="text-lg font-semibold text-[#14222B]">
              {result.doc_classification.indication_present ? 'Positive' : 'Negative'}
            </span>
            <span className="font-mono text-xs text-[#526573]">
              model score {result.doc_classification.indication_score.toFixed(2)} (thr{' '}
              {result.doc_classification.indication_threshold})
            </span>
          </div>
          <p className="mt-1 text-[11px] text-[#64748B]">Independent binary head (Disease/Symptom; Finding excluded)</p>
        </div>
      </div>

      {/* Original Text with Evidence Highlighting */}
      <div className="rounded-xl border border-[#DCE3E8] bg-white p-5">
        <div className="mb-3 flex flex-wrap items-center justify-between gap-2">
          <div>
            <h3 className="text-sm font-semibold text-[#14222B]">Source Text & Evidence Highlighter</h3>
            <p className="text-xs text-[#526573]">
              Click any relation card below to highlight its exact supporting clause/sentence in the original text.
            </p>
          </div>
          <div className="flex items-center gap-3 text-xs text-[#526573]">
            <span className="inline-flex items-center gap-1">
              <span className="h-2.5 w-2.5 rounded-sm bg-[#CCFBF1] border border-[#99F6E4]" /> DRUG
            </span>
            <span className="inline-flex items-center gap-1">
              <span className="h-2.5 w-2.5 rounded-sm bg-[#E0E7FF] border border-[#C7D2FE]" /> SYMPTOM / ADE
            </span>
            <span className="inline-flex items-center gap-1">
              <span className="h-2.5 w-2.5 rounded-sm bg-[#FEF3C7] border border-[#F59E0B]" /> Evidence Span
            </span>
          </div>
        </div>
        {renderHighlightedText()}
      </div>

      {/* Entities + Relations Grid */}
      <div className="grid gap-6 lg:grid-cols-12">
        {/* Entities list */}
        <div className="rounded-xl border border-[#DCE3E8] bg-white p-5 lg:col-span-5">
          <h3 className="text-sm font-semibold text-[#14222B]">
            Extracted Entities ({result.entities.length})
          </h3>
          <p className="mt-0.5 text-xs text-[#526573]">Zero-based end-exclusive character offsets preserved.</p>
          {result.entities.length === 0 ? (
            <p className="mt-4 text-sm text-[#64748B]">No entities detected above threshold.</p>
          ) : (
            <div className="mt-3 space-y-2.5">
              {result.entities.map((ent) => (
                <button
                  type="button"
                  key={ent.entity_id}
                  onClick={() => setSelectedEntityId(ent.entity_id)}
                  className={`w-full rounded-lg border p-3 text-left transition ${
                    selectedEntityId === ent.entity_id
                      ? 'border-[#0F766E] bg-[#F0FDFA]'
                      : 'border-[#E2E8F0] bg-[#FAFBFD] hover:border-[#CBD5E1]'
                  }`}
                >
                  <div className="flex items-center justify-between gap-2">
                    <span className="font-medium text-[#14222B]">{ent.text}</span>
                    <span className="font-mono text-xs text-[#526573]">
                      [{ent.start}:{ent.end}]
                    </span>
                  </div>
                  <div className="mt-1.5 flex flex-wrap items-center gap-1.5">
                    <span className="rounded bg-[#E2E8F0] px-1.5 py-0.5 font-mono text-[11px] text-[#1E293B]">
                      {ent.native_label} → {ent.downstream_label}
                    </span>
                    <ProvenanceBadge origin={ent.origin} />
                    {ent.score !== null && (
                      <span className="font-mono text-[11px] text-[#64748B]">conf {ent.score.toFixed(2)}</span>
                    )}
                  </div>
                  {ent.normalization && (
                    <div className="mt-1.5 text-xs text-[#475569]">
                      Normalization:{' '}
                      {ent.normalization.mapping_status === 'RESOLVED' ? (
                        <span className="font-medium text-[#0F766E]">
                          {ent.normalization.canonical_name} ({ent.normalization.drug_class})
                        </span>
                      ) : (
                        <span className="font-mono text-[#64748B]">UNRESOLVED ({ent.normalization.surface_form})</span>
                      )}
                    </div>
                  )}
                </button>
              ))}
            </div>
          )}
        </div>

        {/* Relations cards */}
        <div className="rounded-xl border border-[#DCE3E8] bg-white p-5 lg:col-span-7">
          <div className="flex items-center justify-between">
            <div>
              <h3 className="text-sm font-semibold text-[#14222B]">
                Candidate Relationships & Context ({result.relations.length})
              </h3>
              <p className="mt-0.5 text-xs text-[#526573]">
                Model confidence indicates textual label likelihood, never probability of medical causation.
              </p>
            </div>
          </div>

          {reviewNotice && (
            <div className="mt-3 rounded-lg border border-[#A7F3D0] bg-[#ECFDF5] px-3 py-2 text-xs text-[#065F46]">
              {reviewNotice}
            </div>
          )}

          {result.relations.length === 0 ? (
            <div className="mt-4 rounded-lg border border-dashed border-[#CBD5E1] p-6 text-center text-sm text-[#64748B]">
              No Drug × Symptom candidate pairs found within the sentence window.
            </div>
          ) : (
            <div className="mt-3 space-y-3">
              {result.relations.map((rel) => {
                const isSel = rel.relation_id === selectedRelationId;
                return (
                  <div
                    key={rel.relation_id}
                    onClick={() => setSelectedRelationId(rel.relation_id)}
                    className={`cursor-pointer rounded-xl border p-4 transition ${
                      isSel
                        ? 'border-[#0F766E] bg-[#F0FDFA]/60 shadow-xs'
                        : 'border-[#DCE3E8] bg-white hover:border-[#94A3B8]'
                    }`}
                  >
                    <div className="flex flex-wrap items-center justify-between gap-2">
                      <div className="flex items-center gap-2 text-sm font-semibold text-[#14222B]">
                        <span className="rounded bg-[#CCFBF1] px-2 py-0.5 text-[#115E59]">{rel.drug_text}</span>
                        <span className="text-[#64748B]">→</span>
                        <span className="rounded bg-[#E0E7FF] px-2 py-0.5 text-[#312E81]">{rel.target_text}</span>
                      </div>
                      <div className="flex items-center gap-2">
                        <RelationBadge label={rel.label} />
                        <AssertionBadge assertion={rel.assertion} />
                      </div>
                    </div>

                    <div className="mt-2.5 flex flex-wrap items-center gap-2 text-xs text-[#475569]">
                      <ProvenanceBadge origin={rel.origin} />
                      <span className="inline-flex items-center gap-1 rounded bg-[#F1F5F9] px-2 py-0.5 font-mono text-[11px]">
                        <Clock className="h-3 w-3" /> {rel.temporal_relation}
                      </span>
                      <span className="inline-flex items-center gap-1 rounded bg-[#F1F5F9] px-2 py-0.5 font-mono text-[11px]">
                        <Sparkles className="h-3 w-3" /> Outcome: {rel.reported_outcome}
                      </span>
                      <span className="font-mono text-[11px] text-[#526573]">
                        label score {rel.score.toFixed(2)}
                      </span>
                    </div>

                    <div className="mt-2.5 rounded-md border border-[#E2E8F0] bg-[#FAFBFD] px-3 py-2 text-xs text-[#334155]">
                      <span className="font-semibold text-[#14222B]">Evidence [{rel.evidence_start}:{rel.evidence_end}]: </span>
                      “{rel.evidence}”
                    </div>

                    <div className="mt-2 flex flex-wrap items-center justify-between gap-2 text-[11px] text-[#64748B]">
                      <span className="inline-flex items-center gap-1">
                        <Info className="h-3.5 w-3.5" /> {rel.rationale}
                      </span>
                      {canReview && rel.db_relation_id && (
                        <div className="flex items-center gap-1.5" onClick={(e) => e.stopPropagation()}>
                          <button
                            type="button"
                            onClick={() => handleQuickReview(rel, 'ACCEPT')}
                            className="inline-flex items-center gap-1 rounded border border-[#A7F3D0] bg-[#ECFDF5] px-2 py-1 text-[11px] font-medium text-[#065F46] hover:bg-[#D1FAE5]"
                          >
                            <Check className="h-3 w-3" /> Accept
                          </button>
                          <button
                            type="button"
                            onClick={() => handleQuickReview(rel, 'REJECT')}
                            className="inline-flex items-center gap-1 rounded border border-[#CBD5E1] bg-white px-2 py-1 text-[11px] font-medium text-[#475569] hover:bg-[#F1F5F9]"
                          >
                            Reject
                          </button>
                        </div>
                      )}
                    </div>
                  </div>
                );
              })}
            </div>
          )}

          <div className="mt-4 flex items-center gap-2 rounded-lg border border-[#E2E8F0] bg-[#F8FAFC] px-3 py-2 text-xs text-[#475569]">
            <FileCheck2 className="h-4 w-4 shrink-0 text-[#0F766E]" />
            <span>{result.warnings[0]}</span>
          </div>
        </div>
      </div>
    </div>
  );
}
