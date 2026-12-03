import { useEffect, useState } from 'react';
import { Bar, BarChart, CartesianGrid, Line, LineChart, ResponsiveContainer, Tooltip, XAxis, YAxis } from 'recharts';
import { AlertCircle, Download } from 'lucide-react';
import { api } from '../services/apiClient';
import type { AnalyticsSummary, RoleName } from '../types/api';

interface Props {
  role: RoleName;
}

export function TrendsPage({ role }: Props) {
  const [summary, setSummary] = useState<AnalyticsSummary | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [exportMsg, setExportMsg] = useState<string | null>(null);

  useEffect(() => {
    api
      .analyticsSummary()
      .then(setSummary)
      .catch((e: any) => setError(e.message));
  }, []);

  const handleExport = async (format: 'json' | 'csv', includeRaw: boolean) => {
    setExportMsg(null);
    try {
      const blob = await api.downloadExport(format, includeRaw);
      const url = URL.createObjectURL(blob);
      const a = document.createElement('a');
      a.href = url;
      a.download = `medisense_export.${format}`;
      a.click();
      URL.revokeObjectURL(url);
      setExportMsg(`Exported ${format.toUpperCase()} (${includeRaw ? 'with raw evidence' : 'aggregate only, raw text omitted'}).`);
    } catch (e: any) {
      setExportMsg(`Export blocked: ${e.message}`);
    }
  };

  const boardData = summary
    ? Object.entries(summary.board_breakdown).map(([board, count]) => ({ board, count }))
    : [];

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h1 className="font-serif text-2xl font-semibold text-[#14222B]">Trend Analytics & Exports</h1>
          <p className="text-sm text-[#526573]">
            Aggregate reporting patterns with explicit denominators and reporting-bias caveats.
          </p>
        </div>
        <div className="flex flex-wrap gap-2">
          <button
            type="button"
            onClick={() => handleExport('csv', false)}
            className="inline-flex items-center gap-1.5 rounded-lg border border-[#CBD5E1] bg-white px-3 py-2 text-xs font-medium text-[#14222B] hover:bg-[#F1F5F9]"
          >
            <Download className="h-3.5 w-3.5" /> Export CSV (Safe Aggregate)
          </button>
          <button
            type="button"
            onClick={() => handleExport('json', false)}
            className="inline-flex items-center gap-1.5 rounded-lg border border-[#CBD5E1] bg-white px-3 py-2 text-xs font-medium text-[#14222B] hover:bg-[#F1F5F9]"
          >
            <Download className="h-3.5 w-3.5" /> Export JSON (Provenance Included)
          </button>
          {role === 'admin' && (
            <button
              type="button"
              onClick={() => handleExport('json', true)}
              className="inline-flex items-center gap-1.5 rounded-lg border border-[#0F766E] bg-[#0F766E] px-3 py-2 text-xs font-medium text-white hover:bg-[#0D655E]"
            >
              <Download className="h-3.5 w-3.5" /> Admin Export (With Evidence Text)
            </button>
          )}
        </div>
      </div>

      {exportMsg && (
        <div className="rounded-lg border border-[#BAE6FD] bg-[#F0F9FF] px-4 py-2 text-xs text-[#0369A1]">{exportMsg}</div>
      )}
      {error && (
        <div className="rounded-lg border border-[#FDE68A] bg-[#FFFBEB] px-4 py-3 text-xs text-[#92400E]">{error}</div>
      )}

      {/* Reporting-Bias & Non-Causality Caveat Panel (PRD 11.2) */}
      <div className="rounded-xl border border-[#CBD5E1] bg-[#F8FAFC] p-4 text-xs text-[#334155]">
        <div className="flex items-center gap-2 font-semibold text-[#14222B]">
          <AlertCircle className="h-4 w-4 text-[#0F766E]" /> Reporting-Bias & Methodological Caveats
        </div>
        <ul className="mt-2 list-disc space-y-1 pl-5 text-[#475569]">
          <li>
            Raw mention counts depend on forum volume (e.g., Cymbalta has 1,802 CADECv2 posts vs. Dicofenac 206) and do
            not measure incidence rate or drug safety ranking.
          </li>
          <li>
            Every count below reports its exact denominator (`N = {summary?.totals.relations ?? 0}` extracted candidate
            pairs in the database).
          </li>
        </ul>
      </div>

      <div className="grid gap-6 lg:grid-cols-2">
        <div className="rounded-xl border border-[#DCE3E8] bg-white p-5">
          <h2 className="text-sm font-semibold text-[#14222B]">Analysis Activity Over Time</h2>
          <div className="mt-4 h-60 w-full">
            <ResponsiveContainer width="100%" height="100%">
              <LineChart data={summary?.timeline ?? []}>
                <CartesianGrid strokeDasharray="3 3" stroke="#E2E8F0" />
                <XAxis dataKey="date" tick={{ fontSize: 11 }} />
                <YAxis allowDecimals={false} tick={{ fontSize: 11 }} />
                <Tooltip />
                <Line type="monotone" dataKey="relations" stroke="#0F766E" strokeWidth={2} />
              </LineChart>
            </ResponsiveContainer>
          </div>
        </div>

        <div className="rounded-xl border border-[#DCE3E8] bg-white p-5">
          <h2 className="text-sm font-semibold text-[#14222B]">Breakdown by Source / Drug Board</h2>
          <div className="mt-4 h-60 w-full">
            <ResponsiveContainer width="100%" height="100%">
              <BarChart data={boardData}>
                <CartesianGrid strokeDasharray="3 3" stroke="#E2E8F0" />
                <XAxis dataKey="board" tick={{ fontSize: 11 }} />
                <YAxis allowDecimals={false} tick={{ fontSize: 11 }} />
                <Tooltip />
                <Bar dataKey="count" fill="#3730A3" radius={[5, 5, 0, 0]} />
              </BarChart>
            </ResponsiveContainer>
          </div>
        </div>
      </div>

      {/* Top Pairs Table */}
      <div className="rounded-xl border border-[#DCE3E8] bg-white p-5">
        <h2 className="text-sm font-semibold text-[#14222B]">Top Extracted Drug × Symptom Pairs</h2>
        <div className="mt-3 overflow-x-auto">
          <table className="w-full text-left text-xs">
            <thead className="border-b border-[#E2E8F0] text-[#526573]">
              <tr>
                <th className="py-2 pr-4">Drug</th>
                <th className="py-2 pr-4">Target Symptom / Disorder</th>
                <th className="py-2 pr-4">Effective Label</th>
                <th className="py-2 pr-4">Count</th>
                <th className="py-2">Share (of N={summary?.totals.relations ?? 0})</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-[#F1F5F9]">
              {(summary?.top_pairs ?? []).length === 0 ? (
                <tr>
                  <td colSpan={5} className="py-6 text-center text-[#64748B]">
                    No persisted pairs yet. Run Analyzer or a batch job to populate trends.
                  </td>
                </tr>
              ) : (
                summary!.top_pairs.map((p, idx) => (
                  <tr key={idx}>
                    <td className="py-2 pr-4 font-medium text-[#14222B]">{p.drug}</td>
                    <td className="py-2 pr-4 text-[#334155]">{p.target}</td>
                    <td className="py-2 pr-4 font-mono text-[11px]">{p.label}</td>
                    <td className="py-2 pr-4 font-mono">{p.count}</td>
                    <td className="py-2 font-mono text-[#526573]">
                      {((p.count / Math.max(p.denominator_relations, 1)) * 100).toFixed(1)}%
                    </td>
                  </tr>
                ))
              )}
            </tbody>
          </table>
        </div>
      </div>
    </div>
  );
}
