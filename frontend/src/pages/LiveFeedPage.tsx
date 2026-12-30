import { useCallback, useEffect, useState } from 'react'
import { useSearchParams } from 'react-router-dom'
import {
  ChevronLeft,
  ChevronRight,
  Newspaper,
  RefreshCw,
  Search,
  ShieldCheck,
  SlidersHorizontal,
  X,
} from 'lucide-react'
import { api } from '../api/client'
import type { ArticleSummaryOut, ChannelOut } from '../types/api'
import { ArticleCard, ArticleCardSkeleton } from '../components/news/ArticleCard'
import { EmptyState } from '../components/common/EmptyState'
import { ErrorBanner } from '../components/common/ErrorBanner'
import { useToast } from '../components/common/Toast'
import { useHealth } from '../hooks/useHealth'
import { cn } from '../lib/cn'

const REGION_OPTIONS = ['All', 'India', 'Global']
const VERDICT_OPTIONS = [
  { value: '', label: 'All Verdicts' },
  { value: 'likely_credible', label: 'Credible' },
  { value: 'mixed_or_unverified', label: 'Unverified' },
  { value: 'likely_misleading', label: 'Misleading' },
  { value: 'insufficient_evidence', label: 'Insufficient' },
]

export function LiveFeedPage() {
  const [searchParams, setSearchParams] = useSearchParams()
  const { showToast } = useToast()
  const { refresh: refreshHealth } = useHealth()

  const region = searchParams.get('region') || ''
  const verdict = searchParams.get('verdict') || ''
  const channel = searchParams.get('channel') || ''
  const sort = searchParams.get('sort') || 'newest'
  const qParam = searchParams.get('q') || ''
  const page = Math.max(1, Number(searchParams.get('page') || '1') || 1)

  const [searchInput, setSearchInput] = useState(qParam)
  const [channels, setChannels] = useState<ChannelOut[]>([])
  const [articles, setArticles] = useState<ArticleSummaryOut[]>([])
  const [total, setTotal] = useState(0)
  const [pages, setPages] = useState(1)
  const [loading, setLoading] = useState(true)
  const [scraping, setScraping] = useState(false)
  const [analyzingPending, setAnalyzingPending] = useState(false)
  const [error, setError] = useState<string | null>(null)

  useEffect(() => {
    setSearchInput(qParam)
  }, [qParam])

  const updateParam = (updates: Record<string, string | null>) => {
    const next = new URLSearchParams(searchParams)
    Object.entries(updates).forEach(([k, v]) => {
      if (!v) next.delete(k)
      else next.set(k, v)
    })
    if (!('page' in updates)) {
      next.delete('page')
    }
    setSearchParams(next, { replace: true })
  }

  // Debounce search input into URL query
  useEffect(() => {
    const timer = window.setTimeout(() => {
      if (searchInput.trim() !== qParam) {
        updateParam({ q: searchInput.trim() || null })
      }
    }, 320)
    return () => window.clearTimeout(timer)
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [searchInput])

  const loadChannels = useCallback(async () => {
    try {
      const list = await api.getChannels()
      setChannels(list)
    } catch {
      // Non-fatal for filter chips
    }
  }, [])

  const loadArticles = useCallback(async () => {
    setLoading(true)
    setError(null)
    try {
      const res = await api.getArticles({
        region: region || undefined,
        verdict: verdict || undefined,
        channel: channel || undefined,
        q: qParam || undefined,
        sort,
        page,
        page_size: 12,
      })
      setArticles(res.items)
      setTotal(res.total)
      setPages(Math.max(1, res.pages))
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Failed to load live feed.')
    } finally {
      setLoading(false)
    }
  }, [region, verdict, channel, qParam, sort, page])

  useEffect(() => {
    void loadChannels()
  }, [loadChannels])

  useEffect(() => {
    void loadArticles()
  }, [loadArticles])

  const handleRefresh = async () => {
    setScraping(true)
    try {
      const res = await api.scrapeChannels()
      showToast(
        `Synced ${res.channels_scraped} channels`,
        res.errors.length > 0 ? 'info' : 'success',
        `${res.new_articles} new ${res.new_articles === 1 ? 'article' : 'articles'} added${res.errors.length > 0 ? ` · ${res.errors.length} warnings` : ''}`,
      )
      await Promise.all([loadArticles(), loadChannels(), refreshHealth()])
    } catch (err) {
      showToast(
        'Channel sync failed',
        'error',
        err instanceof Error ? err.message : undefined,
      )
    } finally {
      setScraping(false)
    }
  }

  const handleAnalyzePending = async () => {
    setAnalyzingPending(true)
    try {
      const res = await api.analyzePending(25, channel || undefined)
      showToast(
        res.analyzed > 0 ? `Verified ${res.analyzed} stories` : 'All stories already verified',
        res.analyzed > 0 ? 'success' : 'info',
        res.remaining_unanalyzed > 0
          ? `${res.remaining_unanalyzed} remaining unverified`
          : '100% of feed stories analyzed',
      )
      await loadArticles()
    } catch (err) {
      showToast(
        'Batch verification failed',
        'error',
        err instanceof Error ? err.message : undefined,
      )
    } finally {
      setAnalyzingPending(false)
    }
  }

  const hasFilters = Boolean(region || verdict || channel || qParam)

  const clearFilters = () => {
    setSearchInput('')
    setSearchParams({}, { replace: true })
  }

  return (
    <div className="mx-auto max-w-[1200px] px-4 pt-10 pb-8 sm:px-6 lg:px-8">
      {/* Header */}
      <div className="flex flex-col justify-between gap-4 sm:flex-row sm:items-end">
        <div>
          <h1 className="text-[32px] leading-tight font-semibold tracking-[-0.03em] text-[#1d1d1f] sm:text-[40px]">
            Live Feed
          </h1>
          <p className="mt-1.5 text-[15.5px] text-[#6e6e73]">
            Browse freshly scraped headlines across India and Global newsrooms.
            {!loading && total > 0 && (
              <span className="tabular-nums text-[#86868b]">
                {` (${total.toLocaleString('en-IN')} stories)`}
              </span>
            )}
          </p>
        </div>
        <div className="flex flex-wrap items-center gap-2.5">
          <button
            type="button"
            onClick={handleAnalyzePending}
            disabled={analyzingPending || scraping}
            className="inline-flex shrink-0 items-center justify-center gap-2 rounded-full border border-black/10 bg-white px-4 py-2.5 text-[13.5px] font-medium text-[#1d1d1f] transition hover:bg-[#f5f5f7] disabled:opacity-60"
          >
            <ShieldCheck className={`h-4 w-4 text-[#0071e3] ${analyzingPending ? 'animate-pulse' : ''}`} />
            {analyzingPending ? 'Verifying…' : 'Verify Pending'}
          </button>
          <button
            type="button"
            onClick={handleRefresh}
            disabled={scraping || analyzingPending}
            className="inline-flex shrink-0 items-center justify-center gap-2 rounded-full bg-[#0071e3] px-5 py-2.5 text-[13.5px] font-medium text-white transition hover:bg-[#0077ed] disabled:opacity-60"
          >
            <RefreshCw className={`h-4 w-4 ${scraping ? 'animate-spin' : ''}`} />
            {scraping ? 'Refreshing…' : 'Refresh Channels'}
          </button>
        </div>
      </div>

      {/* Segmented Filter Control Panel */}
      <div className="apple-card mt-7 space-y-4 p-4 sm:p-5">
        <div className="flex flex-col gap-3 lg:flex-row lg:items-center lg:justify-between">
          {/* Search Input */}
          <div className="relative flex-1 lg:max-w-md">
            <Search className="pointer-events-none absolute top-1/2 left-3.5 h-4 w-4 -translate-y-1/2 text-[#86868b]" />
            <input
              type="text"
              value={searchInput}
              onChange={(e) => setSearchInput(e.target.value)}
              placeholder="Search headlines or keywords…"
              className="w-full rounded-full border border-black/[0.08] bg-[#f5f5f7] py-2 pr-9 pl-10 text-[13.5px] text-[#1d1d1f] placeholder:text-[#86868b] transition focus:border-[#0071e3] focus:bg-white focus:ring-3 focus:ring-[#0071e3]/12 focus:outline-none"
            />
            {searchInput && (
              <button
                type="button"
                onClick={() => setSearchInput('')}
                className="absolute top-1/2 right-2.5 -translate-y-1/2 rounded-full p-1 text-[#86868b] hover:text-[#1d1d1f]"
                aria-label="Clear search"
              >
                <X className="h-3.5 w-3.5" />
              </button>
            )}
          </div>

          <div className="flex flex-wrap items-center gap-2.5">
            {/* Region Segmented Pills */}
            <div className="inline-flex rounded-full bg-[#f5f5f7] p-1">
              {REGION_OPTIONS.map((opt) => {
                const value = opt === 'All' ? '' : opt
                const active = region.toLowerCase() === value.toLowerCase()
                return (
                  <button
                    key={opt}
                    type="button"
                    onClick={() => updateParam({ region: value || null })}
                    className={cn(
                      'rounded-full px-3.5 py-1 text-[12.5px] font-medium transition',
                      active
                        ? 'bg-white text-[#1d1d1f] shadow-sm'
                        : 'text-[#6e6e73] hover:text-[#1d1d1f]',
                    )}
                  >
                    {opt}
                  </button>
                )
              })}
            </div>

            {/* Channel Dropdown */}
            <select
              value={channel}
              onChange={(e) => updateParam({ channel: e.target.value || null })}
              aria-label="Filter by channel"
              className="rounded-full border border-black/[0.08] bg-[#f5f5f7] px-3.5 py-1.5 text-[12.5px] font-medium text-[#1d1d1f] focus:border-[#0071e3] focus:bg-white focus:outline-none"
            >
              <option value="">All Channels</option>
              {channels.map((ch) => (
                <option key={ch.id} value={ch.slug}>
                  {ch.name}
                </option>
              ))}
            </select>

            {/* Sort Dropdown */}
            <div className="inline-flex items-center gap-1.5 rounded-full border border-black/[0.08] bg-[#f5f5f7] px-3.5 py-1.5">
              <SlidersHorizontal className="h-3.5 w-3.5 text-[#86868b]" />
              <select
                value={sort}
                onChange={(e) => updateParam({ sort: e.target.value })}
                aria-label="Sort articles"
                className="bg-transparent text-[12.5px] font-medium text-[#1d1d1f] focus:outline-none"
              >
                <option value="newest">Newest First</option>
                <option value="oldest">Oldest First</option>
                <option value="credibility_desc">Highest Credibility</option>
                <option value="credibility_asc">Lowest Credibility</option>
              </select>
            </div>
          </div>
        </div>

        {/* Verdict Pills */}
        <div className="flex flex-wrap items-center justify-between gap-3 border-t border-black/[0.05] pt-3.5">
          <div className="flex flex-wrap items-center gap-1.5">
            {VERDICT_OPTIONS.map((opt) => {
              const active = verdict === opt.value
              return (
                <button
                  key={opt.label}
                  type="button"
                  onClick={() => updateParam({ verdict: opt.value || null })}
                  className={cn(
                    'shrink-0 rounded-full px-3.5 py-1.5 text-[12px] font-medium transition',
                    active
                      ? 'bg-[#1d1d1f] text-white'
                      : 'bg-[#f5f5f7] text-[#515154] hover:bg-[#e8e8ed]',
                  )}
                >
                  {opt.label}
                </button>
              )
            })}
          </div>

          {hasFilters && (
            <button
              type="button"
              onClick={clearFilters}
              className="shrink-0 text-[12px] font-medium text-[#0071e3] transition hover:underline"
            >
              Reset filters
            </button>
          )}
        </div>
      </div>

      {/* Results */}
      <div className="mt-7">
        {error && <ErrorBanner message={error} onRetry={loadArticles} className="mb-6" />}

        {loading ? (
          <div className="grid gap-5 sm:grid-cols-2 lg:grid-cols-3">
            {Array.from({ length: 9 }).map((_, i) => (
              <ArticleCardSkeleton key={i} />
            ))}
          </div>
        ) : articles.length > 0 ? (
          <>
            <div className="grid gap-5 sm:grid-cols-2 lg:grid-cols-3">
              {articles.map((article) => (
                <ArticleCard key={article.id} article={article} />
              ))}
            </div>

            {/* Pagination */}
            {pages > 1 && (
              <div className="mt-10 flex items-center justify-center gap-3">
                <button
                  type="button"
                  disabled={page <= 1}
                  onClick={() => updateParam({ page: String(page - 1) })}
                  className="inline-flex items-center gap-1 rounded-full border border-black/[0.08] bg-white px-4 py-2 text-[13px] font-medium text-[#1d1d1f] transition hover:bg-[#fbfbfd] disabled:cursor-not-allowed disabled:opacity-40"
                >
                  <ChevronLeft className="h-4 w-4" />
                  Previous
                </button>
                <span className="tabular-nums px-2 text-[13px] font-medium text-[#6e6e73]">
                  Page <span className="text-[#1d1d1f]">{page}</span> of {pages}
                </span>
                <button
                  type="button"
                  disabled={page >= pages}
                  onClick={() => updateParam({ page: String(page + 1) })}
                  className="inline-flex items-center gap-1 rounded-full border border-black/[0.08] bg-white px-4 py-2 text-[13px] font-medium text-[#1d1d1f] transition hover:bg-[#fbfbfd] disabled:cursor-not-allowed disabled:opacity-40"
                >
                  Next
                  <ChevronRight className="h-4 w-4" />
                </button>
              </div>
            )}
          </>
        ) : (
          <EmptyState
            icon={Newspaper}
            title={hasFilters ? 'No stories match your filters' : 'Your live feed is empty'}
            description={
              hasFilters
                ? 'Try clearing a filter or broadening your search query.'
                : 'Refresh your news channels to fetch and score the latest articles.'
            }
            action={
              hasFilters ? (
                <button
                  type="button"
                  onClick={clearFilters}
                  className="rounded-full bg-[#1d1d1f] px-5 py-2.5 text-[13.5px] font-medium text-white transition hover:opacity-90"
                >
                  Clear All Filters
                </button>
              ) : (
                <button
                  type="button"
                  onClick={handleRefresh}
                  disabled={scraping}
                  className="inline-flex items-center gap-2 rounded-full bg-[#0071e3] px-5 py-2.5 text-[13.5px] font-medium text-white transition hover:bg-[#0077ed] disabled:opacity-60"
                >
                  <RefreshCw className={`h-4 w-4 ${scraping ? 'animate-spin' : ''}`} />
                  Refresh Live Channels
                </button>
              )
            }
          />
        )}
      </div>
    </div>
  )
}
