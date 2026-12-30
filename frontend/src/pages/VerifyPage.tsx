import { useCallback, useEffect, useRef, useState, type FormEvent } from 'react'
import { useSearchParams } from 'react-router-dom'
import {
  ArrowRight,
  Check,
  Cpu,
  Database,
  FileText,
  Link2,
  Loader2,
  Sparkles,
} from 'lucide-react'
import { api } from '../api/client'
import type { VerificationReportOut } from '../types/api'
import { VerificationReportView } from '../components/verification/VerificationReportView'
import { ErrorBanner } from '../components/common/ErrorBanner'
import { cn } from '../lib/cn'

const SAMPLE_CLAIMS = [
  {
    label: 'RBI ₹500 note rumor',
    text: 'The Reserve Bank of India announced it is discontinuing all 500-rupee banknotes starting next Monday.',
  },
  {
    label: 'India renewable energy record',
    text: 'India achieved a record level of renewable energy capacity additions over the past fiscal year.',
  },
  {
    label: 'WHO cold water warning',
    text: 'WHO issued an emergency directive warning that drinking cold water causes severe heart attacks.',
  },
  {
    label: 'U.S. defense spending comparison',
    text: 'The U.S. government spends more on defense than the next several countries combined.',
  },
]

const PIPELINE_STEPS = [
  {
    label: 'ML Scoring',
    detail: 'Calibrated TF-IDF credibility inference',
    image: '/images/pipeline-ml.jpg',
    icon: Cpu,
  },
  {
    label: 'RAG Retrieval',
    detail: 'Cross-referencing live news & archive',
    image: '/images/pipeline-rag.jpg',
    icon: Database,
  },
  {
    label: 'Verdict Synthesis',
    detail: 'Grounded reasoning with citations',
    image: '/images/pipeline-llm.jpg',
    icon: Sparkles,
  },
]

