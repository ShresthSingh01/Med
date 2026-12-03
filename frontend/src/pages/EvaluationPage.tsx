import { useEffect, useState } from 'react';
import { Bar, BarChart, CartesianGrid, Legend, ResponsiveContainer, Tooltip, XAxis, YAxis } from 'recharts';
import { ShieldCheck } from 'lucide-react';
import { api } from '../services/apiClient';
import { ProvenanceBadge } from '../components/ProvenanceBadge';

export function EvaluationPage() {
  const [data, setData] = useState<any>(null);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    api
      .modelMetrics()
      .then(setData)
      .catch((e: any) => setError(e.message));
  }, []);

  if (error) {
    return (
      <div className="rounded-lg border border-[#FDE68A] bg-[#FFFBEB] p-4 text-sm text-[#92400E]">
        {error} (Switch role to Analyst, Reviewer, or Admin to view model metrics.)
      </div>
    );
  }
  if (!data) {
    return <div className="p-8 text-sm text-[#526573]">Loading frozen evaluation artifacts...</div>;
  }

  const baseNer = data.supervised_ner?.baseline?.native_5class_all;
  const txNer = data.supervised_ner?.transformer?.native_5class_all;
  const docCls = data.supervised_classification?.models?.['doc-multilabel-tfidf-logreg-v1'];
  const spanRole = data.supervised_classification?.models?.['span-role-logreg-v1'];
  const proxy = data.cadecv2_entity_role_proxy;
  const syn = data.synthetic_eval_v1;
  const rev = data.medisense_reviewed_v1;
  const op = data.operational;

  const nerClassRows = Object.keys(baseNer?.per_class ?? {}).map((cls) => ({
    cls,
    baseline_f1: baseNer.per_class[cls]?.f1 ?? 0,
    transformer_f1: txNer?.per_class?.[cls]?.f1 ?? 0,
    support: baseNer.per_class[cls]?.support ?? 0,
  }));

  const ablationChart = proxy
    ? [
        {
          stage: 'E1 Co-occurrence',
          precision: proxy.experiments.E1_cooccurrence_baseline.precision,
          recall: proxy.experiments.E1_cooccurrence_baseline.recall,
          f1: proxy.experiments.E1_cooccurrence_baseline.f1,
          fp: proxy.experiments.E1_cooccurrence_baseline.false_positives,
        },
        {
          stage: 'E2 + Relation',
          precision: proxy.experiments.E2_relation_classifier.precision,
          recall: proxy.experiments.E2_relation_classifier.recall,
          f1: proxy.experiments.E2_relation_classifier.f1,
          fp: proxy.experiments.E2_relation_classifier.false_positives,
        },
        {
          stage: 'E3 + Context/Negation',
          precision: proxy.experiments.E3_relation_plus_assertion.precision,
          recall: proxy.experiments.E3_relation_plus_assertion.recall,
          f1: proxy.experiments.E3_relation_plus_assertion.f1,
          fp: proxy.experiments.E3_relation_plus_assertion.false_positives,
        },
      ]
    : [];

  return (
    <div className="space-y-6">
      <div>
        <h1 className="font-serif text-2xl font-semibold text-[#14222B]">Model & Pipeline Evaluation</h1>
        <p className="text-sm text-[#526573]">
          Computed from frozen CADECv2 splits (`train=2,472`, `dev=350`, `test=708`). Every evaluation track is
          reported separately—never combined into one misleading accuracy.
        </p>
      </div>

      {/* Policy Banner */}
      <div className="flex items-start gap-2.5 rounded-xl border border-[#CBD5E1] bg-[#F8FAFC] p-4 text-xs text-[#334155]">
        <ShieldCheck className="mt-0.5 h-4 w-4 shrink-0 text-[#0F766E]" />
        <div>
          <strong className="text-[#14222B]">Evaluation Separation Policy: </strong>
          {data.reporting_policy}
        </div>
      </div>

      {/* Track 1: Supervised NER (Baseline vs Electra-Small) */}
      <div className="rounded-xl border border-[#DCE3E8] bg-white p-5">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <div>
            <h2 className="text-sm font-semibold text-[#14222B]">
              1. Supervised NER (Strict Exact Span + Exact Label on CADECv2 Test N=708)
            </h2>
            <p className="text-xs text-[#526573]">
              Baseline (`ner-lexicon-bio-v1`) vs. CPU Transformer (`ner-electra-small-v1`). Includes discontinuous spans (
              {baseNer?.discontinuous_gold_count ?? 0} in test).
            </p>
          </div>
          <ProvenanceBadge origin="supervised_prediction" />
        </div>

        <div className="mt-4 grid gap-4 sm:grid-cols-4">
          <div className="rounded-lg border border-[#E2E8F0] bg-[#FAFBFD] p-3">
            <div className="text-[11px] text-[#526573]">Baseline Micro F1</div>
            <div className="mt-1 font-mono text-xl font-semibold text-[#14222B]">
              {baseNer?.micro_f1?.toFixed(4) ?? '—'}
            </div>
          </div>
          <div className="rounded-lg border border-[#E2E8F0] bg-[#FAFBFD] p-3">
            <div className="text-[11px] text-[#526573]">Electra-Small Micro F1</div>
            <div className="mt-1 font-mono text-xl font-semibold text-[#0F766E]">
              {txNer ? txNer.micro_f1.toFixed(4) : 'Training...'}
            </div>
          </div>
          <div className="rounded-lg border border-[#E2E8F0] bg-[#FAFBFD] p-3">
            <div className="text-[11px] text-[#526573]">Electra Contiguous-Only F1</div>
            <div className="mt-1 font-mono text-xl font-semibold text-[#3730A3]">
              {data.supervised_ner?.transformer?.native_5class_contiguous_only?.micro_f1?.toFixed(4) ?? '—'}
            </div>
          </div>
          <div className="rounded-lg border border-[#E2E8F0] bg-[#FAFBFD] p-3">
            <div className="text-[11px] text-[#526573]">CPU Inference Latency</div>
            <div className="mt-1 font-mono text-xl font-semibold text-[#14222B]">
              {op ? `${op.mean_latency_ms} ms/doc` : '—'}
            </div>
          </div>
        </div>

        <div className="mt-4 h-64 w-full">
          <ResponsiveContainer width="100%" height="100%">
            <BarChart data={nerClassRows}>
              <CartesianGrid strokeDasharray="3 3" stroke="#E2E8F0" />
              <XAxis dataKey="cls" tick={{ fontSize: 12 }} />
              <YAxis domain={[0, 1]} tick={{ fontSize: 11 }} />
              <Tooltip />
              <Legend />
              <Bar dataKey="baseline_f1" name="Baseline F1" fill="#64748B" radius={[4, 4, 0, 0]} />
              {txNer && <Bar dataKey="transformer_f1" name="Electra-Small F1" fill="#0F766E" radius={[4, 4, 0, 0]} />}
            </BarChart>
          </ResponsiveContainer>
        </div>
      </div>

      {/* Track 2: Multi-Label Classification */}
      <div className="rounded-xl border border-[#DCE3E8] bg-white p-5">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <div>
            <h2 className="text-sm font-semibold text-[#14222B]">
              2. Supervised Multi-Label Document & Span-Role Classification (CADECv2 Test N=708)
            </h2>
            <p className="text-xs text-[#526573]">{data.supervised_classification?.note}</p>
          </div>
          <ProvenanceBadge origin="supervised_prediction" />
        </div>

        <div className="mt-4 grid gap-4 md:grid-cols-3">
          {docCls &&
            (['ade_present', 'indication_present'] as const).map((head) => {
              const m = docCls[head];
              return (
                <div key={head} className="rounded-lg border border-[#E2E8F0] bg-[#FAFBFD] p-4 text-xs">
                  <div className="font-semibold text-[#14222B]">{head} (LogReg)</div>
                  <div className="mt-2 grid grid-cols-2 gap-1 font-mono">
                    <span>F1: {m.f1}</span>
                    <span>PR-AUC: {m.pr_auc}</span>
                    <span>Precision: {m.precision}</span>
                    <span>Recall: {m.recall}</span>
                    <span>Pos support: {m.support_positive}</span>
                    <span>Neg support: {m.support_negative}</span>
                  </div>
                  <div className="mt-2 text-[11px] text-[#526573]">
                    Confusion Matrix [[TN,FP],[FN,TP]]: {JSON.stringify(m.confusion_matrix.matrix)}
                  </div>
                </div>
              );
            })}
          {spanRole && (
            <div className="rounded-lg border border-[#E2E8F0] bg-[#FAFBFD] p-4 text-xs">
              <div className="font-semibold text-[#14222B]">Span Role (ADR vs Disease/Symptom)</div>
              <div className="mt-2 grid grid-cols-2 gap-1 font-mono">
                <span>F1: {spanRole.f1}</span>
                <span>PR-AUC: {spanRole.pr_auc}</span>
                <span>Precision: {spanRole.precision}</span>
                <span>Recall: {spanRole.recall}</span>
                <span>ADR support: {spanRole.support_positive}</span>
                <span>Ind support: {spanRole.support_negative}</span>
              </div>
              <div className="mt-2 text-[11px] text-[#526573]">
                Confusion Matrix: {JSON.stringify(spanRole.confusion_matrix.matrix)}
              </div>
            </div>
          )}
        </div>
      </div>

      {/* Track 3: Resource A (Proxy) + Resource B (Synthetic) + Resource C (Human Reviewed) */}
      <div className="grid gap-6 lg:grid-cols-12">
        <div className="rounded-xl border border-[#DCE3E8] bg-white p-5 lg:col-span-7">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <div>
              <h2 className="text-sm font-semibold text-[#14222B]">
                3A. CADECv2_EntityRole_Proxy (Ablation E1 → E3)
              </h2>
              <p className="text-xs text-[#526573]">{proxy?.disclaimer}</p>
            </div>
            <ProvenanceBadge origin="rule_based_inference" />
          </div>

          <div className="mt-3 text-xs text-[#334155]">
            Candidate pairs evaluated: <strong className="font-mono">{proxy?.candidate_pair_count ?? 0}</strong> • False
            Positive reduction (E1 → E3):{' '}
            <strong className="font-mono text-[#0F766E]">{proxy?.false_positive_reduction_e1_to_e3_pct ?? 0}%</strong>
          </div>

          <div className="mt-4 h-56 w-full">
            <ResponsiveContainer width="100%" height="100%">
              <BarChart data={ablationChart}>
                <CartesianGrid strokeDasharray="3 3" stroke="#E2E8F0" />
                <XAxis dataKey="stage" tick={{ fontSize: 11 }} />
                <YAxis domain={[0, 1]} tick={{ fontSize: 11 }} />
                <Tooltip />
                <Legend />
                <Bar dataKey="precision" name="Precision" fill="#0F766E" radius={[4, 4, 0, 0]} />
                <Bar dataKey="recall" name="Recall" fill="#3730A3" radius={[4, 4, 0, 0]} />
                <Bar dataKey="f1" name="F1" fill="#64748B" radius={[4, 4, 0, 0]} />
              </BarChart>
            </ResponsiveContainer>
          </div>
        </div>

        <div className="space-y-4 lg:col-span-5">
          <div className="rounded-xl border border-[#DCE3E8] bg-white p-5">
            <div className="flex items-center justify-between">
              <h2 className="text-sm font-semibold text-[#14222B]">3B. synthetic_eval_v1</h2>
              <ProvenanceBadge origin="synthetic_test" />
            </div>
            <p className="mt-1 text-xs text-[#526573]">{syn?.disclaimer}</p>
            <div className="mt-3 font-mono text-sm text-[#14222B]">
              Checks Passed: {syn?.checks_passed ?? 0} / {syn?.checks_total ?? 0} (
              {((syn?.pass_rate ?? 0) * 100).toFixed(1)}%)
            </div>
          </div>

          <div className="rounded-xl border border-[#DCE3E8] bg-white p-5">
            <div className="flex items-center justify-between">
              <h2 className="text-sm font-semibold text-[#14222B]">3C. medisense_reviewed_v1</h2>
              <ProvenanceBadge origin="human_reviewed" />
            </div>
            <p className="mt-1 text-xs text-[#526573]">{rev?.note}</p>
            <div className="mt-3 space-y-1 font-mono text-xs text-[#14222B]">
              <div>Adjudicated records: {rev?.record_count ?? 0}</div>
              <div>Cohen’s kappa (IAA): {rev?.iaa_cohens_kappa ?? 'Pending dual annotation'}</div>
            </div>
          </div>
        </div>
      </div>
    </div>
  );
}
