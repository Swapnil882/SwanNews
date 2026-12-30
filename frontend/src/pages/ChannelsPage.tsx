import { useCallback, useEffect, useState } from 'react'
import { Link } from 'react-router-dom'
import {
  AlertCircle,
  ExternalLink,
  Plus,
  RefreshCw,
  Rss,
} from 'lucide-react'
import { api } from '../api/client'
import type { ChannelCreate, ChannelOut } from '../types/api'
import {
  formatRelativeTime,
  getChannelAccent,
  getReliabilityLabel,
} from '../lib/format'
import { AddChannelModal } from '../components/news/AddChannelModal'
import { ErrorBanner } from '../components/common/ErrorBanner'
import { EmptyState } from '../components/common/EmptyState'
import { useToast } from '../components/common/Toast'
import { useHealth } from '../hooks/useHealth'
import { cn } from '../lib/cn'

export function ChannelsPage() {
  const { showToast } = useToast()
  const { refresh: refreshHealth } = useHealth()

  const [channels, setChannels] = useState<ChannelOut[]>([])
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState<string | null>(null)
  const [scrapingAll, setScrapingAll] = useState(false)
  const [scrapingId, setScrapingId] = useState<number | null>(null)
  const [togglingId, setTogglingId] = useState<number | null>(null)
  const [modalOpen, setModalOpen] = useState(false)

  const loadChannels = useCallback(async () => {
    setLoading(true)
    setError(null)
    try {
      const data = await api.getChannels()
      setChannels(data)
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Unable to load channels.')
    } finally {
      setLoading(false)
    }
  }, [])

  useEffect(() => {
    void loadChannels()
  }, [loadChannels])

  const handleToggle = async (channel: ChannelOut) => {
    setTogglingId(channel.id)
    try {
      const updated = await api.updateChannel(channel.id, { enabled: !channel.enabled })
      setChannels((prev) => prev.map((c) => (c.id === updated.id ? updated : c)))
      showToast(
        `${updated.name} ${updated.enabled ? 'enabled' : 'paused'}`,
        'info',
      )
    } catch (err) {
      showToast(
        'Could not update channel',
        'error',
        err instanceof Error ? err.message : undefined,
      )
    } finally {
      setTogglingId(null)
    }
  }

  const handleScrapeOne = async (channel: ChannelOut) => {
    setScrapingId(channel.id)
    try {
      const res = await api.scrapeChannels(channel.id)
      showToast(
        `Synced ${channel.name}`,
        res.errors.length > 0 ? 'info' : 'success',
        `${res.new_articles} new ${res.new_articles === 1 ? 'article' : 'articles'} indexed${res.errors.length > 0 ? ` · ${res.errors[0]}` : ''}`,
      )
      await Promise.all([loadChannels(), refreshHealth()])
    } catch (err) {
      showToast(
        `Failed to sync ${channel.name}`,
        'error',
        err instanceof Error ? err.message : undefined,
      )
    } finally {
      setScrapingId(null)
    }
  }

  const handleScrapeAll = async () => {
    setScrapingAll(true)
    try {
      const res = await api.scrapeChannels()
      showToast(
        `Synced ${res.channels_scraped} channels`,
        res.errors.length > 0 ? 'info' : 'success',
        `${res.new_articles} new articles added${res.errors.length > 0 ? ` · ${res.errors.length} warnings` : ''}`,
      )
      await Promise.all([loadChannels(), refreshHealth()])
    } catch (err) {
      showToast(
        'Channel sync failed',
        'error',
        err instanceof Error ? err.message : undefined,
      )
    } finally {
      setScrapingAll(false)
    }
  }

  const handleCreate = async (payload: ChannelCreate) => {
    const created = await api.createChannel(payload)
    setChannels((prev) => [created, ...prev])
    showToast(`Added ${created.name}`, 'success', 'Ready to scrape live articles.')
    void refreshHealth()
  }

  return (
    <div className="mx-auto max-w-[1200px] px-4 pt-10 pb-8 sm:px-6 lg:px-8">
      <div className="flex flex-col justify-between gap-4 sm:flex-row sm:items-end">
        <div>
          <h1 className="text-[32px] leading-tight font-semibold tracking-[-0.03em] text-[#1d1d1f] sm:text-[40px]">
            News Channels
          </h1>
          <p className="mt-1.5 text-[15.5px] text-[#6e6e73]">
            Manage curated Indian and global RSS sources or add your own feeds.
          </p>
        </div>
        <div className="flex flex-wrap items-center gap-2.5">
          <button
            type="button"
            onClick={handleScrapeAll}
            disabled={scrapingAll}
            className="inline-flex items-center gap-1.5 rounded-full border border-black/[0.08] bg-white px-4 py-2.5 text-[13.5px] font-medium text-[#1d1d1f] transition hover:bg-[#fbfbfd] disabled:opacity-60"
          >
            <RefreshCw className={`h-4 w-4 ${scrapingAll ? 'animate-spin' : ''}`} />
            {scrapingAll ? 'Syncing All…' : 'Sync All'}
          </button>
          <button
            type="button"
            onClick={() => setModalOpen(true)}
            className="inline-flex items-center gap-1.5 rounded-full bg-[#0071e3] px-5 py-2.5 text-[13.5px] font-medium text-white transition hover:bg-[#0077ed]"
          >
            <Plus className="h-4 w-4" />
            Add RSS Feed
          </button>
        </div>
      </div>

      {error && (
        <div className="mt-6">
          <ErrorBanner message={error} onRetry={loadChannels} />
        </div>
      )}

      <div className="mt-8">
        {loading ? (
          <div className="grid gap-5 md:grid-cols-2">
            {Array.from({ length: 6 }).map((_, i) => (
              <div key={i} className="apple-card p-6">
                <div className="flex items-center justify-between">
                  <div className="skeleton h-12 w-12 rounded-[14px]" />
                  <div className="skeleton h-6 w-11 rounded-full" />
                </div>
                <div className="skeleton mt-4 h-5 w-2/3 rounded-full" />
                <div className="skeleton mt-2 h-3.5 w-1/2 rounded-full" />
                <div className="skeleton mt-6 h-9 w-full rounded-full" />
              </div>
            ))}
          </div>
        ) : channels.length > 0 ? (
          <div className="grid gap-5 md:grid-cols-2">
            {channels.map((channel) => {
              const accent = getChannelAccent(channel.slug, channel.name)
              const isIndia = channel.region?.toLowerCase() === 'india'
              const isScraping = scrapingId === channel.id
              const isToggling = togglingId === channel.id

              return (
                <div
                  key={channel.id}
                  className={cn(
                    'apple-card flex flex-col justify-between overflow-hidden transition-opacity',
                    !channel.enabled && 'opacity-70',
                  )}
                >
                  <div
                    className="h-1 w-full"
                    style={{
                      backgroundColor: isIndia ? '#d6a468' : '#0071e3',
                      opacity: channel.enabled ? 0.72 : 0.3,
                    }}
                  />
                  <div className="flex flex-1 flex-col justify-between p-6">
                  <div>
                    <div className="flex items-start justify-between gap-3">
                      <div
                        className="flex h-12 w-12 items-center justify-center rounded-[14px] text-[15px] font-semibold"
                        style={{ backgroundColor: accent.bg, color: accent.fg }}
                      >
                        {accent.initials}
                      </div>

                      {/* Apple-style toggle switch */}
                      <button
                        type="button"
                        role="switch"
                        aria-checked={channel.enabled}
                        aria-label={`Toggle ${channel.name}`}
                        disabled={isToggling}
                        onClick={() => void handleToggle(channel)}
                        className={cn(
                          'relative inline-flex h-[26px] w-[44px] shrink-0 items-center rounded-full transition-colors duration-200 focus:outline-none disabled:opacity-60',
                          channel.enabled ? 'bg-[#1d7a46]' : 'bg-[#d2d2d7]',
                        )}
                      >
                        <span
                          className={cn(
                            'inline-block h-[22px] w-[22px] rounded-full bg-white shadow-sm transition-transform duration-200',
                            channel.enabled ? 'translate-x-[20px]' : 'translate-x-[2px]',
                          )}
                        />
                      </button>
                    </div>

                    <div className="mt-4">
                      <div className="flex items-center gap-2">
                        <h3 className="truncate text-[17px] font-semibold text-[#1d1d1f]">
                          {channel.name}
                        </h3>
                        {channel.homepage_url && (
                          <a
                            href={channel.homepage_url}
                            target="_blank"
                            rel="noopener noreferrer"
                            className="shrink-0 text-[#86868b] transition hover:text-[#0071e3]"
                            aria-label={`Open ${channel.name}`}
                          >
                            <ExternalLink className="h-3.5 w-3.5" />
                          </a>
                        )}
                      </div>
                      <div className="mt-1.5 flex flex-wrap items-center gap-1.5">
                        <span
                          className={cn(
                            'rounded-full px-2.5 py-0.5 text-[11px] font-medium',
                            isIndia
                              ? 'bg-[#fff4e6] text-[#9a6700]'
                              : 'bg-[#eef4ff] text-[#0071e3]',
                          )}
                        >
                          {channel.region}
                        </span>
                        <span className="rounded-full bg-[#f5f5f7] px-2.5 py-0.5 text-[11px] font-medium text-[#6e6e73]">
                          {getReliabilityLabel(channel.reliability_tier)}
                        </span>
                        {channel.category && (
                          <span className="rounded-full bg-[#f5f5f7] px-2.5 py-0.5 text-[11px] font-medium text-[#6e6e73]">
                            {channel.category}
                          </span>
                        )}
                      </div>
                    </div>

                    {channel.last_error && (
                      <div className="mt-3.5 flex items-start gap-2 rounded-[12px] bg-[#fdeceb] px-3 py-2 text-[11.5px] text-[#c4302b]">
                        <AlertCircle className="mt-0.5 h-3.5 w-3.5 shrink-0" />
                        <span className="line-clamp-2">{channel.last_error}</span>
                      </div>
                    )}
                  </div>

                  <div className="mt-6 space-y-3 border-t border-black/[0.06] pt-4">
                    <div className="flex items-center justify-between text-[12px] text-[#6e6e73]">
                      <span className="tabular-nums font-medium text-[#1d1d1f]">
                        {channel.article_count} articles
                      </span>
                      <span>Synced {formatRelativeTime(channel.last_scraped_at)}</span>
                    </div>

                    <div className="flex items-center gap-2">
                      <button
                        type="button"
                        onClick={() => void handleScrapeOne(channel)}
                        disabled={isScraping || scrapingAll}
                        className="inline-flex flex-1 items-center justify-center gap-1.5 rounded-full bg-[#f5f5f7] px-3.5 py-2 text-[12.5px] font-medium text-[#1d1d1f] transition hover:bg-[#e8e8ed] disabled:opacity-60"
                      >
                        <RefreshCw
                          className={`h-3.5 w-3.5 ${isScraping ? 'animate-spin' : ''}`}
                        />
                        {isScraping ? 'Scraping…' : 'Scrape'}
                      </button>
                      <Link
                        to={`/feed?channel=${encodeURIComponent(channel.slug)}`}
                        className="inline-flex flex-1 items-center justify-center rounded-full border border-black/[0.08] bg-white px-3.5 py-2 text-[12.5px] font-medium text-[#0071e3] transition hover:bg-[#eef4ff]"
                      >
                        View Stories
                      </Link>
                    </div>
                  </div>
                  </div>
                </div>
              )
            })}
          </div>
        ) : (
          <EmptyState
            icon={Rss}
            title="No channels configured"
            description="Add a custom RSS or Atom feed to start pulling live stories."
            action={
              <button
                type="button"
                onClick={() => setModalOpen(true)}
                className="inline-flex items-center gap-2 rounded-full bg-[#0071e3] px-5 py-2.5 text-[14px] font-medium text-white"
              >
                <Plus className="h-4 w-4" />
                Add RSS Feed
              </button>
            }
          />
        )}
      </div>

      <AddChannelModal
        open={modalOpen}
        onClose={() => setModalOpen(false)}
        onSubmit={handleCreate}
      />
    </div>
  )
}
