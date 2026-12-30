import { useEffect, useState, type ReactNode } from 'react'
import { Link, NavLink, useLocation } from 'react-router-dom'
import { ShieldCheck, Menu, X } from 'lucide-react'
import { useHealth } from '../../hooks/useHealth'
import { cn } from '../../lib/cn'
import { formatDbDialect, formatProviderName } from '../../lib/format'
import { env } from '../../config/env'

const NAV_ITEMS = [
  { to: '/', label: 'Home', end: true },
  { to: '/feed', label: 'Live Feed' },
  { to: '/verify', label: 'Verify' },
  { to: '/channels', label: 'Channels' },
  { to: '/models', label: 'Models' },
]

export function Layout({ children }: { children: ReactNode }) {
  const { health, online, loading } = useHealth()
  const [mobileOpen, setMobileOpen] = useState(false)
  const { pathname } = useLocation()

  useEffect(() => {
    window.scrollTo({ top: 0, behavior: 'instant' })
  }, [pathname])

  return (
    <div className="flex min-h-screen flex-col bg-[#f5f5f7] text-[#1d1d1f]">
      {/* Sticky Apple-style 48px translucent navbar */}
      <header className="sticky top-0 z-40 border-b border-black/[0.06] bg-[#fbfbfd]/82 backdrop-blur-xl supports-[backdrop-filter]:bg-[#fbfbfd]/75">
        <div className="mx-auto flex h-12 max-w-[1200px] items-center justify-between px-4 sm:px-6 lg:px-8">
          <Link
            to="/"
            className="flex items-center gap-2 text-[15px] font-semibold tracking-[-0.02em] text-[#1d1d1f] transition-opacity hover:opacity-75"
          >
            <span className="flex h-6 w-6 items-center justify-center rounded-[7px] bg-[#1d1d1f] text-white">
              <ShieldCheck className="h-3.5 w-3.5" strokeWidth={2.2} />
            </span>
            <span>{env.appName}</span>
          </Link>

          <nav className="hidden items-center gap-1 md:flex" aria-label="Primary">
            {NAV_ITEMS.map((item) => (
              <NavLink
                key={item.to}
                to={item.to}
                end={item.end}
                className={({ isActive }) =>
                  cn(
                    'rounded-full px-3 py-1.5 text-[12.5px] font-normal transition-colors',
                    isActive
                      ? 'bg-black/[0.06] font-medium text-[#1d1d1f]'
                      : 'text-[#6e6e73] hover:text-[#1d1d1f]',
                  )
                }
              >
                {item.label}
              </NavLink>
            ))}
          </nav>

          <div className="flex items-center gap-2">
            <Link
              to="/models"
              title={
                online && health
                  ? `API online · ${health.db_articles} articles · ${formatProviderName(health.llm_provider)}`
                  : 'Backend status'
              }
              className="hidden items-center gap-1.5 rounded-full border border-black/[0.06] bg-white/80 px-2.5 py-1 text-[11px] font-medium text-[#515154] transition hover:bg-white sm:inline-flex"
            >
              <span
                className={cn(
                  'h-1.5 w-1.5 rounded-full',
                  loading
                    ? 'bg-[#86868b] animate-pulse'
                    : online
                      ? 'bg-[#229954]'
                      : 'bg-[#c4302b]',
                )}
              />
              <span>
                {loading
                  ? 'Connecting'
                  : online
                    ? health?.ml_model_loaded
                      ? 'Live'
                      : 'API Online'
                    : 'Offline'}
              </span>
            </Link>

            <button
              type="button"
              onClick={() => setMobileOpen((v) => !v)}
              className="inline-flex h-8 w-8 items-center justify-center rounded-full text-[#1d1d1f] transition hover:bg-black/5 md:hidden"
              aria-label="Toggle navigation menu"
              aria-expanded={mobileOpen}
            >
              {mobileOpen ? <X className="h-4.5 w-4.5" /> : <Menu className="h-4.5 w-4.5" />}
            </button>
          </div>
        </div>

        {/* Mobile menu */}
        {mobileOpen && (
          <div className="border-t border-black/[0.06] bg-[#fbfbfd]/95 px-4 py-3 backdrop-blur-xl md:hidden">
            <nav className="flex flex-col gap-1" aria-label="Mobile navigation">
              {NAV_ITEMS.map((item) => (
                <NavLink
                  key={item.to}
                  to={item.to}
                  end={item.end}
                  onClick={() => setMobileOpen(false)}
                  className={({ isActive }) =>
                    cn(
                      'rounded-xl px-3.5 py-2.5 text-[14px] transition',
                      isActive
                        ? 'bg-black/[0.06] font-semibold text-[#1d1d1f]'
                        : 'text-[#515154] hover:bg-black/[0.04]',
                    )
                  }
                >
                  {item.label}
                </NavLink>
              ))}
            </nav>
            <div className="mt-3 flex items-center justify-between border-t border-black/[0.06] px-3.5 pt-3 text-[12px] text-[#6e6e73]">
              <span className="flex items-center gap-1.5">
                <span
                  className={cn(
                    'h-2 w-2 rounded-full',
                    online ? 'bg-[#229954]' : 'bg-[#c4302b]',
                  )}
                />
                {online ? 'Backend connected' : 'Backend offline'}
              </span>
              {online && health && (
                <span className="tabular-nums">{health.db_articles} articles indexed</span>
              )}
            </div>
          </div>
        )}
      </header>

      <main className="flex-1">{children}</main>

      {/* Calm Apple-style editorial footer */}
      <footer className="mt-20 border-t border-black/[0.06] bg-[#f5f5f7]">
        <div className="mx-auto max-w-[1200px] px-4 py-10 sm:px-6 lg:px-8">
          <div className="flex flex-col justify-between gap-6 border-b border-black/[0.06] pb-8 text-[12px] leading-relaxed text-[#6e6e73] md:flex-row md:items-end">
            <div className="max-w-xl space-y-1.5">
              <p className="font-semibold text-[#1d1d1f]">{env.appName} Intelligence</p>
              <p>
                Calibrated text-only ML screening paired with hybrid RAG evidence retrieval
                and grounded LLM synthesis. Automated scores assist journalistic review and
                do not substitute for primary source verification.
              </p>
            </div>
            <div className="flex flex-wrap items-center gap-5 text-[12px]">
              {NAV_ITEMS.map((item) => (
                <Link
                  key={item.to}
                  to={item.to}
                  className="text-[#515154] transition hover:text-[#1d1d1f]"
                >
                  {item.label}
                </Link>
              ))}
            </div>
          </div>
          <div className="flex flex-col justify-between gap-2 pt-5 text-[11.5px] text-[#86868b] sm:flex-row">
            <p>Built for transparent news verification across India &amp; Global desks.</p>
            {online && health ? (
              <p className="tabular-nums">
                {formatDbDialect(health.db_dialect)} ·{' '}
                {health.rag_stats.total_chunks.toLocaleString('en-IN')} RAG chunks ·{' '}
                {formatProviderName(health.llm_provider)}
              </p>
            ) : (
              <p>API: {env.apiBaseUrl}</p>
            )}
          </div>
        </div>
      </footer>
    </div>
  )
}
