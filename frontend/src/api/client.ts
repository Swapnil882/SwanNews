import { env } from '../config/env'
import type {
  ArticleDetailOut,
  ArticleQueryParams,
  ChannelCreate,
  ChannelOut,
  ChannelUpdate,
  HealthResponse,
  ModelsResponse,
  PaginatedArticlesOut,
  ScrapeResultOut,
  VerificationReportOut,
  VerifyRequest,
} from '../types/api'

const API_BASE = env.apiBaseUrl

export class ApiError extends Error {
  status: number
  detail: string

  constructor(status: number, detail: string) {
    super(detail)
    this.name = 'ApiError'
    this.status = status
    this.detail = detail
  }
}

async function request<T>(path: string, init?: RequestInit): Promise<T> {
  let response: Response
  try {
    response = await fetch(`${API_BASE}${path}`, {
      headers: {
        'Content-Type': 'application/json',
        ...(init?.headers ?? {}),
      },
      ...init,
    })
  } catch {
    throw new ApiError(0, `Unable to reach the ${env.appName} backend. Make sure FastAPI is running on port 8000.`)
  }

  if (!response.ok) {
    let detail = `Request failed (${response.status})`
    try {
      const payload = await response.json()
      if (typeof payload?.detail === 'string') {
        detail = payload.detail
      } else if (Array.isArray(payload?.detail) && payload.detail[0]?.msg) {
        detail = payload.detail.map((d: { msg: string }) => d.msg).join('; ')
      } else if (typeof payload?.message === 'string') {
        detail = payload.message
      }
    } catch {
      const text = await response.text().catch(() => '')
      if (text) detail = text.slice(0, 200)
    }
    throw new ApiError(response.status, detail)
  }

  if (response.status === 204) {
    return undefined as T
  }

  return (await response.json()) as T
}

export const api = {
  health: () => request<HealthResponse>('/health'),

  getChannels: () => request<ChannelOut[]>('/channels'),

  createChannel: (payload: ChannelCreate) =>
    request<ChannelOut>('/channels', {
      method: 'POST',
      body: JSON.stringify(payload),
    }),

  updateChannel: (id: number, payload: ChannelUpdate) =>
    request<ChannelOut>(`/channels/${id}`, {
      method: 'PATCH',
      body: JSON.stringify(payload),
    }),

  scrapeChannels: (channelId?: number) => {
    const qs = channelId ? `?channel_id=${encodeURIComponent(String(channelId))}` : ''
    return request<ScrapeResultOut>(`/channels/scrape${qs}`, {
      method: 'POST',
    })
  },

  getArticles: (params: ArticleQueryParams = {}) => {
    const sp = new URLSearchParams()
    if (params.channel) sp.set('channel', params.channel)
    if (params.region) sp.set('region', params.region)
    if (params.verdict) sp.set('verdict', params.verdict)
    if (params.q) sp.set('q', params.q)
    if (params.sort) sp.set('sort', params.sort)
    if (params.page) sp.set('page', String(params.page))
    if (params.page_size) sp.set('page_size', String(params.page_size))
    const qs = sp.toString()
    return request<PaginatedArticlesOut>(`/articles${qs ? `?${qs}` : ''}`)
  },

  getArticle: (id: number | string) => request<ArticleDetailOut>(`/articles/${id}`),

  analyzeArticle: (id: number | string) =>
    request<ArticleDetailOut>(`/articles/${id}/analyze`, {
      method: 'POST',
    }),

  analyzePending: (limit = 25, channel?: string) => {
    const sp = new URLSearchParams({ limit: String(limit) })
    if (channel) sp.set('channel', channel)
    return request<{ analyzed: number; remaining_unanalyzed: number; verdicts: Record<string, number> }>(
      `/articles/analyze-pending?${sp.toString()}`,
      { method: 'POST' },
    )
  },

  verify: (payload: VerifyRequest) =>
    request<VerificationReportOut>('/verify', {
      method: 'POST',
      body: JSON.stringify(payload),
    }),

  getModels: () => request<ModelsResponse>('/models'),
}
