import { useState } from 'react'
import {
  AlertTriangle,
  CheckCircle2,
  Cpu,
  FileSearch,
  Info,
  Sparkles,
} from 'lucide-react'
import type { VerificationReportOut } from '../../types/api'
import {
  formatClaimStatus,
  formatProviderName,
  getVerdictMeta,
  humanizeModelName,
} from '../../lib/format'
import { VerdictBadge } from './VerdictBadge'
import { ConfidenceMeter } from './ConfidenceMeter'
import { TermWeights } from './TermWeights'
import { EvidenceList } from './EvidenceList'

interface VerificationReportViewProps {
  report: VerificationReportOut
}

export function VerificationReportView({ report }: VerificationReportViewProps) {
  const [highlightedCitation, setHighlightedCitation] = useState<number | null>(null)
  const verdictMeta = getVerdictMeta(report.verdict)
  const ml = report.ml_result ?? null
  const isBorderlineMl =
    ml !== null &&
    ((ml.credibility_score >= 0.45 && ml.credibility_score <= 0.59) ||
      ml.confidence?.toLowerCase() === 'low')
  const mlColor = isBorderlineMl
    ? '#9a6700'
    : ml?.label === 'credible'
      ? '#1d7a46'
      : '#c4302b'
  const isFallback = report.provider_used.toLowerCase().includes('fallback')

  const focusEvidence = (citation: number) => {
    setHighlightedCitation(citation)
    const el = document.getElementById(`evidence-${citation}`)
    if (el) {
      el.scrollIntoView({ behavior: 'smooth', block: 'center' })
    }
    window.setTimeout(() => {
      setHighlightedCitation((curr) => (curr === citation ? null : curr))
    }, 2400)
  }

  return (
    <div className="animate-fade-in-up space-y-6">
      {/* Verdict Hero Card */}
      <section className="apple-card-lg p-6 sm:p-8">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <div className="flex flex-wrap items-center gap-2.5">
            <VerdictBadge verdict={report.verdict} size="lg" />
            <span className="inline-flex items-center gap-1.5 rounded-full bg-[#f5f5f7] px-3 py-1.5 text-[12px] font-medium text-[#515154]">
              <Sparkles className="h-3.5 w-3.5 text-[#0071e3]" />
              {formatProviderName(report.provider_used)}
            </span>
          </div>
          <span className="tabular-nums text-[12.5px] font-medium text-[#86868b]">
            {report.evidence.length} evidence{' '}
            {report.evidence.length === 1 ? 'source' : 'sources'}
          </span>
        </div>

        <h2 className="mt-5 text-[24px] leading-[1.25] font-semibold text-[#1d1d1f] sm:text-[28px]">
          {verdictMeta.label}
        </h2>
        <p className="mt-3 max-w-3xl text-[15.5px] leading-relaxed text-[#515154]">
          {report.summary}
        </p>

        {/* Dual Score Meters */}
        <div
          className={`mt-7 grid gap-6 border-t border-black/[0.06] pt-6 ${ml ? 'sm:grid-cols-2' : ''}`}
        >
          <ConfidenceMeter
            label="Overall Verification Confidence"
            value={report.confidence}
            scale="percent"
            color={verdictMeta.barColor}
            sublabel={verdictMeta.shortLabel}
          />
          {ml && (
            <ConfidenceMeter
              label="Calibrated ML Credibility Score"
              value={ml.credibility_score}
              scale="unit"
              color={mlColor}
              sublabel={
                isBorderlineMl
                  ? `borderline · ${ml.confidence}`
                  : `${ml.confidence} · ${ml.label}`
              }
            />
          )}
        </div>
      </section>

      {/* Fallback / Epistemic Notice */}
      {(isFallback || (report.limitations && report.limitations.length > 0)) && (
        <section className="rounded-[20px] border border-[#9a6700]/15 bg-[#fff4db]/70 p-5">
          <div className="flex items-start gap-3">
            <AlertTriangle className="mt-0.5 h-4.5 w-4.5 shrink-0 text-[#9a6700]" />
            <div className="space-y-2">
              <p className="text-[13.5px] font-semibold text-[#7a5200]">
                {isFallback ? 'Extractive Fallback Mode & Limitations' : 'Important Limitations'}
              </p>
              <ul className="space-y-1.5 text-[13px] leading-relaxed text-[#7c5c19]">
                {report.limitations.map((item, i) => (
                  <li key={i} className="flex items-start gap-2">
                    <span className="mt-2 h-1 w-1 shrink-0 rounded-full bg-[#9a6700]" />
                    <span>{item}</span>
                  </li>
                ))}
              </ul>
            </div>
          </div>
        </section>
      )}

      {/* Key Claims + Reasoning */}
      <div className="grid gap-6 lg:grid-cols-5">
        <section className="apple-card p-6 lg:col-span-3">
          <div className="flex items-center gap-2">
            <FileSearch className="h-4.5 w-4.5 text-[#0071e3]" />
            <h3 className="text-[17px] font-semibold text-[#1d1d1f]">Key Claims</h3>
          </div>
          {report.key_claims && report.key_claims.length > 0 ? (
            <div className="mt-4 divide-y divide-black/[0.06]">
              {report.key_claims.map((item, idx) => {
                const status = formatClaimStatus(item.status)
                return (
                  <div key={idx} className="py-4 first:pt-1 last:pb-0">
                    <div className="flex flex-wrap items-start justify-between gap-2">
                      <p className="flex-1 text-[14.5px] leading-snug font-medium text-[#1d1d1f]">
                        {item.claim}
                      </p>
                      <span
                        className="shrink-0 rounded-full px-2.5 py-0.5 text-[11px] font-semibold capitalize"
                        style={{ backgroundColor: status.bg, color: status.fg }}
                      >
                        {status.label}
                      </span>
                    </div>
                    {item.citations && item.citations.length > 0 && (
                      <div className="mt-2.5 flex flex-wrap items-center gap-1.5">
                        <span className="text-[11.5px] text-[#86868b]">Citations:</span>
                        {item.citations.map((num) => (
                          <button
                            key={num}
                            type="button"
                            onClick={() => focusEvidence(num)}
                            className="tabular-nums rounded-full bg-[#f5f5f7] px-2 py-0.5 text-[11px] font-semibold text-[#0071e3] transition hover:bg-[#0071e3] hover:text-white"
                          >
                            [{num}]
                          </button>
                        ))}
                      </div>
                    )}
                  </div>
                )
              })}
            </div>
          ) : (
            <p className="mt-4 text-[13.5px] text-[#86868b]">
              No granular sub-claims extracted for this input.
            </p>
          )}
        </section>

        <section className="apple-card p-6 lg:col-span-2">
          <div className="flex items-center gap-2">
            <CheckCircle2 className="h-4.5 w-4.5 text-[#1d7a46]" />
            <h3 className="text-[17px] font-semibold text-[#1d1d1f]">Reasoning</h3>
          </div>
          {report.reasoning_points && report.reasoning_points.length > 0 ? (
            <ul className="mt-4 space-y-3">
              {report.reasoning_points.map((point, idx) => (
                <li
                  key={idx}
                  className="flex items-start gap-2.5 text-[13.5px] leading-relaxed text-[#515154]"
                >
                  <Info className="mt-0.5 h-4 w-4 shrink-0 text-[#86868b]" />
                  <span>{point}</span>
                </li>
              ))}
            </ul>
          ) : (
            <p className="mt-4 text-[13.5px] text-[#86868b]">
              Reasoning points were not provided for this report.
            </p>
          )}
        </section>
      </div>

      {/* ML Linguistic Signals */}
      {ml && (
        <section className="apple-card p-6">
          <div className="mb-4 flex flex-wrap items-center justify-between gap-2">
            <div className="flex items-center gap-2">
              <Cpu className="h-4.5 w-4.5 text-[#515154]" />
              <h3 className="text-[17px] font-semibold text-[#1d1d1f]">
                ML Linguistic Signals
              </h3>
            </div>
            <span className="rounded-full bg-[#f5f5f7] px-3 py-1 text-[11.5px] font-medium text-[#6e6e73]">
              Model: {humanizeModelName(ml.model_name)}
            </span>
          </div>
          <TermWeights
            positive={ml.top_positive_terms}
            negative={ml.top_negative_terms}
          />
        </section>
      )}

      {/* Numbered Evidence Citations */}
      <section className="space-y-4">
        <div className="flex flex-wrap items-end justify-between gap-2">
          <div>
            <h3 className="text-[21px] font-semibold text-[#1d1d1f]">
              Retrieved Evidence
            </h3>
            <p className="mt-0.5 text-[13.5px] text-[#6e6e73]">
              Hybrid RAG matches from live news feeds and the cleaned LIAR fact-check archive.
            </p>
          </div>
        </div>
        <EvidenceList
          evidence={report.evidence}
          highlightedCitation={highlightedCitation}
        />
      </section>
    </div>
  )
}
