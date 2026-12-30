function parseTimestamp(value?: string | null): Date | null {
  if (!value) return null
  const trimmed = value.trim()
  if (!trimmed) return null
  // Naive ISO timestamps from SQLite/FastAPI (no Z or ±HH:MM offset) are UTC.
  const isNaiveIso = /^\d{4}-\d{2}-\d{2}[T ]\d{2}:\d{2}(:\d{2}(\.\d+)?)?$/.test(trimmed)
  const normalized = isNaiveIso ? `${trimmed.replace(' ', 'T')}Z` : trimmed
  const date = new Date(normalized)
  return Number.isNaN(date.getTime()) ? null : date
}

export function formatRelativeTime(value?: string | null): string {
  if (!value) return 'Never'
  const date = parseTimestamp(value)
  if (!date) return 'Unknown'
  const diffSec = Math.round((Date.now() - date.getTime()) / 1000)
  if (diffSec < 45) return 'Just now'
  const diffMin = Math.floor(diffSec / 60)
  if (diffMin < 60) return `${diffMin}m ago`
  const diffHr = Math.floor(diffMin / 60)
  if (diffHr < 24) return `${diffHr}h ago`
  const diffDay = Math.floor(diffHr / 24)
  if (diffDay < 30) return `${diffDay}d ago`
  return date.toLocaleDateString('en-IN', { day: 'numeric', month: 'short', year: 'numeric' })
}

export function formatDate(value?: string | null): string {
  if (!value) return 'Date unavailable'
  const date = parseTimestamp(value)
  if (!date) return value
  return date.toLocaleDateString('en-IN', {
    day: 'numeric',
    month: 'short',
    year: 'numeric',
  })
}

export function formatPercent(value?: number | null, digits = 1): string {
  if (value === null || value === undefined || Number.isNaN(value)) return '—'
  const pct = value <= 1 && value >= 0 ? value * 100 : value
  return `${pct.toFixed(digits)}%`
}

export function formatNumber(value?: number | null): string {
  if (value === null || value === undefined || Number.isNaN(value)) return '—'
  return new Intl.NumberFormat('en-IN').format(value)
}

export function getDomain(url?: string | null): string {
  if (!url) return ''
  try {
    return new URL(url).hostname.replace(/^www\./, '')
  } catch {
    return url
  }
}

export interface VerdictMeta {
  label: string
  shortLabel: string
  textColor: string
  bgColor: string
  barColor: string
  dotColor: string
}

export function getVerdictMeta(verdict?: string | null): VerdictMeta {
  switch (verdict) {
    case 'likely_credible':
      return {
        label: 'Likely Credible',
        shortLabel: 'Credible',
        textColor: '#1d7a46',
        bgColor: '#e8f5ee',
        barColor: '#1d7a46',
        dotColor: '#229954',
      }
    case 'mixed_or_unverified':
      return {
        label: 'Mixed / Unverified',
        shortLabel: 'Unverified',
        textColor: '#9a6700',
        bgColor: '#fff4db',
        barColor: '#b7791f',
        dotColor: '#d69e2e',
      }
    case 'likely_misleading':
      return {
        label: 'Likely Misleading',
        shortLabel: 'Misleading',
        textColor: '#c4302b',
        bgColor: '#fdeceb',
        barColor: '#c4302b',
        dotColor: '#d93f39',
      }
    case 'insufficient_evidence':
    default:
      return {
        label: verdict === 'insufficient_evidence' ? 'Insufficient Evidence' : 'ML Scored Only',
        shortLabel: verdict === 'insufficient_evidence' ? 'Insufficient' : 'Pending Review',
        textColor: '#515154',
        bgColor: '#ececef',
        barColor: '#6e6e73',
        dotColor: '#86868b',
      }
  }
}

export function getEffectiveVerdict(
  verdict?: string | null,
  mlLabel?: string | null,
): string | null {
  if (verdict) return verdict
  if (!mlLabel) return null
  return mlLabel === 'credible' ? 'likely_credible' : 'likely_misleading'
}

export function getReliabilityLabel(tier?: string | null): string {
  switch (tier) {
    case 'fact_check':
      return 'Fact-Check Desk'
    case 'mainstream':
      return 'Mainstream'
    case 'user_added':
      return 'Custom Feed'
    default:
      return tier ? tier.replace(/_/g, ' ') : 'News Source'
  }
}

