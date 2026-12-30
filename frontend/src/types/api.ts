export type Verdict =
  | 'likely_credible'
  | 'mixed_or_unverified'
  | 'likely_misleading'
  | 'insufficient_evidence'

export type MLLabel = 'credible' | 'misleading'
export type ConfidenceLevel = 'high' | 'medium' | 'low'
export type ReliabilityTier = 'fact_check' | 'mainstream' | 'user_added'
export type CorpusType = 'live_news' | 'liar_factcheck'

export interface RagStats {
  total_chunks: number
  liar_chunks: number
  live_news_chunks: number
  embedding_mode: string
  last_updated_at?: string | null
}

export interface HealthResponse {
  status: string
  db_articles: number
  db_channels: number
  db_dialect?: string
  ml_model_loaded: boolean
  rag_stats: RagStats
  llm_provider: string
}

export interface ChannelOut {
  id: number
  name: string
  slug: string
  region: string
  category: string
  rss_url: string
  homepage_url?: string | null
  reliability_tier: ReliabilityTier | string
  enabled: boolean
  last_scraped_at?: string | null
  last_error?: string | null
  article_count: number
}

export interface ChannelCreate {
  name: string
  region: string
  category: string
  rss_url: string
  homepage_url?: string
}

export interface ChannelUpdate {
  enabled?: boolean
  name?: string
  category?: string
}

export interface ScrapeResultOut {
  channels_scraped: number
  new_articles: number
  errors: string[]
}

export interface TermWeight {
  term: string
  weight: number
}

export interface MLResult {
  label: MLLabel | string
  credibility_score: number
  confidence: ConfidenceLevel | string
  model_name: string
  top_positive_terms: TermWeight[]
  top_negative_terms: TermWeight[]
}

export interface EvidenceItem {
  source_title: string
  source_name: string
  url?: string | null
  corpus_type: CorpusType | string
  published_at?: string | null
  snippet: string
  similarity_score: number
  known_label?: string | null
}

export interface KeyClaim {
  claim: string
  status: string
  citations: number[]
}

export interface VerificationReportOut {
  verdict: Verdict | string
  confidence: number
  summary: string
  key_claims: KeyClaim[]
  reasoning_points: string[]
  limitations: string[]
  provider_used: string
  ml_result?: MLResult | null
  evidence: EvidenceItem[]
}

export interface ArticleSummaryOut {
  id: number
  channel_id: number
  channel_name: string
  channel_slug?: string | null
  region?: string | null
  reliability_tier?: string | null
  title: string
  url: string
  summary?: string | null
  author?: string | null
  image_url?: string | null
  category?: string | null
  published_at?: string | null
  scraped_at?: string | null
  ml_label?: MLLabel | string | null
  ml_credibility_score?: number | null
  ml_confidence?: ConfidenceLevel | string | null
  verdict?: Verdict | string | null
  verdict_confidence?: number | null
  analyzed_at?: string | null
}

export interface ArticleDetailOut extends ArticleSummaryOut {
  full_text?: string | null
  ml_result?: MLResult | null
  analysis?: VerificationReportOut | null
  related_articles: ArticleSummaryOut[]
}

export interface PaginatedArticlesOut {
  items: ArticleSummaryOut[]
  total: number
  page: number
  page_size: number
  pages: number
}

export interface ArticleQueryParams {
  channel?: string
  region?: string
  verdict?: string
  q?: string
  sort?: string
  page?: number
  page_size?: number
}

export interface VerifyRequest {
  text?: string
  url?: string
}

export interface SplitMetrics {
  accuracy?: number
  precision?: number
  recall?: number
  binary_f1?: number
  f1?: number
  macro_f1?: number
  roc_auc?: number
  brier_score?: number
  [key: string]: number | undefined
}

export interface ModelBenchmark {
  name: string
  valid_metrics?: SplitMetrics
  test_metrics?: SplitMetrics
  confusion_matrix?: number[][]
  description?: string
  [key: string]: unknown
}

export interface DatasetSplitReport {
  raw_rows?: number
  before?: number
  after?: number
  cleaned_rows?: number
  final_rows?: number
  duplicates_removed?: number
  within_split_duplicates_removed?: number
  overlap_removed?: number
  cross_split_overlap_removed?: number
  nulls_dropped?: number
  nulls_or_invalid_dropped?: number
  merge_markers_found?: number
  label_distribution?: Record<string, number>
  [key: string]: unknown
}

export interface DatasetReport {
  train?: DatasetSplitReport
  valid?: DatasetSplitReport
  test?: DatasetSplitReport
  splits?: Record<string, DatasetSplitReport>
  total_before?: number
  total_after?: number
  overlap_removed?: Record<string, number> | number
  [key: string]: unknown
}

export interface ModelsResponse {
  active_model: string
  model_card?: Record<string, unknown> | null
  dataset_report?: DatasetReport | null
  benchmarks: ModelBenchmark[]
  metadata_benchmark?: Record<string, unknown> | null
  notes?: string | string[] | Record<string, unknown> | null
}
