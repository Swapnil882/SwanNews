import {
  createContext,
  useCallback,
  useContext,
  useRef,
  useState,
  type ReactNode,
} from 'react'
import { CheckCircle2, AlertCircle, Info, X } from 'lucide-react'
import { cn } from '../../lib/cn'

type ToastVariant = 'success' | 'error' | 'info'

interface ToastItem {
  id: number
  message: string
  detail?: string
  variant: ToastVariant
}

interface ToastContextValue {
  showToast: (message: string, variant?: ToastVariant, detail?: string) => void
}

const ToastContext = createContext<ToastContextValue>({
  showToast: () => {},
})

export function ToastProvider({ children }: { children: ReactNode }) {
  const [toasts, setToasts] = useState<ToastItem[]>([])
  const idRef = useRef(1)

  const dismiss = useCallback((id: number) => {
    setToasts((prev) => prev.filter((t) => t.id !== id))
  }, [])

  const showToast = useCallback(
    (message: string, variant: ToastVariant = 'info', detail?: string) => {
      const id = idRef.current++
      setToasts((prev) => [...prev.slice(-3), { id, message, detail, variant }])
      window.setTimeout(() => {
        dismiss(id)
      }, 4500)
    },
    [dismiss],
  )

  return (
    <ToastContext.Provider value={{ showToast }}>
      {children}
      <div
        className="pointer-events-none fixed right-4 bottom-5 z-50 flex w-[calc(100vw-2rem)] max-w-sm flex-col gap-2.5 sm:right-6 sm:bottom-6"
        aria-live="polite"
      >
        {toasts.map((toast) => {
          const Icon =
            toast.variant === 'success'
              ? CheckCircle2
              : toast.variant === 'error'
                ? AlertCircle
                : Info
          return (
            <div
              key={toast.id}
              className="animate-toast-in pointer-events-auto flex items-start gap-3 rounded-[18px] border border-black/[0.08] bg-[#ffffff]/92 px-4 py-3.5 shadow-[0_12px_36px_rgba(0,0,0,0.12)] backdrop-blur-xl"
            >
              <Icon
                className={cn(
                  'mt-0.5 h-4.5 w-4.5 shrink-0',
                  toast.variant === 'success' && 'text-[#1d7a46]',
                  toast.variant === 'error' && 'text-[#c4302b]',
                  toast.variant === 'info' && 'text-[#0071e3]',
                )}
              />
              <div className="min-w-0 flex-1">
                <p className="text-[13.5px] font-medium leading-snug text-[#1d1d1f]">
                  {toast.message}
                </p>
                {toast.detail && (
                  <p className="mt-0.5 text-[12px] leading-snug text-[#6e6e73]">
                    {toast.detail}
                  </p>
                )}
              </div>
              <button
                type="button"
                onClick={() => dismiss(toast.id)}
                className="rounded-full p-1 text-[#86868b] transition hover:bg-black/5 hover:text-[#1d1d1f]"
                aria-label="Dismiss notification"
              >
                <X className="h-3.5 w-3.5" />
              </button>
            </div>
          )
        })}
      </div>
    </ToastContext.Provider>
  )
}

export function useToast() {
  return useContext(ToastContext)
}
