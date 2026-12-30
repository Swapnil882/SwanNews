import type { LucideIcon } from 'lucide-react'
import { cn } from '../../lib/cn'

interface MetricCardProps {
  label: string
  value: string
  subtext?: string
  icon?: LucideIcon
  accent?: 'default' | 'blue' | 'green'
  className?: string
}

export function MetricCard({
  label,
  value,
  subtext,
  icon: Icon,
  accent = 'default',
  className,
}: MetricCardProps) {
  return (
    <div className={cn('apple-card flex flex-col justify-between p-6', className)}>
      <div className="flex items-center justify-between gap-2">
        <span className="text-[12.5px] font-medium text-[#6e6e73]">{label}</span>
        {Icon && (
          <div
            className={cn(
              'flex h-8 w-8 items-center justify-center rounded-[10px]',
              accent === 'blue' && 'bg-[#eef4ff] text-[#0071e3]',
              accent === 'green' && 'bg-[#e8f5ee] text-[#1d7a46]',
              accent === 'default' && 'bg-[#f5f5f7] text-[#515154]',
            )}
          >
            <Icon className="h-4 w-4" strokeWidth={1.9} />
          </div>
        )}
      </div>
      <div className="mt-4">
        <p className="tabular-nums break-words text-[26px] leading-[1.12] font-semibold tracking-[-0.03em] text-[#1d1d1f] sm:text-[28px]">
          {value}
        </p>
        {subtext && (
          <p className="mt-2 text-[12.5px] leading-snug text-[#86868b]">{subtext}</p>
        )}
      </div>
    </div>
  )
}
