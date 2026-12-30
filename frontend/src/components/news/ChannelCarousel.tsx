import { useEffect, useRef, useState } from 'react'
import { Link } from 'react-router-dom'
import { ChevronLeft, ChevronRight } from 'lucide-react'
import type { ChannelOut } from '../../types/api'
import {
  formatRelativeTime,
  getChannelAccent,
  getReliabilityLabel,
} from '../../lib/format'
import { cn } from '../../lib/cn'

interface ChannelCarouselProps {
  channels: ChannelOut[]
  loading?: boolean
}

export function ChannelCarousel({ channels, loading }: ChannelCarouselProps) {
  const scrollRef = useRef<HTMLDivElement>(null)
  const [canPrev, setCanPrev] = useState(false)
  const [canNext, setCanNext] = useState(true)

  const updateButtons = () => {
    const el = scrollRef.current
    if (!el) return
    setCanPrev(el.scrollLeft > 8)
    setCanNext(el.scrollLeft + el.clientWidth < el.scrollWidth - 8)
  }

  useEffect(() => {
    updateButtons()
    window.addEventListener('resize', updateButtons)
    return () => window.removeEventListener('resize', updateButtons)
  }, [channels.length, loading])

  const scrollBy = (direction: -1 | 1) => {
    const el = scrollRef.current
    if (!el) return
    el.scrollBy({ left: direction * 360, behavior: 'smooth' })
  }

  const visibleChannels = channels.filter((c) => c.enabled)
  const list = visibleChannels.length > 0 ? visibleChannels : channels

  return (
    <div className="relative">
      {/* Subtle Apple-style floating scroll arrows */}
      {!loading && list.length > 3 && (
        <>
          <button
            type="button"
            onClick={() => scrollBy(-1)}
            disabled={!canPrev}
            aria-label="Scroll channels left"
            className={cn(
              'absolute top-1/2 -left-3 z-10 hidden h-10 w-10 -translate-y-1/2 items-center justify-center rounded-full border border-black/[0.06] bg-white/92 text-[#1d1d1f] shadow-[0_6px_18px_rgba(0,0,0,0.08)] backdrop-blur-md transition lg:flex',
              canPrev ? 'opacity-100 hover:scale-105' : 'pointer-events-none opacity-0',
            )}
          >
            <ChevronLeft className="h-5 w-5" />
          </button>
          <button
            type="button"
            onClick={() => scrollBy(1)}
            disabled={!canNext}
            aria-label="Scroll channels right"
            className={cn(
              'absolute top-1/2 -right-3 z-10 hidden h-10 w-10 -translate-y-1/2 items-center justify-center rounded-full border border-black/[0.06] bg-white/92 text-[#1d1d1f] shadow-[0_6px_18px_rgba(0,0,0,0.08)] backdrop-blur-md transition lg:flex',
              canNext ? 'opacity-100 hover:scale-105' : 'pointer-events-none opacity-0',
            )}
          >
            <ChevronRight className="h-5 w-5" />
          </button>
        </>
      )}

      <div
        ref={scrollRef}
        onScroll={updateButtons}
        className="no-scrollbar flex snap-x snap-mandatory gap-4 overflow-x-auto px-1 pt-1 pb-4"
      >
        {loading
          ? Array.from({ length: 6 }).map((_, i) => (
              <div
                key={i}
                className="apple-card w-[200px] shrink-0 snap-start p-5"
              >
                <div className="skeleton h-12 w-12 rounded-[14px]" />
                <div className="skeleton mt-4 h-4 w-3/4 rounded-full" />
                <div className="skeleton mt-2 h-3 w-1/2 rounded-full" />
                <div className="skeleton mt-5 h-3 w-2/3 rounded-full" />
              </div>
            ))
          : list.map((channel) => {
              const accent = getChannelAccent(channel.slug, channel.name)
              return (
                <Link
                  key={channel.id}
                  to={`/feed?channel=${encodeURIComponent(channel.slug)}`}
                  className="apple-card apple-card-hover group flex w-[208px] shrink-0 snap-start flex-col justify-between p-5"
                >
                  <div>
                    <div className="flex items-start justify-between gap-2">
                      <div
                        className="flex h-12 w-12 items-center justify-center rounded-[14px] text-[15px] font-semibold tracking-[-0.02em] transition-transform duration-300 group-hover:scale-105"
                        style={{ backgroundColor: accent.bg, color: accent.fg }}
                      >
                        {accent.initials}
                      </div>
                      <span className="rounded-full bg-[#f5f5f7] px-2.5 py-1 text-[10.5px] font-medium text-[#6e6e73]">
                        {channel.region}
                      </span>
                    </div>

                    <h3 className="mt-4 line-clamp-1 text-[15px] font-semibold text-[#1d1d1f]">
                      {channel.name}
                    </h3>
                    <p className="mt-0.5 text-[12px] text-[#6e6e73]">
                      {getReliabilityLabel(channel.reliability_tier)}
                    </p>
                  </div>

                  <div className="mt-5 flex items-center justify-between border-t border-black/[0.05] pt-3 text-[11.5px] text-[#86868b]">
                    <span className="tabular-nums font-medium text-[#515154]">
                      {channel.article_count} stories
                    </span>
                    <span>{formatRelativeTime(channel.last_scraped_at)}</span>
                  </div>
                </Link>
              )
            })}
      </div>
    </div>
  )
}
