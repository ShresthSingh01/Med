import { useEffect, useState } from 'react';
import { Loader2, Send, Sparkles } from 'lucide-react';
import { api } from '../services/apiClient';
import type { AnalyzeResponse, RoleName, SampleDiscussion } from '../types/api';
import { AnalysisResultsView } from '../components/AnalysisResultsView';

interface Props {
  role: RoleName;
  onAnalyzed?: () => void;
}

export function AnalyzerPage({ role, onAnalyzed }: Props) {
  const [text, setText] = useState(
    'I take Drug X for migraines, but Drug Y gives me dizziness. I had headaches before starting Drug Y.'
  );
  const [sourceType, setSourceType] = useState<'manual_demo' | 'cadec_sample'>('manual_demo');
  const [sourceDocKey, setSourceDocKey] = useState<string | undefined>('syn_prd_5_1');
  const [nerBackend, setNerBackend] = useState<'auto' | 'transformer' | 'baseline'>('auto');
  const [storeText, setStoreText] = useState(true);
  const [samples, setSamples] = useState<SampleDiscussion[]>([]);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [result, setResult] = useState<AnalyzeResponse | null>(null);

  useEffect(() => {
    api
      .samples()
      .then((res) => setSamples(res.samples))
      .catch(() => {});
  }, []);

  const handleSelectSample = (sample: SampleDiscussion) => {
    setText(sample.text);
    setSourceType(sample.source_type);
    setSourceDocKey(sample.sample_id);
    setError(null);
  };

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    setError(null);
    if (!text.trim()) {
      setError('Please enter patient discussion text to analyze.');
      return;
    }
    setLoading(true);
    try {
      const res = await api.analyze({
        text,
        source_type: sourceType,
        source_doc_key: sourceDocKey,
        store_source_text: storeText,
        ner_backend: nerBackend,
      });
      setResult(res);
      onAnalyzed?.();
    } catch (err: any) {
      setError(err.message);
    } finally {
      setLoading(false);
    }
  };

  return (
    <div className="space-y-6">
      <div>
        <h1 className="font-serif text-2xl font-semibold text-[#14222B]">Discussion Analyzer</h1>
        <p className="text-sm text-[#526573]">
          Submit an English patient-reported discussion or select an approved CADECv2 dev excerpt or synthetic vignette.
        </p>
      </div>

      {/* Sample selector pills */}
      {samples.length > 0 && (
        <div className="rounded-xl border border-[#DCE3E8] bg-white p-4">
          <div className="mb-2 flex items-center gap-1.5 text-xs font-semibold uppercase tracking-wider text-[#526573]">
            <Sparkles className="h-3.5 w-3.5 text-[#0F766E]" /> Curated Samples (Clearly Labelled Provenance)
          </div>
          <div className="flex flex-wrap gap-2">
            {samples.map((s) => (
              <button
                type="button"
                key={s.sample_id}
                onClick={() => handleSelectSample(s)}
                className={`rounded-lg border px-3 py-1.5 text-left text-xs transition ${
                  sourceDocKey === s.sample_id
                    ? 'border-[#0F766E] bg-[#F0FDFA] text-[#115E59]'
                    : 'border-[#E2E8F0] bg-[#FAFBFD] text-[#334155] hover:border-[#CBD5E1]'
                }`}
              >
                <div className="font-medium">{s.title}</div>
                <div className="text-[10px] opacity-75">{s.provenance_badge}</div>
              </button>
            ))}
          </div>
        </div>
      )}

      {/* Input Form */}
      <form onSubmit={handleSubmit} className="rounded-xl border border-[#DCE3E8] bg-white p-5">
        <div className="mb-2 flex flex-wrap items-center justify-between gap-2">
          <label htmlFor="discussion-input" className="text-sm font-semibold text-[#14222B]">
            Patient Discussion Text
          </label>
          <span className={`font-mono text-xs ${text.length > 10000 ? 'text-[#B45309] font-semibold' : 'text-[#64748B]'}`}>
            {text.length} / 10,000 chars
          </span>
        </div>
        <textarea
          id="discussion-input"
          rows={4}
          value={text}
          onChange={(e) => {
            setText(e.target.value);
            setSourceType('manual_demo');
            setSourceDocKey(undefined);
          }}
          placeholder="Paste or type a patient medication discussion..."
          className="w-full rounded-lg border border-[#CBD5E1] bg-[#FAFBFD] p-3 text-sm leading-relaxed text-[#14222B] focus:border-[#0F766E] focus:outline-none"
        />

        <div className="mt-4 flex flex-wrap items-center justify-between gap-3">
          <div className="flex flex-wrap items-center gap-4 text-xs text-[#475569]">
            <label className="flex items-center gap-1.5">
              <span>NER Model:</span>
              <select
                value={nerBackend}
                onChange={(e) => setNerBackend(e.target.value as any)}
                className="rounded border border-[#CBD5E1] bg-white px-2 py-1 text-xs text-[#14222B]"
              >
                <option value="auto">Auto (Prefer Transformer)</option>
                <option value="transformer">Electra-Small Transformer</option>
                <option value="baseline">Lexicon + BIO Baseline</option>
              </select>
            </label>
            <label className="flex items-center gap-1.5">
              <input
                type="checkbox"
                checked={storeText}
                onChange={(e) => setStoreText(e.target.checked)}
                className="rounded border-[#CBD5E1] text-[#0F766E]"
              />
              <span>Persist source text in DB (uncheck for privacy redaction)</span>
            </label>
          </div>

          <button
            type="submit"
            disabled={loading}
            className="inline-flex items-center gap-2 rounded-lg bg-[#0F766E] px-4 py-2 text-sm font-medium text-white hover:bg-[#0D655E] disabled:opacity-60"
          >
            {loading ? <Loader2 className="h-4 w-4 animate-spin" /> : <Send className="h-4 w-4" />}
            Analyze Discussion
          </button>
        </div>

        {error && (
          <div className="mt-3 rounded-lg border border-[#FDE68A] bg-[#FFFBEB] px-3 py-2 text-xs text-[#92400E]">
            {error}
          </div>
        )}
      </form>

      {result && <AnalysisResultsView result={result} sourceText={text} role={role} onUpdated={onAnalyzed} />}
    </div>
  );
}
