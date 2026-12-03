import { useEffect, useState } from 'react';
import { Bar, BarChart, CartesianGrid, ResponsiveContainer, Tooltip, XAxis, YAxis } from 'recharts';
import { Database, FileText, Play, RefreshCw } from 'lucide-react';
import { api } from '../services/apiClient';
import type { AnalyticsSummary, RoleName } from '../types/api';

interface Props {
  role: RoleName;
  onGoToAnalyzer: () => void;
}

export function OverviewPage({ role, onGoToAnalyzer }: Props) {
  const [summary, setSummary] = useState<AnalyticsSummary | null>(null);
  const [metrics, setMetrics] = useState<any>(null);
  const [sourceFilter, setSourceFilter] = useState<string>('');
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [batchMsg, setBatchMsg] = useState<string | null>(null);

  const loadData = async () => {
    setLoading(true);
    setError(null);
    try {
      const [sumData, metData] = await Promise.all([
        api.analyticsSummary(sourceFilter || undefined),
        api.modelMetrics(),
      ]);
      setSummary(sumData);
      setMetrics(metData);
    } catch (e: any) {
      setError(e.message);
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    loadData();
  }, [sourceFilter]);

  const handleRunDevBatch = async () => {
    try {
      setBatchMsg('Queuing CADECv2 dev batch (20 posts)...');
      const job = await api.createBatchJob('dev', 20, 'baseline');
      setBatchMsg(`Batch job ${job.job_id} queued (${job.status}). Refreshing shortly...`);
      setTimeout(loadData, 2500);
    } catch (e: any) {
      setBatchMsg(`Batch failed: ${e.message}`);
    }
  };

  const relChartData = summary
    ? Object.entries(summary.relation_breakdown).map(([name, count]) => ({ name, count }))
    : [];

  const txF1 = metrics?.supervised_ner?.transformer?.native_5class_all?.micro_f1;
  const baseF1 = metrics?.supervised_ner?.baseline?.native_5class_all?.micro_f1;

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h1 className="font-serif text-2xl font-semibold text-[#14222B]">Pharmacovigilance Research Overview</h1>
          <p className="text-sm text-[#526573]">
            Live database metrics computed from persisted analysis runs, CADECv2 provenance, and frozen evaluation artifacts.
          </p>
        </div>
        <div className="flex flex-wrap items-center gap-2">
          <select
            aria-label="Filter by source type"
            value={sourceFilter}
            onChange={(e) => setSourceFilter(e.target.value)}
            className="rounded-lg border border-[#CBD5E1] bg-white px-3 py-2 text-xs font-medium text-[#14222B]"
          >
            <option value="">All persisted sources</option>
            <option value="manual_demo">Manual / Synthetic Demo</option>
            <option value="cadec_sample">CADECv2 Sample</option>
            <option value="cadec_batch">CADECv2 Batch</option>
          </select>
          <button
            type="button"
            onClick={loadData}
            className="inline-flex items-center gap-1.5 rounded-lg border border-[#CBD5E1] bg-white px-3 py-2 text-xs font-medium text-[#14222B] hover:bg-[#F1F5F9]"
          >
            <RefreshCw className="h-3.5 w-3.5" /> Refresh
          </button>
          {role === 'admin' && (
            <button
              type="button"
              onClick={handleRunDevBatch}
              className="inline-flex items-center gap-1.5 rounded-lg border border-[#0F766E] bg-[#0F766E] px-3 py-2 text-xs font-medium text-white hover:bg-[#0D655E]"
            >
              <Play className="h-3.5 w-3.5" /> Run CADECv2 Dev Batch (20)
            </button>
          )}
        </div>
      </div>

      {batchMsg && (
        <div className="rounded-lg border border-[#BAE6FD] bg-[#F0F9FF] px-4 py-2.5 text-xs text-[#0369A1]">
          {batchMsg}
        </div>
      )}

      {error && (
        <div className="rounded-lg border border-[#FDE68A] bg-[#FFFBEB] px-4 py-3 text-sm text-[#92400E]">
          {error} (Switch role to Analyst, Reviewer, or Admin to inspect persisted analytics.)
        </div>
      )}

      {/* KPI cards */}
      <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
        <div className="rounded-xl border border-[#DCE3E8] bg-white p-4">
          <span className="text-xs font-medium uppercase tracking-wider text-[#526573]">Persisted Documents</span>
          <div className="mt-2 font-mono text-2xl font-semibold text-[#14222B]">
            {loading ? '—' : summary?.totals.documents ?? 0}
          </div>
          <p className="mt-1 text-xs text-[#64748B]">Runs: {summary?.totals.analysis_runs ?? 0}</p>
        </div>

        <div className="rounded-xl border border-[#DCE3E8] bg-white p-4">
          <span className="text-xs font-medium uppercase tracking-wider text-[#526573]">Extracted Relations</span>
          <div className="mt-2 font-mono text-2xl font-semibold text-[#14222B]">
            {loading ? '—' : summary?.totals.relations ?? 0}
          </div>
          <p className="mt-1 text-xs text-[#64748B]">
            Reviewed: {summary?.totals.reviewed_relations ?? 0} • Pending: {summary?.totals.pending_reviews ?? 0}
          </p>
        </div>

        <div className="rounded-xl border border-[#DCE3E8] bg-white p-4">
          <span className="text-xs font-medium uppercase tracking-wider text-[#526573]">Held-Out NER (Test 708)</span>
          <div className="mt-2 font-mono text-2xl font-semibold text-[#0F766E]">
            {txF1 !== undefined ? txF1.toFixed(4) : baseF1 !== undefined ? baseF1.toFixed(4) : '—'}
          </div>
          <p className="mt-1 text-xs text-[#64748B]">
            {txF1 !== undefined
              ? `Electra-Small micro-F1 (Baseline: ${baseF1?.toFixed(4)})`
              : 'Baseline Lexicon+BIO micro-F1'}
          </p>
        </div>

        <div className="rounded-xl border border-[#DCE3E8] bg-white p-4">
          <span className="text-xs font-medium uppercase tracking-wider text-[#526573]">Proxy FP Reduction (E1→E3)</span>
          <div className="mt-2 font-mono text-2xl font-semibold text-[#3730A3]">
            {metrics?.cadecv2_entity_role_proxy?.false_positive_reduction_e1_to_e3_pct !== undefined
              ? `${metrics.cadecv2_entity_role_proxy.false_positive_reduction_e1_to_e3_pct}%`
              : '—'}
          </div>
          <p className="mt-1 text-xs text-[#64748B]">CADECv2 EntityRole Proxy (not pairwise gold)</p>
        </div>
      </div>

      {/* Main grid: Relation breakdown + Corpus provenance */}
      <div className="grid gap-6 lg:grid-cols-12">
        <div className="rounded-xl border border-[#DCE3E8] bg-white p-5 lg:col-span-7">
          <h2 className="text-sm font-semibold text-[#14222B]">Relation Label Breakdown (Persisted Runs)</h2>
          <p className="mt-0.5 text-xs text-[#526573]">
            Denominator = {summary?.totals.relations ?? 0} candidate pairs. Empty state shown until documents are analyzed.
          </p>
          {relChartData.length === 0 ? (
            <div className="mt-6 flex flex-col items-center justify-center rounded-lg border border-dashed border-[#CBD5E1] py-12 text-center">
              <FileText className="h-8 w-8 text-[#94A3B8]" />
              <p className="mt-2 text-sm text-[#475569]">No persisted relations yet.</p>
              <button
                type="button"
                onClick={onGoToAnalyzer}
                className="mt-3 rounded-lg bg-[#0F766E] px-4 py-2 text-xs font-medium text-white hover:bg-[#0D655E]"
              >
                Open Discussion Analyzer
              </button>
            </div>
          ) : (
            <div className="mt-4 h-64 w-full">
              <ResponsiveContainer width="100%" height="100%">
                <BarChart data={relChartData} margin={{ top: 10, right: 20, left: 0, bottom: 10 }}>
                  <CartesianGrid strokeDasharray="3 3" stroke="#E2E8F0" />
                  <XAxis dataKey="name" tick={{ fontSize: 11, fill: '#475569' }} />
                  <YAxis allowDecimals={false} tick={{ fontSize: 11, fill: '#475569' }} />
                  <Tooltip />
                  <Bar dataKey="count" fill="#0F766E" radius={[6, 6, 0, 0]} />
                </BarChart>
              </ResponsiveContainer>
            </div>
          )}
        </div>

        <div className="rounded-xl border border-[#DCE3E8] bg-white p-5 lg:col-span-5">
          <div className="flex items-center gap-2">
            <Database className="h-4 w-4 text-[#0F766E]" />
            <h2 className="text-sm font-semibold text-[#14222B]">Dataset Provenance & Audit</h2>
          </div>
          <div className="mt-3 space-y-2.5 text-xs text-[#334155]">
            <div className="rounded-lg border border-[#E2E8F0] bg-[#FAFBFD] p-3">
              <div className="font-semibold text-[#14222B]">CADECv2 (CSIRO DAP, CC BY 4.0)</div>
              <div className="mt-1 font-mono text-[11px] text-[#526573]">DOI: 10.25919/3v5b-k950</div>
              <div className="mt-1.5 grid grid-cols-2 gap-1 text-[11px]">
                <span>Matched docs: 3,530</span>
                <span>Quarantined .ann: 18</span>
                <span>Train: 2,472</span>
                <span>Dev: 350 / Test: 708</span>
              </div>
            </div>
            <div className="rounded-lg border border-[#E2E8F0] bg-[#FAFBFD] p-3">
              <div className="font-semibold text-[#14222B]">Separation Guarantee</div>
              <p className="mt-1 leading-relaxed text-[#526573]">
                CADECv2 contains 0 gold R/A/M tags. All pairwise relations & assertions are explicitly tagged as{' '}
                <code className="font-mono">rule_based_inference</code> until reviewed in the Blind Annotation Studio.
              </p>
            </div>
          </div>
        </div>
      </div>
    </div>
  );
}
