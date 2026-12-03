import { useEffect, useState } from 'react';
import { CheckCircle2, ClipboardCheck, EyeOff, Scale } from 'lucide-react';
import { api } from '../services/apiClient';
import type { BlindTaskItem, ReviewQueueItem, RoleName } from '../types/api';
import { AssertionBadge, ProvenanceBadge, RelationBadge } from '../components/ProvenanceBadge';

interface Props {
  role: RoleName;
}

export function ReviewQueuePage({ role }: Props) {
  const [tab, setTab] = useState<'queue' | 'blind'>('queue');
  const [stateFilter, setStateFilter] = useState('PENDING');
  const [items, setItems] = useState<ReviewQueueItem[]>([]);
  const [editing, setEditing] = useState<ReviewQueueItem | null>(null);
  const [corrLabel, setCorrLabel] = useState('PATIENT_REPORTED_ASSOCIATION');
  const [corrAssertion, setCorrAssertion] = useState('PRESENT');
  const [corrTemporal, setCorrTemporal] = useState('UNCLEAR');
  const [corrOutcome, setCorrOutcome] = useState('UNKNOWN');
  const [notes, setNotes] = useState('');
  const [msg, setMsg] = useState<string | null>(null);
  const [err, setErr] = useState<string | null>(null);

  // Blind Annotation Studio state
  const [tasks, setTasks] = useState<BlindTaskItem[]>([]);
  const [definitions, setDefinitions] = useState<Record<string, string>>({});
  const [blindMode, setBlindMode] = useState(true);
  const [iaa, setIaa] = useState<any>(null);
  const [annotatorAlias, setAnnotatorAlias] = useState('annotator_1');
  const [activeTask, setActiveTask] = useState<BlindTaskItem | null>(null);
  const [bRel, setBRel] = useState('PATIENT_REPORTED_ASSOCIATION');
  const [bAss, setBAss] = useState('PRESENT');
  const [bTemp, setBTemp] = useState('UNCLEAR');
  const [bOut, setBOut] = useState('UNKNOWN');
  const [bNotes, setBNotes] = useState('');

  const loadQueue = async () => {
    setErr(null);
    try {
      const res = await api.reviewQueue(stateFilter);
      setItems(res.items);
    } catch (e: any) {
      setErr(e.message);
    }
  };

  const loadBlind = async () => {
    setErr(null);
    try {
      const [tRes, iaaRes] = await Promise.all([api.listBlindTasks(blindMode), api.annotationIaa()]);
      setTasks(tRes.tasks);
      setDefinitions(tRes.label_definitions);
      setIaa(iaaRes);
      if (tRes.tasks.length > 0 && !activeTask) {
        setActiveTask(tRes.tasks[0]);
      }
    } catch (e: any) {
      setErr(e.message);
    }
  };

  useEffect(() => {
    if (tab === 'queue') loadQueue();
    else loadBlind();
  }, [tab, stateFilter, blindMode]);

  const handleDecision = async (item: ReviewQueueItem, decision: 'ACCEPT' | 'REJECT' | 'CORRECT') => {
    setMsg(null);
    try {
      await api.submitReview({
        relation_id: item.relation_id,
        decision,
        corrected_label: decision === 'CORRECT' ? corrLabel : item.predicted_label,
        corrected_assertion: decision === 'CORRECT' ? corrAssertion : item.predicted_assertion,
        corrected_temporal: decision === 'CORRECT' ? corrTemporal : item.temporal_relation,
        corrected_outcome: decision === 'CORRECT' ? corrOutcome : item.reported_outcome,
        notes: notes || undefined,
      });
      setMsg(`Recorded ${decision} for ${item.drug_text} → ${item.target_text}; original prediction remains immutable.`);
      setEditing(null);
      setNotes('');
      loadQueue();
    } catch (e: any) {
      setErr(e.message);
    }
  };

  const handleSeedBlind = async () => {
    try {
      const res = await api.seedBlindTasks('dev', 8);
      setMsg(`Seeded ${res.created} blind tasks from CADECv2 dev split (test split strictly excluded).`);
      loadBlind();
    } catch (e: any) {
      setErr(e.message);
    }
  };

  const handleBlindSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!activeTask) return;
    setMsg(null);
    setErr(null);
    try {
      const evStart = Math.min(activeTask.drug_start, activeTask.target_start);
      const evEnd = Math.min(activeTask.raw_text.length, Math.max(activeTask.drug_end, activeTask.target_end));
      await api.submitBlindAnnotation(activeTask.task_id, {
        annotator_alias: annotatorAlias,
        relation_label: bRel,
        assertion_label: bAss,
        temporal_label: bTemp,
        outcome_label: bOut,
        evidence_start: evStart,
        evidence_end: evEnd,
        notes: bNotes || undefined,
      });
      setMsg(`Independent blind annotation saved for ${activeTask.doc_id} by ${annotatorAlias}.`);
      setBNotes('');
      loadBlind();
    } catch (e: any) {
      setErr(e.message);
    }
  };

  const handleAdjudicate = async () => {
    if (!activeTask) return;
    setMsg(null);
    setErr(null);
    try {
      const evStart = Math.min(activeTask.drug_start, activeTask.target_start);
      const evEnd = Math.min(activeTask.raw_text.length, Math.max(activeTask.drug_end, activeTask.target_end));
      await api.adjudicateTask(activeTask.task_id, {
        relation_label: bRel,
        assertion_label: bAss,
        temporal_label: bTemp,
        outcome_label: bOut,
        evidence_start: evStart,
        evidence_end: evEnd,
        adjudication_notes: bNotes || 'Adjudicated in Studio',
      });
      setMsg(`Adjudicated ${activeTask.doc_id} into medisense_reviewed_v1.`);
      loadBlind();
    } catch (e: any) {
      setErr(e.message);
    }
  };

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h1 className="font-serif text-2xl font-semibold text-[#14222B]">Human Review & Blind Annotation Studio</h1>
          <p className="text-sm text-[#526573]">
            Reviewer corrections never overwrite original predictions. Independent annotation hides model outputs to prevent anchoring bias.
          </p>
        </div>
        <div className="flex rounded-lg border border-[#CBD5E1] bg-white p-1 text-xs font-medium">
          <button
            type="button"
            onClick={() => setTab('queue')}
            className={`inline-flex items-center gap-1.5 rounded-md px-3 py-1.5 ${
              tab === 'queue' ? 'bg-[#0F766E] text-white' : 'text-[#475569]'
            }`}
          >
            <ClipboardCheck className="h-3.5 w-3.5" /> Prediction Review Queue
          </button>
          <button
            type="button"
            onClick={() => setTab('blind')}
            className={`inline-flex items-center gap-1.5 rounded-md px-3 py-1.5 ${
              tab === 'blind' ? 'bg-[#0F766E] text-white' : 'text-[#475569]'
            }`}
          >
            <EyeOff className="h-3.5 w-3.5" /> Blind Annotation & IAA
          </button>
        </div>
      </div>

      {msg && <div className="rounded-lg border border-[#A7F3D0] bg-[#ECFDF5] px-4 py-2.5 text-xs text-[#065F46]">{msg}</div>}
      {err && <div className="rounded-lg border border-[#FDE68A] bg-[#FFFBEB] px-4 py-2.5 text-xs text-[#92400E]">{err}</div>}

      {tab === 'queue' ? (
        <div className="space-y-4">
          <div className="flex items-center gap-2">
            <span className="text-xs font-medium text-[#526573]">Filter state:</span>
            {['PENDING', 'ACCEPTED', 'CORRECTED', 'REJECTED', 'ALL'].map((st) => (
              <button
                type="button"
                key={st}
                onClick={() => setStateFilter(st)}
                className={`rounded-full border px-3 py-1 text-xs font-medium ${
                  stateFilter === st
                    ? 'border-[#0F766E] bg-[#F0FDFA] text-[#0F766E]'
                    : 'border-[#CBD5E1] bg-white text-[#475569]'
                }`}
              >
                {st}
              </button>
            ))}
          </div>

          {items.length === 0 ? (
            <div className="rounded-xl border border-dashed border-[#CBD5E1] bg-white p-10 text-center text-sm text-[#64748B]">
              No items in review state <strong>{stateFilter}</strong>. Analyze a discussion first.
            </div>
          ) : (
            <div className="space-y-3">
              {items.map((item) => (
                <div key={item.relation_id} className="rounded-xl border border-[#DCE3E8] bg-white p-4">
                  <div className="flex flex-wrap items-center justify-between gap-2">
                    <div className="flex items-center gap-2 text-sm font-semibold text-[#14222B]">
                      <span>{item.drug_text}</span>
                      <span className="text-[#64748B]">→</span>
                      <span>{item.target_text}</span>
                      <span className="font-mono text-[11px] font-normal text-[#64748B]">({item.source_doc_key})</span>
                    </div>
                    <div className="flex flex-wrap items-center gap-2">
                      <RelationBadge label={item.predicted_label} />
                      <AssertionBadge assertion={item.predicted_assertion} />
                      <ProvenanceBadge origin={item.origin} />
                      <span className="rounded bg-[#F1F5F9] px-2 py-0.5 font-mono text-[11px]">{item.review_state}</span>
                    </div>
                  </div>
                  <p className="mt-2 rounded bg-[#FAFBFD] px-3 py-2 text-xs text-[#334155]">“{item.evidence}”</p>
                  {item.latest_review && (
                    <div className="mt-2 rounded border border-[#A7F3D0] bg-[#ECFDF5]/60 px-3 py-2 text-xs text-[#065F46]">
                      Audit: <strong>{item.latest_review.decision}</strong> by {item.latest_review.reviewer_id} | Original:{' '}
                      <code>{item.latest_review.original_label}</code> → Effective:{' '}
                      <code>{item.latest_review.corrected_label}</code> ({item.latest_review.corrected_assertion})
                    </div>
                  )}
                  <div className="mt-3 flex flex-wrap gap-2">
                    <button
                      type="button"
                      onClick={() => handleDecision(item, 'ACCEPT')}
                      className="inline-flex items-center gap-1 rounded-lg bg-[#0F766E] px-3 py-1.5 text-xs font-medium text-white hover:bg-[#0D655E]"
                    >
                      <CheckCircle2 className="h-3.5 w-3.5" /> Accept
                    </button>
                    <button
                      type="button"
                      onClick={() => {
                        setEditing(item);
                        setCorrLabel(item.predicted_label);
                        setCorrAssertion(item.predicted_assertion);
                        setCorrTemporal(item.temporal_relation);
                        setCorrOutcome(item.reported_outcome);
                      }}
                      className="rounded-lg border border-[#CBD5E1] bg-white px-3 py-1.5 text-xs font-medium text-[#14222B] hover:bg-[#F1F5F9]"
                    >
                      Correct Labels
                    </button>
                    <button
                      type="button"
                      onClick={() => handleDecision(item, 'REJECT')}
                      className="rounded-lg border border-[#CBD5E1] bg-white px-3 py-1.5 text-xs font-medium text-[#475569] hover:bg-[#F1F5F9]"
                    >
                      Reject
                    </button>
                  </div>

                  {editing?.relation_id === item.relation_id && (
                    <div className="mt-3 grid gap-3 rounded-lg border border-[#CBD5E1] bg-[#FAFBFD] p-3 text-xs sm:grid-cols-2">
                      <label className="block">
                        <span className="font-medium text-[#334155]">Corrected Relation</span>
                        <select
                          value={corrLabel}
                          onChange={(e) => setCorrLabel(e.target.value)}
                          className="mt-1 w-full rounded border border-[#CBD5E1] bg-white p-1.5"
                        >
                          <option value="PATIENT_REPORTED_ASSOCIATION">PATIENT_REPORTED_ASSOCIATION</option>
                          <option value="TREATMENT_FOR">TREATMENT_FOR</option>
                          <option value="NO_RELATION">NO_RELATION</option>
                          <option value="UNCERTAIN">UNCERTAIN</option>
                        </select>
                      </label>
                      <label className="block">
                        <span className="font-medium text-[#334155]">Corrected Assertion</span>
                        <select
                          value={corrAssertion}
                          onChange={(e) => setCorrAssertion(e.target.value)}
                          className="mt-1 w-full rounded border border-[#CBD5E1] bg-white p-1.5"
                        >
                          <option value="PRESENT">PRESENT</option>
                          <option value="NEGATED">NEGATED</option>
                          <option value="HYPOTHETICAL">HYPOTHETICAL</option>
                          <option value="HISTORICAL">HISTORICAL</option>
                          <option value="PRE_EXISTING">PRE_EXISTING</option>
                          <option value="UNCERTAIN">UNCERTAIN</option>
                        </select>
                      </label>
                      <input
                        type="text"
                        placeholder="Reviewer rationale / notes..."
                        value={notes}
                        onChange={(e) => setNotes(e.target.value)}
                        className="rounded border border-[#CBD5E1] bg-white p-1.5 sm:col-span-2"
                      />
                      <div className="flex gap-2 sm:col-span-2">
                        <button
                          type="button"
                          onClick={() => handleDecision(item, 'CORRECT')}
                          className="rounded bg-[#3730A3] px-3 py-1.5 font-medium text-white"
                        >
                          Save Correction
                        </button>
                        <button
                          type="button"
                          onClick={() => setEditing(null)}
                          className="rounded border border-[#CBD5E1] bg-white px-3 py-1.5"
                        >
                          Cancel
                        </button>
                      </div>
                    </div>
                  )}
                </div>
              ))}
            </div>
          )}
        </div>
      ) : (
        <div className="space-y-4">
          <div className="flex flex-wrap items-center justify-between gap-3 rounded-xl border border-[#DCE3E8] bg-white p-4 text-xs">
            <div className="flex flex-wrap items-center gap-4">
              <span className="inline-flex items-center gap-1.5 font-semibold text-[#14222B]">
                <Scale className="h-4 w-4 text-[#0F766E]" /> IAA Summary:
              </span>
              <span className="font-mono">Tasks: {iaa?.total_tasks ?? 0}</span>
              <span className="font-mono">Dual-annotated: {iaa?.dual_annotated_count ?? 0}</span>
              <span className="font-mono">Adjudicated: {iaa?.adjudicated_count ?? 0}</span>
              <span className="font-mono text-[#0F766E]">
                Cohen’s κ (Relation): {iaa?.relation_cohens_kappa ?? 'N/A'}
              </span>
            </div>
            <div className="flex items-center gap-2">
              {role === 'admin' && (
                <>
                  <label className="flex items-center gap-1.5">
                    <input type="checkbox" checked={blindMode} onChange={(e) => setBlindMode(e.target.checked)} />
                    Blind Mode (Hide Submissions)
                  </label>
                  <button
                    type="button"
                    onClick={handleSeedBlind}
                    className="rounded-lg bg-[#0F766E] px-3 py-1.5 font-medium text-white"
                  >
                    Seed Dev Tasks
                  </button>
                </>
              )}
            </div>
          </div>

          <div className="grid gap-6 lg:grid-cols-12">
            <div className="space-y-2 rounded-xl border border-[#DCE3E8] bg-white p-4 lg:col-span-4">
              <h2 className="text-sm font-semibold text-[#14222B]">Tasks ({tasks.length})</h2>
              {tasks.map((t) => (
                <button
                  type="button"
                  key={t.task_id}
                  onClick={() => setActiveTask(t)}
                  className={`w-full rounded-lg border p-2.5 text-left text-xs ${
                    activeTask?.task_id === t.task_id
                      ? 'border-[#0F766E] bg-[#F0FDFA]'
                      : 'border-[#E2E8F0] bg-[#FAFBFD]'
                  }`}
                >
                  <div className="font-semibold text-[#14222B]">
                    {t.drug_text} → {t.target_text}
                  </div>
                  <div className="mt-1 flex justify-between font-mono text-[10px] text-[#526573]">
                    <span>{t.doc_id}</span>
                    <span>
                      {t.status} ({t.submission_count})
                    </span>
                  </div>
                </button>
              ))}
            </div>

            <div className="rounded-xl border border-[#DCE3E8] bg-white p-5 lg:col-span-8">
              {!activeTask ? (
                <p className="text-sm text-[#64748B]">Select or seed a blind annotation task.</p>
              ) : (
                <form onSubmit={handleBlindSubmit} className="space-y-4 text-xs">
                  <div className="flex items-center justify-between">
                    <span className="font-mono text-xs text-[#526573]">
                      {activeTask.doc_id} • Split: {activeTask.dataset_split} • Model Predictions:{' '}
                      <strong className="text-[#0F766E]">HIDDEN (Blind)</strong>
                    </span>
                    <input
                      type="text"
                      value={annotatorAlias}
                      onChange={(e) => setAnnotatorAlias(e.target.value)}
                      aria-label="Annotator ID"
                      className="rounded border border-[#CBD5E1] px-2 py-1 font-mono text-xs"
                    />
                  </div>
                  <div className="rounded-lg border border-[#DCE3E8] bg-[#FAFBFD] p-4 text-sm leading-relaxed text-[#14222B]">
                    {activeTask.raw_text}
                  </div>
                  <div className="rounded border border-[#E2E8F0] bg-[#F8FAFC] p-3 text-[11px] text-[#475569]">
                    <strong>Pair to label:</strong> <span className="text-[#0F766E]">{activeTask.drug_text}</span> ↔{' '}
                    <span className="text-[#3730A3]">{activeTask.target_text}</span>
                    <div className="mt-1">{definitions[bRel]}</div>
                  </div>
                  <div className="grid gap-3 sm:grid-cols-2">
                    <label>
                      <span className="font-medium">Relation Label</span>
                      <select
                        value={bRel}
                        onChange={(e) => setBRel(e.target.value)}
                        className="mt-1 w-full rounded border border-[#CBD5E1] p-1.5"
                      >
                        <option value="PATIENT_REPORTED_ASSOCIATION">PATIENT_REPORTED_ASSOCIATION</option>
                        <option value="TREATMENT_FOR">TREATMENT_FOR</option>
                        <option value="NO_RELATION">NO_RELATION</option>
                        <option value="UNCERTAIN">UNCERTAIN</option>
                      </select>
                    </label>
                    <label>
                      <span className="font-medium">Assertion</span>
                      <select
                        value={bAss}
                        onChange={(e) => setBAss(e.target.value)}
                        className="mt-1 w-full rounded border border-[#CBD5E1] p-1.5"
                      >
                        <option value="PRESENT">PRESENT</option>
                        <option value="NEGATED">NEGATED</option>
                        <option value="HYPOTHETICAL">HYPOTHETICAL</option>
                        <option value="HISTORICAL">HISTORICAL</option>
                        <option value="PRE_EXISTING">PRE_EXISTING</option>
                        <option value="UNCERTAIN">UNCERTAIN</option>
                      </select>
                    </label>
                    <label>
                      <span className="font-medium">Temporal</span>
                      <select
                        value={bTemp}
                        onChange={(e) => setBTemp(e.target.value)}
                        className="mt-1 w-full rounded border border-[#CBD5E1] p-1.5"
                      >
                        <option value="UNCLEAR">UNCLEAR</option>
                        <option value="BEFORE_MEDICATION">BEFORE_MEDICATION</option>
                        <option value="AFTER_MEDICATION">AFTER_MEDICATION</option>
                        <option value="DURING_MEDICATION">DURING_MEDICATION</option>
                      </select>
                    </label>
                    <label>
                      <span className="font-medium">Outcome</span>
                      <select
                        value={bOut}
                        onChange={(e) => setBOut(e.target.value)}
                        className="mt-1 w-full rounded border border-[#CBD5E1] p-1.5"
                      >
                        <option value="UNKNOWN">UNKNOWN</option>
                        <option value="IMPROVED">IMPROVED</option>
                        <option value="WORSENED">WORSENED</option>
                        <option value="UNCHANGED">UNCHANGED</option>
                        <option value="MEDICATION_STOPPED">MEDICATION_STOPPED</option>
                      </select>
                    </label>
                  </div>
                  <input
                    type="text"
                    placeholder="Evidence rationale..."
                    value={bNotes}
                    onChange={(e) => setBNotes(e.target.value)}
                    className="w-full rounded border border-[#CBD5E1] p-2"
                  />
                  <div className="flex flex-wrap gap-2">
                    <button type="submit" className="rounded-lg bg-[#0F766E] px-4 py-2 font-medium text-white">
                      Submit Blind Annotation
                    </button>
                    {role === 'admin' && (
                      <button
                        type="button"
                        onClick={handleAdjudicate}
                        className="rounded-lg bg-[#3730A3] px-4 py-2 font-medium text-white"
                      >
                        Adjudicate into medisense_reviewed_v1
                      </button>
                    )}
                  </div>
                  {!blindMode && activeTask.submissions && activeTask.submissions.length > 0 && (
                    <div className="rounded border border-[#CBD5E1] bg-[#F8FAFC] p-3">
                      <div className="font-semibold text-[#14222B]">Independent Submissions (Adjudicator View)</div>
                      {activeTask.submissions.map((s) => (
                        <div key={s.submission_id} className="mt-1 font-mono text-[11px]">
                          {s.annotator_id}: {s.relation_label} | {s.assertion_label} | {s.temporal_label}
                        </div>
                      ))}
                    </div>
                  )}
                </form>
              )}
            </div>
          </div>
        </div>
      )}
    </div>
  );
}
