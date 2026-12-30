import { useCallback, useEffect, useState } from 'react'
import { Link, useParams } from 'react-router-dom'
import {
  ArrowLeft,
  ExternalLink,
  Loader2,
  Sparkles,
  User,
  Calendar,
  AlertTriangle,
} from 'lucide-react'
import { api } from '../api/client'
import type { ArticleDetailOut } from '../types/api'
import {
  formatDate,
  formatProviderName,
  getDomain,
  getEffectiveVerdict,
  getVerdictMeta,
  humanizeModelName,
} from '../lib/format'
import { VerdictBadge } from '../components/verification/VerdictBadge'
import { ConfidenceMeter } from '../components/verification/ConfidenceMeter'
import { TermWeights } from '../components/verification/TermWeights'
import { EvidenceList } from '../components/verification/EvidenceList'
import { ArticleCard } from '../components/news/ArticleCard'
import { ErrorBanner } from '../components/common/ErrorBanner'
import { useToast } from '../components/common/Toast'

export function ArticleDetailPage() {
  const { id } = useParams<{ id: string }>()
  const { showToast } = useToast()

  const [article, setArticle] = useState<ArticleDetailOut | null>(null)
  const [loading, setLoading] = useState(true)
  const [analyzing, setAnalyzing] = useState(false)
  const [error, setError] = useState<string | null>(null)

  const loadArticle = useCallback(async () => {
    if (!id) return
    setLoading(true)
    setError(null)
    try {
      const data = await api.getArticle(id)
      setArticle(data)
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Unable to load article details.')
    } finally {
      setLoading(false)
    }
  }, [id])

  useEffect(() => {
    void loadArticle()
    window.scrollTo({ top: 0, behavior: 'instant' })
  }, [loadArticle])

  const handleAnalyze = async () => {
    if (!id) return
    setAnalyzing(true)
    try {
      const updated = await api.analyzeArticle(id)
      setArticle(updated)
      showToast(
        'Deep analysis updated',
        'success',
        updated.analysis
          ? `Verdict: ${getVerdictMeta(updated.analysis.verdict).label}`
          : undefined,
      )
    } catch (err) {
      showToast(
        'Analysis failed',
        'error',
        err instanceof Error ? err.message : undefined,
      )
    } finally {
      setAnalyzing(false)
    }
  }

  if (loading) {
    return (
      <div className="mx-auto max-w-[1200px] px-4 pt-10 pb-8 sm:px-6 lg:px-8">
        <div className="skeleton h-4 w-28 rounded-full" />
        <div className="mt-8 grid gap-8 lg:grid-cols-12">
          <div className="space-y-4 lg:col-span-8">
            <div className="skeleton h-6 w-40 rounded-full" />
            <div className="skeleton h-12 w-full rounded-2xl" />
            <div className="skeleton h-64 w-full rounded-[24px]" />
            <div className="skeleton h-4 w-full rounded-full" />
            <div className="skeleton h-4 w-11/12 rounded-full" />
            <div className="skeleton h-4 w-4/5 rounded-full" />
          </div>
          <div className="lg:col-span-4">
            <div className="skeleton h-80 w-full rounded-[24px]" />
          </div>
        </div>
      </div>
    )
  }

  if (error || !article) {
    return (
      <div className="mx-auto max-w-[840px] px-4 pt-12 pb-8 sm:px-6">
        <Link
          to="/feed"
          className="mb-6 inline-flex items-center gap-1.5 text-[13.5px] font-medium text-[#0071e3] hover:underline"
        >
          <ArrowLeft className="h-4 w-4" />
          Back to Live Feed
        </Link>
        <ErrorBanner
          title="Article unavailable"
          message={error || 'This article could not be found.'}
          onRetry={loadArticle}
        />
      </div>
    )
  }

  const analysis = article.analysis
  const ml = analysis?.ml_result ?? article.ml_result
  const effectiveVerdict = getEffectiveVerdict(
    analysis?.verdict ?? article.verdict,
    ml?.label ?? article.ml_label,
  )
  const verdictMeta = getVerdictMeta(effectiveVerdict)
  const fallbackSrc =
    article.region?.toLowerCase() === 'india'
      ? '/images/fallback-india.jpg'
      : '/images/fallback-global.jpg'
  const isBorderlineMl =
    ml !== null &&
    ml !== undefined &&
    ((ml.credibility_score >= 0.45 && ml.credibility_score <= 0.59) ||
      ml.confidence?.toLowerCase() === 'low')
  const mlBarColor = isBorderlineMl
    ? '#9a6700'
    : ml?.label === 'credible'
      ? '#1d7a46'
      : '#c4302b'
  const paragraphs = (article.full_text || article.summary || '')
    .split(/\n{2,}/)
    .map((p) => p.trim())
    .filter(Boolean)

  return (
    <div className="mx-auto max-w-[1200px] px-4 pt-8 pb-8 sm:px-6 lg:px-8">
      <Link
        to="/feed"
        className="inline-flex items-center gap-1.5 text-[13.5px] font-medium text-[#6e6e73] transition hover:text-[#1d1d1f]"
      >
        <ArrowLeft className="h-4 w-4" />
        Back to Live Feed
      </Link>

      <div className="mt-6 grid gap-8 lg:grid-cols-12">
        {/* Main Editorial Reader Column */}
        <article className="space-y-8 lg:col-span-8">
          <div className="apple-card-lg overflow-hidden p-6 sm:p-9">
            <div className="flex flex-wrap items-center gap-2 text-[12.5px] text-[#6e6e73]">
              <span className="font-semibold text-[#1d1d1f]">{article.channel_name}</span>
              {article.region && (
                <span className="rounded-full bg-[#f5f5f7] px-2.5 py-0.5 text-[11px] font-medium text-[#515154]">
                  {article.region}
                </span>
              )}
              {article.category && (
                <span className="rounded-full bg-[#f5f5f7] px-2.5 py-0.5 text-[11px] font-medium text-[#515154]">
                  {article.category}
                </span>
              )}
            </div>

            <h1 className="mt-4 text-[28px] leading-[1.18] font-semibold tracking-[-0.03em] text-[#1d1d1f] sm:text-[38px]">
              {article.title}
            </h1>

            <div className="mt-5 flex flex-wrap items-center gap-x-5 gap-y-2 border-b border-black/[0.06] pb-5 text-[13px] text-[#6e6e73]">
              {article.author && (
                <span className="inline-flex items-center gap-1.5">
                  <User className="h-3.5 w-3.5 text-[#86868b]" />
                  {article.author}
                </span>
              )}
              <span className="inline-flex items-center gap-1.5">
                <Calendar className="h-3.5 w-3.5 text-[#86868b]" />
                {formatDate(article.published_at || article.scraped_at)}
              </span>
              <a
                href={article.url}
                target="_blank"
                rel="noopener noreferrer"
                className="inline-flex items-center gap-1 font-medium text-[#0071e3] hover:underline"
              >
                {getDomain(article.url)}
                <ExternalLink className="h-3.5 w-3.5" />
              </a>
            </div>

            <div className="mt-6 overflow-hidden rounded-[18px] bg-[#f5f5f7]">
              <img
                src={article.image_url || fallbackSrc}
                alt=""
                className="max-h-[420px] w-full object-cover object-[50%_20%]"
                onError={(e) => {
                  const img = e.currentTarget
                  const stage = img.dataset.fallbackStage ?? ''
                  if (stage !== 'regional' && stage !== 'global') {
                    img.dataset.fallbackStage = 'regional'
                    img.src = fallbackSrc
                  } else if (stage === 'regional') {
                    img.dataset.fallbackStage = 'global'
                    img.src = '/images/fallback-global.jpg'
                  }
                }}
              />
            </div>

            <div className="mt-7 space-y-5 text-[16.5px] leading-[1.72] text-[#2c2c2e]">
              {paragraphs.length > 0 ? (
                paragraphs.map((para, i) => <p key={i}>{para}</p>)
              ) : (
                <p className="text-[#86868b]">
                  Full article text was not extracted from this source. You can read the
                  original piece using the source link above or run deep verification on the
                  headline.
                </p>
              )}
            </div>
          </div>

          {/* Deep Verification Analysis Details */}
          {analysis && (
            <div className="space-y-6">
              <section className="apple-card p-6 sm:p-7">
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <h2 className="text-[20px] font-semibold text-[#1d1d1f]">
                    Deep Verification Report
                  </h2>
                  <span className="inline-flex items-center gap-1.5 rounded-full bg-[#f5f5f7] px-3 py-1 text-[11.5px] font-medium text-[#515154]">
                    <Sparkles className="h-3.5 w-3.5 text-[#0071e3]" />
                    {formatProviderName(analysis.provider_used)}
                  </span>
                </div>
                <p className="mt-3 text-[15px] leading-relaxed text-[#515154]">
                  {analysis.summary}
                </p>

                {analysis.reasoning_points && analysis.reasoning_points.length > 0 && (
                  <div className="mt-5 border-t border-black/[0.06] pt-5">
                    <h3 className="text-[13px] font-semibold tracking-[0.02em] text-[#6e6e73] uppercase">
                      Key Reasoning
                    </h3>
                    <ul className="mt-3 space-y-2 text-[14px] leading-relaxed text-[#515154]">
                      {analysis.reasoning_points.map((pt, i) => (
                        <li key={i} className="flex items-start gap-2.5">
                          <span className="mt-2 h-1.5 w-1.5 shrink-0 rounded-full bg-[#0071e3]" />
                          <span>{pt}</span>
                        </li>
                      ))}
                    </ul>
                  </div>
                )}

                {analysis.limitations && analysis.limitations.length > 0 && (
                  <div className="mt-5 rounded-[16px] bg-[#fff4db]/75 p-4 text-[13px] text-[#7c5c19]">
                    <div className="flex items-center gap-2 font-semibold text-[#7a5200]">
                      <AlertTriangle className="h-4 w-4 text-[#9a6700]" />
                      Limitations
                    </div>
                    <ul className="mt-2 space-y-1.5">
                      {analysis.limitations.map((lim, i) => (
                        <li key={i} className="flex items-start gap-2">
                          <span className="mt-2 h-1 w-1 shrink-0 rounded-full bg-[#9a6700]" />
                          <span>{lim.replace(/^[•·\-]\s*/, '')}</span>
                        </li>
                      ))}
                    </ul>
                  </div>
                )}
              </section>

              <section className="space-y-4">
                <h2 className="text-[20px] font-semibold text-[#1d1d1f]">
                  Corroborating Evidence
                </h2>
                <EvidenceList evidence={analysis.evidence} />
              </section>
            </div>
          )}
        </article>

        {/* Sticky Verification Summary Sidebar */}
        <aside className="space-y-5 lg:col-span-4">
          <div className="apple-card-lg sticky top-20 space-y-6 p-6">
            <div>
              <p className="text-[11.5px] font-semibold tracking-[0.04em] text-[#86868b] uppercase">
                Verification Summary
              </p>
              <div className="mt-3">
                <VerdictBadge verdict={effectiveVerdict} size="lg" />
              </div>
              {!analysis && (
                <p className="mt-2.5 text-[12.5px] leading-relaxed text-[#6e6e73]">
                  Currently showing instant ML screening only. Run deep analysis to pull
                  RAG evidence and synthesis.
                </p>
              )}
            </div>

            <div className="space-y-4 border-t border-black/[0.06] pt-5">
              {analysis && (
                <ConfidenceMeter
                  label="Verification Confidence"
                  value={analysis.confidence}
                  scale="percent"
                  color={verdictMeta.barColor}
                />
              )}
              {ml && (
                <ConfidenceMeter
                  label="ML Credibility Score"
                  value={ml.credibility_score}
                  scale="unit"
                  color={mlBarColor}
                  sublabel={isBorderlineMl ? `borderline · ${ml.confidence}` : `${ml.confidence} · ${ml.label}`}
                />
              )}
            </div>

            <button
              type="button"
              onClick={handleAnalyze}
              disabled={analyzing}
              className="flex w-full items-center justify-center gap-2 rounded-full bg-[#0071e3] px-5 py-2.5 text-[14px] font-medium text-white transition hover:bg-[#0077ed] disabled:opacity-60"
            >
              {analyzing ? (
                <>
                  <Loader2 className="h-4 w-4 animate-spin" />
                  Running Deep Analysis…
                </>
              ) : (
                <>
                  <Sparkles className="h-4 w-4" />
                  {analysis ? 'Refresh Deep Analysis' : 'Run Deep Analysis'}
                </>
              )}
            </button>

            {ml && (
              <div className="border-t border-black/[0.06] pt-5">
                <div className="mb-3 flex items-center justify-between gap-2">
                  <p className="text-[12.5px] font-semibold text-[#1d1d1f]">
                    ML Signal Terms
                  </p>
                  <span className="truncate text-[11px] text-[#86868b]">
                    {humanizeModelName(ml.model_name)}
                  </span>
                </div>
                <TermWeights
                  positive={ml.top_positive_terms}
                  negative={ml.top_negative_terms}
                  compact
                />
              </div>
            )}

            <a
              href={article.url}
              target="_blank"
              rel="noopener noreferrer"
              className="flex w-full items-center justify-center gap-1.5 rounded-full border border-black/[0.08] bg-[#f5f5f7] px-4 py-2 text-[13px] font-medium text-[#1d1d1f] transition hover:bg-[#e8e8ed]"
            >
              Read Original Source
              <ExternalLink className="h-3.5 w-3.5" />
            </a>
          </div>
        </aside>
      </div>

      {/* Related Articles */}
      {article.related_articles && article.related_articles.length > 0 && (
        <section className="mt-16">
          <h2 className="mb-6 text-[24px] font-semibold tracking-[-0.025em] text-[#1d1d1f]">
            Related Stories
          </h2>
          <div className="grid gap-5 sm:grid-cols-2 lg:grid-cols-3">
            {article.related_articles.slice(0, 3).map((rel) => (
              <ArticleCard key={rel.id} article={rel} />
            ))}
          </div>
        </section>
      )}
    </div>
  )
}
