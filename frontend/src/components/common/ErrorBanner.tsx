import { AlertCircle, RotateCw } from 'lucide-react'
import { cn } from '../../lib/cn'

interface ErrorBannerProps {
  title?: string
  message: string
  onRetry?: () => void
  className?: string
}

export function ErrorBanner({
  title = 'Something went wrong',
  message,
  onRetry,
  className,
}: ErrorBannerProps) {
  return (
    <div
      role="alert"
      className={cn(
        'flex flex-col items-start justify-between gap-4 rounded-[20px] border border-[#c4302b]/15 bg-[#fdeceb]/75 p-5 sm:flex-row sm:items-center',
        className,
      )}
    >
      <div className="flex items-start gap-3">
        <div className="mt-0.5 flex h-8 w-8 shrink-0 items-center justify-center rounded-full bg-[#c4302b]/10 text-[#c4302b]">
          <AlertCircle className="h-4.5 w-4.5" />
        </div>
        <div>
          <p className="text-[14px] font-semibold text-[#8f211e]">{title}</p>
          <p className="mt-0.5 text-[13px] leading-relaxed text-[#a2322d]">{message}</p>
        </div>
      </div>
      {onRetry && (
        <button
          type="button"
          onClick={onRetry}
          className="inline-flex shrink-0 items-center gap-1.5 rounded-full bg-white px-4 py-2 text-[13px] font-medium text-[#1d1d1f] shadow-sm ring-1 ring-black/8 transition hover:bg-[#f5f5f7]"
        >
          <RotateCw className="h-3.5 w-3.5" />
          Retry
        </button>
      )}
    </div>
  )
}
