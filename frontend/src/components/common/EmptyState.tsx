import type { LucideIcon } from 'lucide-react'
import type { ReactNode } from 'react'
import { cn } from '../../lib/cn'

interface EmptyStateProps {
  icon: LucideIcon
  title: string
  description: string
  action?: ReactNode
  className?: string
}

export function EmptyState({
  icon: Icon,
  title,
  description,
  action,
  className,
}: EmptyStateProps) {
  return (
    <div
      className={cn(
        'apple-card flex flex-col items-center justify-center px-6 py-16 text-center',
        className,
      )}
    >
      <div className="flex h-12 w-12 items-center justify-center rounded-2xl bg-[#f5f5f7] text-[#6e6e73]">
        <Icon className="h-6 w-6" strokeWidth={1.75} />
      </div>
      <h3 className="mt-5 text-[19px] font-semibold text-[#1d1d1f]">{title}</h3>
      <p className="mt-2 max-w-md text-[14px] leading-relaxed text-[#6e6e73]">
        {description}
      </p>
      {action && <div className="mt-6">{action}</div>}
    </div>
  )
}
