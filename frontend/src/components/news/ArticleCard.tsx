import { Link } from 'react-router-dom'
import { ArrowUpRight } from 'lucide-react'
import type { ArticleSummaryOut } from '../../types/api'
import { formatRelativeTime, getEffectiveVerdict } from '../../lib/format'
import { VerdictBadge } from '../verification/VerdictBadge'

interface ArticleCardProps {
  article: ArticleSummaryOut
}

export function ArticleCard({ article }: ArticleCardProps) {
  const effectiveVerdict = getEffectiveVerdict(article.verdict, article.ml_label)
  const fallbackSrc =
    article.region?.toLowerCase() === 'india'
      ? '/images/fallback-india.jpg'
      : '/images/fallback-global.jpg'
  const mlScore =
    article.ml_credibility_score !== null && article.ml_credibility_score !== undefined
      ? Math.round(article.ml_credibility_score * 100)
      : null
  const cleanSummary = article.summary?.trim() || ''

  return (
    <Link
      to={`/articles/${article.id}`}
      className="apple-card apple-card-hover group flex h-full flex-col overflow-hidden"
    >
      {/* Clean editorial thumbnail with bespoke frosted-glass fallback */}
      <div className="relative h-44 w-full overflow-hidden bg-[#f5f5f7]">
        <img
          src={article.image_url || fallbackSrc}
          alt=""
          loading="lazy"
          className="h-full w-full object-cover object-[50%_20%] transition-transform duration-500 ease-out group-hover:scale-[1.03]"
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
        {article.region && (
          <span className="absolute top-3 left-3 z-[2] rounded-full bg-white/88 px-2.5 py-1 text-[10.5px] font-medium text-[#1d1d1f] shadow-sm backdrop-blur-md">
            {article.region}
          </span>
        )}
      </div>

      <div className="flex flex-1 flex-col p-5">
        <div className="flex items-center justify-between gap-2 text-[12px] text-[#6e6e73]">
          <span className="truncate font-medium text-[#515154]">{article.channel_name}</span>
          <span className="shrink-0 text-[#86868b]">
            {formatRelativeTime(article.published_at || article.scraped_at)}
          </span>
        </div>

        <h3 className="mt-2.5 line-clamp-2 text-[17px] leading-[1.32] font-semibold text-[#1d1d1f] transition-colors group-hover:text-[#0071e3]">
          {article.title}
        </h3>

        {cleanSummary && (
          <p className="mt-2 line-clamp-2 text-[13.5px] leading-relaxed text-[#6e6e73]">
            {cleanSummary}
          </p>
        )}

        <div className="mt-auto flex items-center justify-between gap-2 pt-5">
          {effectiveVerdict ? (
            <VerdictBadge verdict={effectiveVerdict} size="sm" />
          ) : (
            <span className="rounded-full bg-[#ececef] px-2.5 py-1 text-[11.5px] font-medium text-[#515154]">
              Unscored
            </span>
          )}

          <div className="flex items-center gap-1.5 text-[12px] text-[#6e6e73]">
            {mlScore !== null && (
              <span className="tabular-nums font-medium text-[#1d1d1f]">
                {mlScore}% ML
              </span>
            )}
            <ArrowUpRight className="h-3.5 w-3.5 text-[#86868b] transition-transform group-hover:translate-x-0.5 group-hover:-translate-y-0.5 group-hover:text-[#0071e3]" />
          </div>
        </div>
      </div>
    </Link>
  )
}

export function ArticleCardSkeleton() {
  return (
    <div className="apple-card overflow-hidden">
      <div className="skeleton h-44 w-full" />
      <div className="p-5">
        <div className="flex justify-between">
          <div className="skeleton h-3 w-24 rounded-full" />
          <div className="skeleton h-3 w-12 rounded-full" />
        </div>
        <div className="skeleton mt-3 h-5 w-11/12 rounded-full" />
        <div className="skeleton mt-2 h-5 w-3/4 rounded-full" />
        <div className="skeleton mt-3 h-3.5 w-full rounded-full" />
        <div className="skeleton mt-1.5 h-3.5 w-4/5 rounded-full" />
        <div className="mt-5 flex items-center justify-between">
          <div className="skeleton h-6 w-28 rounded-full" />
          <div className="skeleton h-3.5 w-14 rounded-full" />
        </div>
      </div>
    </div>
  )
}
