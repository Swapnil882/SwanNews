import { useCallback, useEffect, useState, type FormEvent } from 'react'
import { Link, useNavigate } from 'react-router-dom'
import {
  ArrowRight,
  Cpu,
  Database,
  Newspaper,
  RefreshCw,
  Search,
  Sparkles,
} from 'lucide-react'
import { api } from '../api/client'
import type { ArticleSummaryOut, ChannelOut } from '../types/api'
import { ChannelCarousel } from '../components/news/ChannelCarousel'
import { ArticleCard, ArticleCardSkeleton } from '../components/news/ArticleCard'
import { EmptyState } from '../components/common/EmptyState'
import { ErrorBanner } from '../components/common/ErrorBanner'
import { useToast } from '../components/common/Toast'
import { useHealth } from '../hooks/useHealth'

const HOW_IT_WORKS = [
  {
    icon: Cpu,
    step: '01',
    image: '/images/pipeline-ml.jpg',
    title: 'Calibrated ML Screening',
    description:
      'Text-only TF-IDF pipelines benchmarked on the cleaned LIAR corpus deliver instant probability scores with interpretable term weights.',
  },
  {
    icon: Database,
    step: '02',
    image: '/images/pipeline-rag.jpg',
    title: 'Hybrid RAG Retrieval',
    description:
      'Queries cross-reference live RSS news coverage and historical fact-checks with source diversity caps to prevent echo-chamber bias.',
  },
  {
    icon: Sparkles,
    step: '03',
    image: '/images/pipeline-llm.jpg',
    title: 'Grounded LLM Synthesis',
    description:
      'Pluggable Gemini, OpenAI, Ollama, or deterministic fallback analyzers produce neutral verdicts backed by numbered citations.',
  },
]

