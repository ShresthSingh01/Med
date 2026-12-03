import { useEffect, useState } from 'react';
import { Activity, BarChart3, CheckSquare, GitFork, Microscope, TrendingUp } from 'lucide-react';
import { ResearchBanner } from './components/ResearchBanner';
import { AnalyzerPage } from './pages/AnalyzerPage';
import { EvaluationPage } from './pages/EvaluationPage';
import { KnowledgeGraphPage } from './pages/KnowledgeGraphPage';
import { OverviewPage } from './pages/OverviewPage';
import { ReviewQueuePage } from './pages/ReviewQueuePage';
import { TrendsPage } from './pages/TrendsPage';
import { loginRole } from './services/apiClient';
import type { RoleName } from './types/api';

type PageId = 'overview' | 'analyzer' | 'graph' | 'trends' | 'evaluation' | 'reviews';

const NAV_ITEMS: Array<{ id: PageId; label: string; icon: typeof Activity }> = [
  { id: 'overview', label: 'Overview', icon: Activity },
  { id: 'analyzer', label: 'Discussion Analyzer', icon: Microscope },
  { id: 'graph', label: 'Knowledge Graph', icon: GitFork },
  { id: 'trends', label: 'Trend Analytics', icon: TrendingUp },
  { id: 'evaluation', label: 'Model Evaluation', icon: BarChart3 },
  { id: 'reviews', label: 'Review & Blind Studio', icon: CheckSquare },
];

export function App() {
  const [page, setPage] = useState<PageId>('analyzer');
  const [role, setRole] = useState<RoleName>('admin');
  const [ready, setReady] = useState(false);

  const switchRole = async (nextRole: RoleName) => {
    setReady(false);
    await loginRole(`showcase_${nextRole}`, nextRole);
    setRole(nextRole);
    setReady(true);
  };

  useEffect(() => {
    switchRole('admin');
  }, []);

  return (
    <div className="min-h-screen bg-[#F6F8FA] text-[#14222B]">
      <ResearchBanner />

      <header className="border-b border-[#DCE3E8] bg-white">
        <div className="mx-auto flex max-w-7xl flex-wrap items-center justify-between gap-4 px-4 py-3.5">
          <div className="flex items-center gap-3">
            <div className="flex h-9 w-9 items-center justify-center rounded-lg bg-[#0F766E] font-serif text-lg font-semibold text-white">
              M
            </div>
            <div>
              <div className="font-serif text-lg font-semibold leading-tight text-[#14222B]">MediSense AI</div>
              <div className="text-[11px] text-[#526573]">Pharmacovigilance NLP Research Prototype</div>
            </div>
          </div>

          <nav aria-label="Primary navigation" className="flex flex-wrap items-center gap-1">
            {NAV_ITEMS.map(({ id, label, icon: Icon }) => (
              <button
                type="button"
                key={id}
                onClick={() => setPage(id)}
                className={`inline-flex items-center gap-1.5 rounded-lg px-3 py-1.5 text-xs font-medium transition ${
                  page === id
                    ? 'bg-[#EEF4F7] text-[#0F766E]'
                    : 'text-[#475569] hover:bg-[#F1F5F9] hover:text-[#14222B]'
                }`}
              >
                <Icon className="h-3.5 w-3.5" />
                {label}
              </button>
            ))}
          </nav>

          <div className="flex items-center gap-2 text-xs">
            <span className="text-[#526573]">Session Role:</span>
            <select
              aria-label="Select prototype user role"
              value={role}
              onChange={(e) => switchRole(e.target.value as RoleName)}
              className="rounded-lg border border-[#CBD5E1] bg-[#FAFBFD] px-2.5 py-1.5 font-medium text-[#14222B]"
            >
              <option value="admin">Project Administrator</option>
              <option value="reviewer">Reviewer / Annotator</option>
              <option value="analyst">Research Analyst</option>
              <option value="demo">Demo / Evaluator (Read-only)</option>
            </select>
          </div>
        </div>
      </header>

      <main className="mx-auto max-w-7xl px-4 py-6">
        {!ready ? (
          <div className="p-8 text-sm text-[#526573]">Initializing research session...</div>
        ) : (
          <>
            {page === 'overview' && <OverviewPage role={role} onGoToAnalyzer={() => setPage('analyzer')} />}
            {page === 'analyzer' && <AnalyzerPage role={role} />}
            {page === 'graph' && <KnowledgeGraphPage />}
            {page === 'trends' && <TrendsPage role={role} />}
            {page === 'evaluation' && <EvaluationPage />}
            {page === 'reviews' && <ReviewQueuePage role={role} />}
          </>
        )}
      </main>
    </div>
  );
}

export default App;
