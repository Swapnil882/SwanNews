import { cn } from '../../lib/cn'

interface ConfidenceMeterProps {
  label: string
  value: number
  /** 'percent' expects 0..100, 'unit' expects 0..1 */
  scale?: 'percent' | 'unit'
  color?: string
  sublabel?: string
  className?: string
}

export function ConfidenceMeter({
  label,
  value,
  scale = 'percent',
  color = '#0071e3',
  sublabel,
  className,
}: ConfidenceMeterProps) {
  const normalized = scale === 'unit' ? value * 100 : value
  const clamped = Math.max(0, Math.min(100, Number.isFinite(normalized) ? normalized : 0))

  return (
    <div className={cn('space-y-2', className)}>
      <div className="flex items-baseline justify-between gap-2">
        <span className="text-[12.5px] font-medium text-[#6e6e73]">{label}</span>
        <div className="flex items-baseline gap-1.5">
          <span className="tabular-nums text-[15px] font-semibold text-[#1d1d1f]">
            {Math.round(clamped)}%
          </span>
          {sublabel && (
            <span className="text-[11.5px] capitalize text-[#86868b]">{sublabel}</span>
          )}
        </div>
      </div>
      <div className="h-2 w-full overflow-hidden rounded-full bg-[#ececef]">
        <div
          className="h-full rounded-full transition-all duration-700 ease-out"
          style={{ width: `${clamped}%`, backgroundColor: color }}
        />
      </div>
    </div>
  )
}