export function VerifyPage() {
  const [searchParams] = useSearchParams()
  const initialUrl = searchParams.get('url') || ''
  const initialText = searchParams.get('q') || ''

  const [mode, setMode] = useState<'text' | 'url'>(initialUrl ? 'url' : 'text')
  const [textInput, setTextInput] = useState(initialText)
  const [urlInput, setUrlInput] = useState(initialUrl)
  const [loading, setLoading] = useState(false)
  const [activeStep, setActiveStep] = useState(0)
  const [report, setReport] = useState<VerificationReportOut | null>(null)
  const [error, setError] = useState<string | null>(null)

  const autoRanRef = useRef(false)

  const runVerification = useCallback(
    async (overrideMode: 'text' | 'url', value: string) => {
      const cleaned = value.trim()
      if (!cleaned) {
        setError(
          overrideMode === 'url'
            ? 'Please enter an article URL to analyze.'
            : 'Please paste a headline, claim, or article excerpt.',
        )
        return
      }
      setError(null)
      setReport(null)
      setLoading(true)
      setActiveStep(0)

      const t1 = window.setTimeout(() => setActiveStep(1), 650)
      const t2 = window.setTimeout(() => setActiveStep(2), 1450)

      try {
        const res = await api.verify(
          overrideMode === 'url' ? { url: cleaned } : { text: cleaned },
        )
        setReport(res)
      } catch (err) {
        setError(
          err instanceof Error ? err.message : 'Verification failed. Please try again.',
        )
      } finally {
        window.clearTimeout(t1)
        window.clearTimeout(t2)
        setLoading(false)
      }
    },
    [],
  )

  // Auto-run if user navigated from HomePage quick-verify bar
  useEffect(() => {
    if (autoRanRef.current) return
    if (initialUrl) {
      autoRanRef.current = true
      setMode('url')
      setUrlInput(initialUrl)
      void runVerification('url', initialUrl)
    } else if (initialText) {
      autoRanRef.current = true
      setMode('text')
      setTextInput(initialText)
      void runVerification('text', initialText)
    }
  }, [initialUrl, initialText, runVerification])

  const handleSubmit = (e: FormEvent) => {
    e.preventDefault()
    void runVerification(mode, mode === 'url' ? urlInput : textInput)
  }

  return (
    <div className="mx-auto max-w-[960px] px-4 pt-10 pb-8 sm:px-6 lg:px-8">
      {/* Header */}
      <div className="text-center">
        <h1 className="text-[34px] leading-tight font-semibold tracking-[-0.03em] text-[#1d1d1f] sm:text-[44px]">
          Fact-Check Studio
        </h1>
        <p className="mx-auto mt-2.5 max-w-xl text-[16px] leading-relaxed text-[#6e6e73]">
          Paste any headline, viral message, or news article URL for a calibrated ML score
          and evidence-backed report.
        </p>
      </div>

      {/* Input Card */}
      <section className="apple-card-lg mt-8 p-5 sm:p-7">
        {/* Segmented Tab Switch */}
        <div className="flex justify-center">
          <div className="inline-flex rounded-full bg-[#f5f5f7] p-1">
            <button
              type="button"
              onClick={() => {
                setMode('text')
                setError(null)
              }}
              className={cn(
                'inline-flex items-center gap-1.5 rounded-full px-4 py-1.5 text-[13px] font-medium transition',
                mode === 'text'
                  ? 'bg-white text-[#1d1d1f] shadow-sm'
                  : 'text-[#6e6e73] hover:text-[#1d1d1f]',
              )}
            >
              <FileText className="h-3.5 w-3.5" />
              Paste Text
            </button>
            <button
              type="button"
              onClick={() => {
                setMode('url')
                setError(null)
              }}
              className={cn(
                'inline-flex items-center gap-1.5 rounded-full px-4 py-1.5 text-[13px] font-medium transition',
                mode === 'url'
                  ? 'bg-white text-[#1d1d1f] shadow-sm'
                  : 'text-[#6e6e73] hover:text-[#1d1d1f]',
              )}
            >
              <Link2 className="h-3.5 w-3.5" />
              Analyze URL
            </button>
          </div>
        </div>

        <form onSubmit={handleSubmit} className="mt-6">
          {mode === 'text' ? (
            <div>
              <textarea
                rows={5}
                value={textInput}
                onChange={(e) => setTextInput(e.target.value)}
                placeholder="Paste a headline, claim, or full news paragraph to verify…"
                className="w-full resize-y rounded-[18px] border border-black/[0.08] bg-[#f5f5f7]/60 p-4 text-[15px] leading-relaxed text-[#1d1d1f] placeholder:text-[#86868b] transition focus:border-[#0071e3] focus:bg-white focus:ring-4 focus:ring-[#0071e3]/10 focus:outline-none"
              />
              <div className="mt-4">
                <p className="mb-2 text-[11.5px] font-medium text-[#86868b]">
                  Try a sample claim
                </p>
                <div className="flex flex-wrap gap-2">
                  {SAMPLE_CLAIMS.map((sample) => (
                    <button
                      key={sample.label}
                      type="button"
                      onClick={() => {
                        setTextInput(sample.text)
                        void runVerification('text', sample.text)
                      }}
                      className="rounded-full border border-black/[0.06] bg-[#f5f5f7] px-3.5 py-1.5 text-left text-[12.5px] font-medium whitespace-normal text-[#515154] transition hover:border-[#0071e3]/30 hover:bg-[#eef4ff] hover:text-[#0071e3]"
                      title={sample.text}
                    >
                      {sample.label}
                    </button>
                  ))}
                </div>
              </div>
            </div>
          ) : (
            <div>
              <div className="flex items-center gap-3 rounded-[18px] border border-black/[0.08] bg-[#f5f5f7]/60 px-4 py-3.5 transition focus-within:border-[#0071e3] focus-within:bg-white focus-within:ring-4 focus-within:ring-[#0071e3]/10">
                <Link2 className="h-4.5 w-4.5 shrink-0 text-[#86868b]" />
                <input
                  type="url"
                  value={urlInput}
                  onChange={(e) => setUrlInput(e.target.value)}
                  placeholder="https://www.thehindu.com/news/..."
                  className="w-full bg-transparent text-[15px] text-[#1d1d1f] placeholder:text-[#86868b] focus:outline-none"
                />
              </div>
              <p className="mt-2.5 px-1 text-[12px] text-[#86868b]">
                SwanNews fetches the page safely with SSRF protection, extracts article
                text, and runs the full verification pipeline.
              </p>
            </div>
          )}

          <div className="mt-6 flex items-center justify-between gap-4">
            <span className="text-[12px] text-[#86868b]">
              {mode === 'text'
                ? `${textInput.trim().length} characters`
                : 'Supports public HTTP/HTTPS news articles'}
            </span>
            <button
              type="submit"
              disabled={loading}
              className="inline-flex items-center gap-2 rounded-full bg-[#0071e3] px-6 py-2.5 text-[14px] font-medium text-white transition hover:bg-[#0077ed] disabled:opacity-60"
            >
              {loading ? (
                <>
                  <Loader2 className="h-4 w-4 animate-spin" />
                  Analyzing…
                </>
              ) : (
                <>
                  Verify Now
                  <ArrowRight className="h-4 w-4" />
                </>
              )}
            </button>
          </div>
        </form>
      </section>

      {/* Error */}
      {error && (
        <div className="mt-6">
          <ErrorBanner
            title="Verification failed"
            message={error}
            onRetry={() =>
              void runVerification(mode, mode === 'url' ? urlInput : textInput)
            }
          />
        </div>
      )}

      {/* Live Step Indicator + Loading Skeleton */}
      {loading && (
        <section className="apple-card mt-8 space-y-6 p-6 sm:p-8">
          <div className="grid gap-4 sm:grid-cols-3">
            {PIPELINE_STEPS.map((step, idx) => {
              const Icon = step.icon
              const isDone = idx < activeStep
              const isActive = idx === activeStep
              return (
                <div
                  key={step.label}
                  className={cn(
                    'flex items-center gap-3 rounded-[16px] border p-4 transition-all',
                    isActive
                      ? 'border-[#0071e3]/35 bg-[#eef4ff]/60'
                      : isDone
                        ? 'border-[#1d7a46]/20 bg-[#e8f5ee]/50'
                        : 'border-black/[0.05] bg-[#f5f5f7]/60 opacity-65',
                  )}
                >
                  <div
                    className={cn(
                      'flex h-9 w-9 shrink-0 items-center justify-center rounded-full',
                      isActive && 'bg-[#0071e3] text-white',
                      isDone && 'bg-[#1d7a46] text-white',
                      !isActive && !isDone && 'bg-white text-[#86868b]',
                    )}
                  >
                    {isDone ? (
                      <Check className="h-4 w-4" />
                    ) : isActive ? (
                      <Loader2 className="h-4 w-4 animate-spin" />
                    ) : (
                      <Icon className="h-4 w-4" />
                    )}
                  </div>
                  <div className="min-w-0">
                    <p className="text-[13px] font-semibold text-[#1d1d1f]">
                      {step.label}
                    </p>
                    <p className="truncate text-[11.5px] text-[#6e6e73]">
                      {step.detail}
                    </p>
                  </div>
                </div>
              )
            })}
          </div>

          <div className="space-y-3 pt-2">
            <div className="skeleton h-6 w-36 rounded-full" />
            <div className="skeleton h-8 w-2/3 rounded-full" />
            <div className="skeleton h-4 w-full rounded-full" />
            <div className="skeleton h-4 w-5/6 rounded-full" />
          </div>
        </section>
      )}

      {/* Empty-state pipeline artwork previews */}
      {!loading && !report && !error && (
        <section className="mt-8 grid gap-4 sm:grid-cols-3">
          {PIPELINE_STEPS.map((step, idx) => (
            <div key={step.label} className="apple-card overflow-hidden">
              <div className="h-32 w-full overflow-hidden border-b border-black/[0.05] bg-[#f5f5f7]">
                <img
                  src={step.image}
                  alt={step.label}
                  loading="lazy"
                  className="h-full w-full object-cover"
                />
              </div>
              <div className="p-4">
                <p className="tabular-nums text-[11px] font-semibold tracking-[0.04em] text-[#86868b] uppercase">
                  Step 0{idx + 1}
                </p>
                <p className="mt-1 text-[14.5px] font-semibold text-[#1d1d1f]">
                  {step.label}
                </p>
                <p className="mt-0.5 text-[12.5px] leading-snug text-[#6e6e73]">
                  {step.detail}
                </p>
              </div>
            </div>
          ))}
        </section>
      )}

      {/* Full Report */}
      {!loading && report && (
        <div className="mt-8">
          <VerificationReportView report={report} />
        </div>
      )}
    </div>
  )
}
