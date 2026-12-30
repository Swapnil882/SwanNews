import { ExternalLink, Database, Newspaper } from 'lucide-react'
import type { EvidenceItem } from '../../types/api'
import { formatDate, formatPercent } from '../../lib/format'
import { cn } from '../../lib/cn'

interface EvidenceListProps {
  evidence: EvidenceItem[]
  highlightedCitation?: number | null
}

export function EvidenceList({ evidence, highlightedCitation }: EvidenceListProps) {
  if (!evidence || evidence.length === 0) {
    return (
      <div className="rounded-[20px] border border-black/[0.06] bg-[#f5f5f7] px-5 py-8 text-center">
        <p className="text-[14px] font-medium text-[#515154]">No matching evidence retrieved</p>
        <p className="mt-1 text-[12.5px] text-[#86868b]">
          Refresh live news channels or add more feeds to expand corroborating coverage.
        </p>
      </div>
    )
  }

  return (
    <div className="space-y-3">
      {evidence.map((item, idx) => {
        const citationNum = idx + 1
        const isLive = item.corpus_type === 'live_news'
        const isHighlighted = highlightedCitation === citationNum

        return (
          <article
            key={`${citationNum}-${item.source_title}-${item.url ?? ''}`}
            id={`evidence-${citationNum}`}
            className={cn(
              'rounded-[20px] border bg-white p-5 transition-all',
              isHighlighted
                ? 'border-[#0071e3]/45 shadow-[0_0_0_3px_rgba(0,113,227,0.1)]'
                : 'border-black/[0.06] hover:border-black/[0.12]',
            )}
          >
            <div className="flex flex-wrap items-start justify-between gap-3">
              <div className="flex min-w-0 items-start gap-3">
                <span className="mt-0.5 flex h-6 w-6 shrink-0 items-center justify-center rounded-full bg-[#1d1d1f] tabular-nums text-[11.5px] font-semibold text-white">
                  {citationNum}
                </span>
                <div className="min-w-0">
                  <div className="flex flex-wrap items-center gap-2">
                    <span className="text-[12.5px] font-semibold text-[#1d1d1f]">
                      {item.source_name}
                    </span>
                    <span
                      className={cn(
                        'inline-flex items-center gap-1 rounded-full px-2 py-0.5 text-[10.5px] font-medium',
                        isLive
                          ? 'bg-[#eef4ff] text-[#0071e3]'
                          : 'bg-[#f2f2f5] text-[#515154]',
                      )}
                    >
                      {isLive ? (
                        <>
                          <Newspaper className="h-3 w-3" />
                          Live News
                        </>
                      ) : (
                        <>
                          <Database className="h-3 w-3" />
                          Fact-Check Archive
                        </>
                      )}
                    </span>
                    {item.known_label && (
                      <span className="rounded-full bg-[#fff4db] px-2 py-0.5 text-[10.5px] font-medium capitalize text-[#9a6700]">
                        Rated: {item.known_label}
                      </span>
                    )}
                  </div>
                  <h4 className="mt-1.5 text-[15px] leading-snug font-semibold text-[#1d1d1f]">
                    {item.url ? (
                      <a
                        href={item.url}
                        target="_blank"
                        rel="noopener noreferrer"
                        className="inline-flex items-baseline gap-1 transition hover:text-[#0071e3]"
                      >
                        <span>{item.source_title}</span>
                        <ExternalLink className="h-3.5 w-3.5 shrink-0 translate-y-[1px] text-[#86868b]" />
                      </a>
                    ) : (
                      item.source_title
                    )}
                  </h4>
                </div>
              </div>

              <div className="flex shrink-0 items-center gap-2">
                <span className="tabular-nums rounded-full bg-[#f5f5f7] px-2.5 py-1 text-[11.5px] font-medium text-[#515154]">
                  {formatPercent(item.similarity_score, 0)} match
                </span>
              </div>
            </div>

            {item.snippet && (
              <p className="mt-3 pl-9 text-[13.5px] leading-relaxed text-[#515154]">
                “{item.snippet}”
              </p>
            )}

            <div className="mt-3 flex flex-wrap items-center justify-between gap-2 pl-9 text-[11.5px] text-[#86868b]">
              <span>{item.published_at ? formatDate(item.published_at) : 'Archive record'}</span>
              {item.url && (
                <a
                  href={item.url}
                  target="_blank"
                  rel="noopener noreferrer"
                  className="font-medium text-[#0071e3] transition hover:underline"
                >
                  Open source
                </a>
              )}
            </div>
          </article>
        )
      })}
    </div>
  )
}
