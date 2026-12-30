import { getVerdictMeta } from '../../lib/format'
import { cn } from '../../lib/cn'

interface VerdictBadgeProps {
  verdict?: string | null
  prefix?: string
  size?: 'sm' | 'md' | 'lg'
  className?: string
  showDot?: boolean
}

export function VerdictBadge({
  verdict,
  prefix,
  size = 'sm',
  className,
  showDot = true,
}: VerdictBadgeProps) {
  const meta = getVerdictMeta(verdict)
  return (
    <span
      className={cn(
        'inline-flex items-center gap-1.5 rounded-full font-medium whitespace-nowrap',
        size === 'sm' && 'px-2.5 py-1 text-[11.5px] leading-none',
        size === 'md' && 'px-3 py-1.5 text-[12.5px] leading-none',
        size === 'lg' && 'px-3.5 py-2 text-[13.5px] leading-none font-semibold',
        className,
      )}
      style={{
        backgroundColor: meta.bgColor,
        color: meta.textColor,
      }}
    >
      {showDot && (
        <span
          className={cn(
            'shrink-0 rounded-full',
            size === 'sm' ? 'h-1.5 w-1.5' : 'h-2 w-2',
          )}
          style={{ backgroundColor: meta.dotColor }}
        />
      )}
      <span>{prefix ? `${prefix}: ${meta.label}` : meta.label}</span>
    </span>
  )
}