export function HomePage() {
  const navigate = useNavigate()
  const { showToast } = useToast()
  const { refresh: refreshHealth } = useHealth()

  const [query, setQuery] = useState('')
  const [channels, setChannels] = useState<ChannelOut[]>([])
  const [articles, setArticles] = useState<ArticleSummaryOut[]>([])
  const [loadingChannels, setLoadingChannels] = useState(true)
  const [loadingArticles, setLoadingArticles] = useState(true)
  const [scraping, setScraping] = useState(false)
  const [error, setError] = useState<string | null>(null)

  const loadData = useCallback(async () => {
    setError(null)
    setLoadingChannels(true)
    setLoadingArticles(true)
    try {
      const [ch, art] = await Promise.all([
        api.getChannels(),
        api.getArticles({ page: 1, page_size: 6, sort: 'newest' }),
      ])
      setChannels(ch)
      setArticles(art.items)
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Unable to load dashboard data.')
    } finally {
      setLoadingChannels(false)
      setLoadingArticles(false)
    }
  }, [])

  useEffect(() => {
    void loadData()
  }, [loadData])

  const handleQuickVerify = (e: FormEvent) => {
    e.preventDefault()
    const trimmed = query.trim()
    if (!trimmed) {
      navigate('/verify')
      return
    }
    const isUrl = /^https?:\/\//i.test(trimmed)
    navigate(
      isUrl
        ? `/verify?url=${encodeURIComponent(trimmed)}`
        : `/verify?q=${encodeURIComponent(trimmed)}`,
    )
  }

  const handleRefreshChannels = async () => {
    setScraping(true)
    try {
      const result = await api.scrapeChannels()
      showToast(
        `Synced ${result.channels_scraped} channels`,
        result.errors.length > 0 ? 'info' : 'success',
        `${result.new_articles} new ${result.new_articles === 1 ? 'article' : 'articles'} indexed${result.errors.length > 0 ? ` · ${result.errors.length} feed warnings` : ''}`,
      )
      await Promise.all([loadData(), refreshHealth()])
    } catch (err) {
      showToast(
        'Could not refresh channels',
        'error',
        err instanceof Error ? err.message : undefined,
      )
    } finally {
      setScraping(false)
    }
  }

  return (
    <div className="mx-auto max-w-[1200px] px-4 pt-12 pb-8 sm:px-6 sm:pt-16 lg:px-8">
      {/* Apple Store India inspired Editorial Hero */}
      <section className="grid items-center gap-10 lg:grid-cols-12 lg:gap-12">
        <div className="lg:col-span-7">
          <p className="text-[13px] font-semibold tracking-[-0.01em] text-[#0071e3]">
            Real-Time News Verification
          </p>
          <h1 className="mt-2 text-[40px] leading-[1.06] font-semibold tracking-[-0.035em] text-[#1d1d1f] sm:text-[56px]">
            Verify every headline.
            <span className="block text-[#6e6e73]">Before you share it.</span>
          </h1>
          <p className="mt-5 max-w-xl text-[16.5px] leading-[1.52] text-[#6e6e73] sm:text-[18.5px]">
            Instant credibility checks combining calibrated ML scoring, live Indian and
            global news evidence, and citation-backed reasoning.
          </p>

          {/* Inline Quick-Verify Pill Bar */}
          <form
            onSubmit={handleQuickVerify}
            className="mt-8 flex max-w-2xl flex-col gap-2 rounded-[26px] border border-black/[0.08] bg-white p-2 shadow-[0_8px_28px_rgba(0,0,0,0.06)] transition focus-within:border-[#0071e3]/50 focus-within:shadow-[0_10px_32px_rgba(0,113,227,0.1)] sm:flex-row sm:items-center sm:rounded-full"
          >
            <div className="flex flex-1 items-center gap-2.5 px-3.5 py-2 sm:gap-3 sm:px-4">
              <Search className="h-4.5 w-4.5 shrink-0 text-[#86868b]" />
              <input
                type="text"
                value={query}
                onChange={(e) => setQuery(e.target.value)}
                placeholder="Paste a headline, claim, or URL…"
                className="w-full min-w-0 bg-transparent text-[14.5px] text-[#1d1d1f] placeholder:text-[#86868b] focus:outline-none sm:text-[15px]"
              />
            </div>
            <button
              type="submit"
              className="inline-flex shrink-0 items-center justify-center gap-1.5 rounded-full bg-[#0071e3] px-6 py-2.5 text-[14px] font-medium text-white transition hover:bg-[#0077ed]"
            >
              Verify
              <ArrowRight className="h-4 w-4" />
            </button>
          </form>
        </div>

        <div className="lg:col-span-5">
          <div className="overflow-hidden rounded-[26px] border border-black/[0.06] bg-white shadow-[0_16px_44px_rgba(0,0,0,0.06)]">
            <img
              src="/images/hero-editorial.jpg"
              alt="Frosted glass prism editorial illustration"
              className="aspect-[16/10] w-full object-cover lg:aspect-[16/11]"
            />
          </div>
        </div>
      </section>

      {error && (
        <div className="mt-10">
          <ErrorBanner message={error} onRetry={loadData} />
        </div>
      )}

      {/* Horizontal Apple-Style News Channels Carousel */}
      <section className="mt-16">
        <div className="mb-5 flex items-end justify-between gap-4">
          <div>
            <h2 className="text-[24px] font-semibold tracking-[-0.025em] text-[#1d1d1f] sm:text-[28px]">
              News Channels.{' '}
              <span className="font-normal text-[#6e6e73]">
                Live sources from India &amp; Global desks.
              </span>
            </h2>
          </div>
          <Link
            to="/channels"
            className="hidden shrink-0 items-center gap-1 text-[13.5px] font-medium text-[#0071e3] transition hover:underline sm:inline-flex"
          >
            Manage all
            <ArrowRight className="h-3.5 w-3.5" />
          </Link>
        </div>

        <ChannelCarousel channels={channels} loading={loadingChannels} />
      </section>

      {/* Latest Verified Stories Grid */}
      <section className="mt-16">
        <div className="mb-6 flex flex-wrap items-end justify-between gap-4">
          <div>
            <h2 className="text-[24px] font-semibold tracking-[-0.025em] text-[#1d1d1f] sm:text-[28px]">
              Latest Stories.{' '}
              <span className="font-normal text-[#6e6e73]">
                Screened as they arrive.
              </span>
            </h2>
          </div>
          <div className="flex items-center gap-3">
            <button
              type="button"
              onClick={handleRefreshChannels}
              disabled={scraping}
              className="inline-flex items-center gap-1.5 rounded-full border border-black/[0.08] bg-white px-4 py-2 text-[13px] font-medium text-[#1d1d1f] transition hover:bg-[#fbfbfd] disabled:opacity-60"
            >
              <RefreshCw className={`h-3.5 w-3.5 ${scraping ? 'animate-spin' : ''}`} />
              {scraping ? 'Refreshing…' : 'Refresh Channels'}
            </button>
            <Link
              to="/feed"
              className="inline-flex items-center gap-1 text-[13.5px] font-medium text-[#0071e3] transition hover:underline"
            >
              View feed
              <ArrowRight className="h-3.5 w-3.5" />
            </Link>
          </div>
        </div>

        {loadingArticles ? (
          <div className="grid gap-5 sm:grid-cols-2 lg:grid-cols-3">
            {Array.from({ length: 6 }).map((_, i) => (
              <ArticleCardSkeleton key={i} />
            ))}
          </div>
        ) : articles.length > 0 ? (
          <div className="grid gap-5 sm:grid-cols-2 lg:grid-cols-3">
            {articles.map((article) => (
              <ArticleCard key={article.id} article={article} />
            ))}
          </div>
        ) : (
          <EmptyState
            icon={Newspaper}
            title="No live stories ingested yet"
            description="Pull the latest headlines from your configured Indian and global RSS channels to score and browse them here."
            action={
              <button
                type="button"
                onClick={handleRefreshChannels}
                disabled={scraping}
                className="inline-flex items-center gap-2 rounded-full bg-[#0071e3] px-5 py-2.5 text-[14px] font-medium text-white transition hover:bg-[#0077ed] disabled:opacity-60"
              >
                <RefreshCw className={`h-4 w-4 ${scraping ? 'animate-spin' : ''}`} />
                {scraping ? 'Refreshing Live Channels…' : 'Refresh Live Channels'}
              </button>
            }
          />
        )}
      </section>

      {/* Subtle 3-Card How Verification Works Strip */}
      <section className="mt-20">
        <div className="mb-6">
          <h2 className="text-[24px] font-semibold tracking-[-0.025em] text-[#1d1d1f] sm:text-[28px]">
            How verification works.
          </h2>
        </div>

        <div className="grid gap-5 md:grid-cols-3">
          {HOW_IT_WORKS.map((item) => {
            const Icon = item.icon
            return (
              <div key={item.step} className="apple-card overflow-hidden">
                <div className="relative h-40 w-full overflow-hidden border-b border-black/[0.05] bg-[#f5f5f7]">
                  <img
                    src={item.image}
                    alt={item.title}
                    loading="lazy"
                    className="h-full w-full object-cover"
                  />
                </div>
                <div className="p-6">
                  <div className="flex items-center justify-between">
                    <div className="flex h-9 w-9 items-center justify-center rounded-[11px] bg-[#f5f5f7] text-[#1d1d1f]">
                      <Icon className="h-4.5 w-4.5" strokeWidth={1.8} />
                    </div>
                    <span className="tabular-nums text-[12px] font-semibold text-[#86868b]">
                      {item.step}
                    </span>
                  </div>
                  <h3 className="mt-4 text-[18px] font-semibold text-[#1d1d1f]">
                    {item.title}
                  </h3>
                  <p className="mt-2 text-[14px] leading-relaxed text-[#6e6e73]">
                    {item.description}
                  </p>
                </div>
              </div>
            )
          })}
        </div>
      </section>
    </div>
  )
}
