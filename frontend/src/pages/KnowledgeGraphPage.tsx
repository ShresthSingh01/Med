import { useEffect, useMemo, useState } from 'react';
import {
  Background,
  Controls,
  MarkerType,
  ReactFlow,
  type Edge,
  type Node,
} from '@xyflow/react';
import '@xyflow/react/dist/style.css';
import { Filter, Info } from 'lucide-react';
import { api } from '../services/apiClient';
import type { GraphPayload } from '../types/api';
import { AssertionBadge, ProvenanceBadge, RelationBadge } from '../components/ProvenanceBadge';

export function KnowledgeGraphPage() {
  const [graph, setGraph] = useState<GraphPayload | null>(null);
  const [includeUnreviewed, setIncludeUnreviewed] = useState(false);
  const [includeUncertain, setIncludeUncertain] = useState(false);
  const [includeRejected, setIncludeRejected] = useState(false);
  const [relationFilter, setRelationFilter] = useState('');
  const [selectedEdgeId, setSelectedEdgeId] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);

  const loadGraph = async () => {
    setError(null);
    try {
      const data = await api.graphRelations({
        includeUnreviewed,
        includeUncertain,
        includeRejected,
        relationLabel: relationFilter || undefined,
      });
      setGraph(data);
      if (data.edges.length > 0 && !selectedEdgeId) {
        setSelectedEdgeId(data.edges[0].edge_id);
      }
    } catch (e: any) {
      setError(e.message);
    }
  };

  useEffect(() => {
    loadGraph();
  }, [includeUnreviewed, includeUncertain, includeRejected, relationFilter]);

  const { flowNodes, flowEdges } = useMemo(() => {
    if (!graph) return { flowNodes: [] as Node[], flowEdges: [] as Edge[] };

    const drugs = graph.nodes.filter((n) => n.node_type === 'DRUG');
    const targets = graph.nodes.filter((n) => n.node_type === 'SYMPTOM_DISORDER');

    const nodes: Node[] = [
      ...drugs.map((n, idx) => ({
        id: n.id,
        position: { x: 80, y: 50 + idx * 95 },
        data: { label: `DRUG: ${n.label}` },
        style: {
          background: '#CCFBF1',
          border: '1px solid #0F766E',
          color: '#115E59',
          borderRadius: 10,
          fontSize: 12,
          fontWeight: 600,
          padding: '8px 12px',
          width: 210,
        },
      })),
      ...targets.map((n, idx) => ({
        id: n.id,
        position: { x: 460, y: 40 + idx * 85 },
        data: { label: n.label },
        style: {
          background: '#E0E7FF',
          border: '1px solid #4338CA',
          color: '#312E81',
          borderRadius: 10,
          fontSize: 12,
          fontWeight: 600,
          padding: '8px 12px',
          width: 230,
        },
      })),
    ];

    const edges: Edge[] = graph.edges.map((e) => {
      const isTreat = e.label === 'TREATMENT_FOR';
      const isUncertain = e.label === 'UNCERTAIN' || e.label === 'NO_RELATION';
      const stroke = isTreat ? '#059669' : isUncertain ? '#94A3B8' : '#2563EB';
      return {
        id: e.edge_id,
        source: e.source,
        target: e.target,
        label: `${e.label} (${e.evidence_count})`,
        animated: e.review_states['PENDING'] ? false : true,
        style: {
          stroke,
          strokeWidth: Math.min(4, 1.5 + e.evidence_count * 0.5),
          strokeDasharray: isUncertain ? '5 4' : undefined,
        },
        markerEnd: { type: MarkerType.ArrowClosed, color: stroke },
      };
    });

    return { flowNodes: nodes, flowEdges: edges };
  }, [graph]);

  const activeEdge = graph?.edges.find((e) => e.edge_id === selectedEdgeId) ?? null;

  return (
    <div className="space-y-5">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h1 className="font-serif text-2xl font-semibold text-[#14222B]">Evidence-Backed Knowledge Graph</h1>
          <p className="text-sm text-[#526573]">
            {graph?.semantic_notice ??
              'Edges represent extracted or reviewed textual relationships, not confirmed medical causation.'}
          </p>
        </div>
      </div>

      {/* Graph controls (PRD 11.2: exclude unreviewed, uncertain, rejected by default) */}
      <div className="flex flex-wrap items-center gap-4 rounded-xl border border-[#DCE3E8] bg-white p-4 text-xs text-[#334155]">
        <span className="inline-flex items-center gap-1.5 font-semibold text-[#14222B]">
          <Filter className="h-3.5 w-3.5 text-[#0F766E]" /> Provenance Filters:
        </span>
        <label className="flex items-center gap-1.5">
          <input
            type="checkbox"
            checked={includeUnreviewed}
            onChange={(e) => setIncludeUnreviewed(e.target.checked)}
          />
          Include Unreviewed (PENDING)
        </label>
        <label className="flex items-center gap-1.5">
          <input
            type="checkbox"
            checked={includeUncertain}
            onChange={(e) => setIncludeUncertain(e.target.checked)}
          />
          Include UNCERTAIN
        </label>
        <label className="flex items-center gap-1.5">
          <input
            type="checkbox"
            checked={includeRejected}
            onChange={(e) => setIncludeRejected(e.target.checked)}
          />
          Include REJECTED
        </label>
        <select
          aria-label="Filter relation type"
          value={relationFilter}
          onChange={(e) => setRelationFilter(e.target.value)}
          className="ml-auto rounded border border-[#CBD5E1] bg-white px-2.5 py-1.5 text-xs text-[#14222B]"
        >
          <option value="">All relation labels</option>
          <option value="PATIENT_REPORTED_ASSOCIATION">PATIENT_REPORTED_ASSOCIATION</option>
          <option value="TREATMENT_FOR">TREATMENT_FOR</option>
          <option value="NO_RELATION">NO_RELATION</option>
          <option value="UNCERTAIN">UNCERTAIN</option>
        </select>
      </div>

      {error && (
        <div className="rounded-lg border border-[#FDE68A] bg-[#FFFBEB] px-4 py-3 text-xs text-[#92400E]">{error}</div>
      )}

      <div className="grid gap-6 lg:grid-cols-12">
        <div className="h-[520px] rounded-xl border border-[#DCE3E8] bg-white lg:col-span-8">
          {flowEdges.length === 0 ? (
            <div className="flex h-full flex-col items-center justify-center p-8 text-center">
              <p className="text-sm font-medium text-[#334155]">No reviewed edges match the current filters.</p>
              <p className="mt-1 max-w-md text-xs text-[#64748B]">
                By design (PRD 11.2), the Knowledge Graph hides unreviewed, uncertain, and rejected predictions until
                reviewed or explicitly toggled on above.
              </p>
            </div>
          ) : (
            <ReactFlow
              nodes={flowNodes}
              edges={flowEdges}
              fitView
              onEdgeClick={(_, edge) => setSelectedEdgeId(edge.id)}
            >
              <Background color="#E2E8F0" gap={18} />
              <Controls />
            </ReactFlow>
          )}
        </div>

        {/* Evidence Side Panel */}
        <div className="rounded-xl border border-[#DCE3E8] bg-white p-5 lg:col-span-4">
          <div className="flex items-center gap-2">
            <Info className="h-4 w-4 text-[#0F766E]" />
            <h2 className="text-sm font-semibold text-[#14222B]">Edge Evidence Inspector</h2>
          </div>
          {!activeEdge ? (
            <p className="mt-4 text-xs text-[#64748B]">Click any edge in the graph to inspect underlying source quotes.</p>
          ) : (
            <div className="mt-4 space-y-3 text-xs">
              <div>
                <div className="font-semibold text-[#14222B]">
                  {activeEdge.drug} → {activeEdge.target}
                </div>
                <div className="mt-1.5 flex flex-wrap gap-1.5">
                  <RelationBadge label={activeEdge.label} />
                  <span className="rounded bg-[#F1F5F9] px-2 py-0.5 font-mono text-[11px] text-[#334155]">
                    {activeEdge.evidence_count} evidence(s)
                  </span>
                </div>
              </div>
              <div className="text-[11px] text-[#526573]">
                Sources: {activeEdge.source_types.join(', ')} • States:{' '}
                {Object.entries(activeEdge.review_states)
                  .map(([k, v]) => `${k}:${v}`)
                  .join(', ')}
              </div>
              <div className="space-y-2.5 pt-1">
                {activeEdge.evidences.map((ev) => (
                  <div key={ev.relation_id} className="rounded-lg border border-[#E2E8F0] bg-[#FAFBFD] p-3">
                    <div className="flex flex-wrap items-center justify-between gap-1">
                      <span className="font-mono text-[10px] text-[#526573]">{ev.source_doc_key}</span>
                      <AssertionBadge assertion={ev.assertion} />
                    </div>
                    <p className="mt-1.5 leading-relaxed text-[#14222B]">“{ev.quote}”</p>
                    <div className="mt-2 flex items-center justify-between">
                      <ProvenanceBadge origin={ev.origin} />
                      <span className="font-mono text-[10px] text-[#64748B]">{ev.review_state}</span>
                    </div>
                  </div>
                ))}
              </div>
            </div>
          )}
        </div>
      </div>
    </div>
  );
}
