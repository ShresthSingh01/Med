import { ShieldAlert } from 'lucide-react';

export function ResearchBanner() {
  return (
    <div
      role="region"
      aria-label="Research-only notice"
      className="border-b border-[#D5DFE5] bg-[#EEF4F7] px-4 py-2.5 text-xs text-[#233947]"
    >
      <div className="mx-auto flex max-w-7xl items-start gap-2.5">
        <ShieldAlert className="mt-0.5 h-4 w-4 shrink-0 text-[#0F766E]" />
        <p className="leading-relaxed">
          <strong className="font-semibold text-[#14222B]">RESEARCH-ONLY NOTICE:</strong>{' '}
          MediSense AI analyzes text for pharmacovigilance research and information organization. It does not diagnose,
          provide medical advice, determine whether a medicine caused an event, or recommend treatment changes.
          Extracted relationships are patient-reported or model-inferred text associations requiring qualified human
          review.
        </p>
      </div>
    </div>
  );
}
