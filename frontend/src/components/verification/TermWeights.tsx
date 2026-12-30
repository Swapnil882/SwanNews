import type { TermWeight } from '../../types/api'

interface TermWeightsProps {
  positive: TermWeight[]
  negative: TermWeight[]
  compact?: boolean
}

export function TermWeights({ positive, negative, compact = false }: TermWeightsProps) {
  const hasPos = positive && positive.length > 0
  const hasNeg = negative && negative.length > 0

  if (!hasPos && !hasNeg) {
    return (
      <p className="text-[13px] text-[#86868b]">
        No high-weight lexical terms extracted for this snippet.
      </p>
    )
  }

  return (
    <div className={compact ? 'space-y-4' : 'grid gap-4 sm:grid-cols-2'}>
      <div>
        <p className="mb-2 text-[11.5px] font-semibold tracking-[0.02em] text-[#1d7a46] uppercase">
          Credibility Signals
        </p>
        {hasPos ? (
          <div className="flex flex-wrap gap-1.5">
            {positive.slice(0, compact ? 6 : 10).map((item) => (
              <span
                key={`pos-${item.term}`}
                className="inline-flex items-center gap-1.5 rounded-full bg-[#e8f5ee] px-2.5 py-1 text-[12px] font-medium text-[#1d7a46]"
              >
                <span>{item.term}</span>
                <span className="tabular-nums text-[10.5px] opacity-75">
                  +{Math.abs(item.weight).toFixed(2)}
                </span>
              </span>
            ))}
          </div>
        ) : (
          <p className="text-[12.5px] text-[#86868b]">None dominant</p>
        )}
      </div>

      <div>
        <p className="mb-2 text-[11.5px] font-semibold tracking-[0.02em] text-[#c4302b] uppercase">
          Caution Signals
        </p>
        {hasNeg ? (
          <div className="flex flex-wrap gap-1.5">
            {negative.slice(0, compact ? 6 : 10).map((item) => (
              <span
                key={`neg-${item.term}`}
                className="inline-flex items-center gap-1.5 rounded-full bg-[#fdeceb] px-2.5 py-1 text-[12px] font-medium text-[#c4302b]"
              >
                <span>{item.term}</span>
                <span className="tabular-nums text-[10.5px] opacity-75">
                  -{Math.abs(item.weight).toFixed(2)}
                </span>
              </span>
            ))}
          </div>
        ) : (
          <p className="text-[12.5px] text-[#86868b]">None dominant</p>
        )}
      </div>
    </div>
  )
}