export function getChannelAccent(slug?: string | null, name?: string | null): {
  bg: string
  fg: string
  initials: string
} {
  const key = (slug || name || 'VN').toLowerCase()
  const palette = [
    { bg: '#eef4ff', fg: '#1d4ed8' },
    { bg: '#e8f5ee', fg: '#1d7a46' },
    { bg: '#fff4db', fg: '#9a6700' },
    { bg: '#fdeceb', fg: '#b42318' },
    { bg: '#f2efff', fg: '#5b3cc4' },
    { bg: '#e7f6f8', fg: '#0e6d7a' },
    { bg: '#f2f2f5', fg: '#1d1d1f' },
  ]
  let hash = 0
  for (let i = 0; i < key.length; i += 1) {
    hash = (hash * 31 + key.charCodeAt(i)) | 0
  }
  const color = palette[Math.abs(hash) % palette.length]
  const words = (name || slug || 'VN')
    .replace(/^the\s+/i, '')
    .trim()
    .split(/\s+/)
  const initials =
    words.length >= 2
      ? `${words[0][0]}${words[1][0]}`.toUpperCase()
      : (words[0] || 'VN').slice(0, 2).toUpperCase()
  return { ...color, initials }
}

export function formatProviderName(provider?: string | null): string {
  if (!provider) return 'Unknown'
  const lower = provider.toLowerCase()
  if (lower.includes('gemini')) return 'Gemini'
  if (lower.includes('openai') || lower.includes('gpt')) return 'OpenAI'
  if (lower.includes('ollama')) return 'Ollama'
  if (lower.includes('fallback') || lower.includes('extractive')) return 'Extractive Fallback'
  return provider
}

export function humanizeModelName(name?: string | null): string {
  if (!name) return '—'
  return name
    .replace(/_/g, ' ')
    .replace(/([a-z0-9])([A-Z])/g, '$1 $2')
    .replace(/([A-Z]+)([A-Z][a-z])/g, '$1 $2')
    .replace(/\s+/g, ' ')
    .trim()
    .replace(/\b\w/g, (c) => c.toUpperCase())
}

export function formatEmbeddingMode(mode?: string | null): string {
  if (!mode) return '—'
  const lower = mode.trim().toLowerCase()
  if (lower === 'tfidf_bm25') return 'TF-IDF + BM25'
  if (lower === 'tfidf') return 'TF-IDF'
  if (lower === 'gemini') return 'Gemini Embeddings'
  if (lower === 'openai') return 'OpenAI Embeddings'
  return lower.replace(/[_-]+/g, ' ').replace(/\b\w/g, (c) => c.toUpperCase())
}

export function formatDbDialect(dialect?: string | null): string {
  if (!dialect) return 'SQLite'
  const lower = dialect.trim().toLowerCase()
  if (lower.includes('postgres')) return 'PostgreSQL'
  if (lower.includes('sqlite')) return 'SQLite'
  return dialect
}

function humanizeStatusLabel(raw?: string | null, fallback = 'Unverified'): string {
  if (!raw) return fallback
  const cleaned = raw.trim().replace(/[_-]+/g, ' ').replace(/\s+/g, ' ')
  if (!cleaned) return fallback
  return cleaned.replace(/\b\w/g, (c) => c.toUpperCase())
}

export function formatClaimStatus(status?: string | null): {
  label: string
  bg: string
  fg: string
} {
  const s = (status || '').toLowerCase()
  if (s === 'partially_supported' || s.includes('partial') || s.includes('mixed')) {
    return { label: humanizeStatusLabel(status, 'Partially Supported'), bg: '#fff4db', fg: '#9a6700' }
  }
  if (s.includes('support') || s.includes('true') || s.includes('credib') || s.includes('corroborat')) {
    return { label: humanizeStatusLabel(status, 'Supported'), bg: '#e8f5ee', fg: '#1d7a46' }
  }
  if (s.includes('refut') || s.includes('false') || s.includes('mislead') || s.includes('contradict')) {
    return { label: humanizeStatusLabel(status, 'Disputed'), bg: '#fdeceb', fg: '#c4302b' }
  }
  if (s === 'insufficient_evidence') {
    return { label: 'Insufficient Evidence', bg: '#ececef', fg: '#515154' }
  }
  return { label: humanizeStatusLabel(status, 'Unverified'), bg: '#ececef', fg: '#515154' }
}
