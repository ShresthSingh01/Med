interface Props {
  origin: string;
}

const STYLES: Record<string, { label: string; cls: string }> = {
  supervised_prediction: {
    label: 'Supervised Prediction',
    cls: 'border-[#C7D2FE] bg-[#EEF2FF] text-[#3730A3]',
  },
  rule_based_inference: {
    label: 'Rule-Based Inference',
    cls: 'border-[#99F6E4] bg-[#F0FDFA] text-[#0F766E]',
  },
  human_reviewed: {
    label: 'Human Reviewed',
    cls: 'border-[#A7F3D0] bg-[#ECFDF5] text-[#065F46]',
  },
  synthetic_test: {
    label: 'Synthetic Demo / Eval',
    cls: 'border-[#FDE68A] bg-[#FFFBEB] text-[#92400E]',
  },
  cadecv2_gold: {
    label: 'CADECv2 Gold',
    cls: 'border-[#CBD5E1] bg-[#F1F5F9] text-[#334155]',
  },
};

export function ProvenanceBadge({ origin }: Props) {
  const cfg = STYLES[origin] ?? {
    label: origin,
    cls: 'border-[#CBD5E1] bg-[#F8FAFC] text-[#334155]',
  };
  return (
    <span className={`inline-flex items-center rounded-full border px-2 py-0.5 text-[11px] font-medium ${cfg.cls}`}>
      {cfg.label}
    </span>
  );
}

export function AssertionBadge({ assertion }: { assertion: string }) {
  const map: Record<string, string> = {
    PRESENT: 'border-[#BAE6FD] bg-[#F0F9FF] text-[#0369A1]',
    NEGATED: 'border-[#CBD5E1] bg-[#F1F5F9] text-[#475569]',
    HYPOTHETICAL: 'border-[#DDD6FE] bg-[#F5F3FF] text-[#5B21B6]',
    HISTORICAL: 'border-[#E2E8F0] bg-[#F8FAFC] text-[#475569]',
    PRE_EXISTING: 'border-[#FDE68A] bg-[#FFFBEB] text-[#92400E]',
    UNCERTAIN: 'border-[#E2E8F0] bg-[#F1F5F9] text-[#475569]',
  };
  return (
    <span
      className={`inline-flex items-center rounded border px-2 py-0.5 font-mono text-[11px] font-medium ${
        map[assertion] ?? 'border-[#E2E8F0] bg-[#F8FAFC] text-[#334155]'
      }`}
    >
      {assertion}
    </span>
  );
}

export function RelationBadge({ label }: { label: string }) {
  const map: Record<string, string> = {
    TREATMENT_FOR: 'border-[#A7F3D0] bg-[#ECFDF5] text-[#065F46]',
    PATIENT_REPORTED_ASSOCIATION: 'border-[#BAE6FD] bg-[#EFF6FF] text-[#1D4ED8]',
    NO_RELATION: 'border-[#CBD5E1] bg-[#F1F5F9] text-[#475569]',
    UNCERTAIN: 'border-[#FDE68A] bg-[#FFFBEB] text-[#92400E]',
  };
  return (
    <span
      className={`inline-flex items-center rounded-md border px-2 py-0.5 text-xs font-semibold ${
        map[label] ?? 'border-[#CBD5E1] bg-[#F8FAFC] text-[#334155]'
      }`}
    >
      {label}
    </span>
  );
}
