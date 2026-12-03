import { describe, expect, it } from 'vitest';
import { renderToStaticMarkup } from 'react-dom/server';
import { ResearchBanner } from './ResearchBanner';
import { ProvenanceBadge } from './ProvenanceBadge';

describe('Research safety UI components', () => {
  it('renders mandatory research-only notice without diagnostic claims', () => {
    const html = renderToStaticMarkup(<ResearchBanner />);
    expect(html).toContain('RESEARCH-ONLY NOTICE');
    expect(html).toContain('does not diagnose');
    expect(html).toContain('requiring qualified human review');
  });

  it('distinguishes supervised, rule-based, synthetic, and human-reviewed provenance', () => {
    expect(renderToStaticMarkup(<ProvenanceBadge origin="supervised_prediction" />)).toContain('Supervised Prediction');
    expect(renderToStaticMarkup(<ProvenanceBadge origin="rule_based_inference" />)).toContain('Rule-Based Inference');
    expect(renderToStaticMarkup(<ProvenanceBadge origin="synthetic_test" />)).toContain('Synthetic Demo / Eval');
    expect(renderToStaticMarkup(<ProvenanceBadge origin="human_reviewed" />)).toContain('Human Reviewed');
  });
});
