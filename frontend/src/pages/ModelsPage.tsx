import { useCallback, useEffect, useState } from 'react'
import {
  Activity,
  CheckCircle2,
  Cpu,
  Database,
  Layers,
  ShieldCheck,
  Sparkles,
} from 'lucide-react'
import { api } from '../api/client'
import type {
  DatasetSplitReport,
  ModelBenchmark,
  ModelsResponse,
  SplitMetrics,
} from '../types/api'
import {
  formatDbDialect,
  formatEmbeddingMode,
  formatNumber,
  formatPercent,
  formatProviderName,
  humanizeModelName,
} from '../lib/format'
import { MetricCard } from '../components/common/MetricCard'
import { ConfusionMatrix } from '../components/verification/ConfusionMatrix'
import { ErrorBanner } from '../components/common/ErrorBanner'
import { useHealth } from '../hooks/useHealth'
import { cn } from '../lib/cn'

function getF1(metrics?: SplitMetrics): number | undefined {
  if (!metrics) return undefined
  return metrics.macro_f1 ?? metrics.binary_f1 ?? metrics.f1
}

function getSplitRow(
  report: ModelsResponse['dataset_report'],
  splitKey: 'train' | 'valid' | 'test',
): DatasetSplitReport | undefined {
  if (!report) return undefined
  if (report[splitKey]) return report[splitKey]
  if (report.splits && report.splits[splitKey]) return report.splits[splitKey]
  return undefined
}

export function ModelsPage() {
  const { health } = useHealth()
  const [data, setData] = useState<ModelsResponse | null>(null)
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState<string | null>(null)
  const [selectedModel, setSelectedModel] = useState<string | null>(null)

  const loadModels = useCallback(async () => {
    setLoading(true)
    setError(null)
    try {
      const res = await api.getModels()
      setData(res)
      setSelectedModel(res.active_model)
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Unable to load model metrics.')
    } finally {
      setLoading(false)
    }
  }, [])

  useEffect(() => {
    void loadModels()
  }, [loadModels])

  if (loading) {
    return (
      <div className="mx-auto max-w-[1200px] px-4 pt-10 pb-8 sm:px-6 lg:px-8">
        <div className="skeleton h-10 w-64 rounded-2xl" />
        <div className="skeleton mt-3 h-5 w-96 max-w-full rounded-full" />
        <div className="mt-8 grid gap-5 sm:grid-cols-2 lg:grid-cols-4">
          {Array.from({ length: 4 }).map((_, i) => (
            <div key={i} className="skeleton h-32 rounded-[22px]" />
          ))}
        </div>
        <div className="skeleton mt-8 h-72 rounded-[24px]" />
      </div>
    )
  }

  if (error || !data) {
    return (
      <div className="mx-auto max-w-[1200px] px-4 pt-10 pb-8 sm:px-6 lg:px-8">
        <ErrorBanner
          title="Model telemetry unavailable"
          message={error || 'Metrics file could not be loaded.'}
          onRetry={loadModels}
        />
      </div>
    )
  }

  const benchmarks: ModelBenchmark[] = Array.isArray(data.benchmarks)
    ? data.benchmarks
    : []
  const activeBench =
    benchmarks.find((b) => b.name === data.active_model) ?? benchmarks[0]
  const inspectedBench =
    benchmarks.find((b) => b.name === selectedModel) ?? activeBench
  const activeTest = activeBench?.test_metrics

  const trainSplit = getSplitRow(data.dataset_report, 'train')
  const validSplit = getSplitRow(data.dataset_report, 'valid')
  const testSplit = getSplitRow(data.dataset_report, 'test')
  const datasetRows = [
    { key: 'train', label: 'train.csv', data: trainSplit },
    { key: 'valid', label: 'valid.csv', data: validSplit },
    { key: 'test', label: 'test.csv', data: testSplit },
  ].filter((r) => Boolean(r.data))

  const notesList = Array.isArray(data.notes)
    ? data.notes
    : typeof data.notes === 'string'
      ? [data.notes]
      : data.notes && typeof data.notes === 'object'
        ? Object.entries(data.notes).map(([k, v]) => `${k.replace(/_/g, ' ')}: ${String(v)}`)
        : []

  const metadataBenchmark = data.metadata_benchmark as
    | {
        name?: string
        test_metrics?: SplitMetrics
        valid_metrics?: SplitMetrics
        [key: string]: unknown
      }
    | null
    | undefined

  return (
    <div className="mx-auto max-w-[1200px] px-4 pt-10 pb-8 sm:px-6 lg:px-8">
      {/* Header */}
      <div>
        <p className="text-[12.5px] font-semibold text-[#0071e3]">System Spec Sheet</p>
        <h1 className="mt-1 text-[32px] leading-tight font-semibold tracking-[-0.03em] text-[#1d1d1f] sm:text-[42px]">
          Models &amp; Evaluation
        </h1>
        <p className="mt-2 max-w-2xl text-[15.5px] text-[#6e6e73]">
          Transparent benchmarks for the active text-only credibility classifier, dataset
          deduplication report, and RAG/LLM configuration.
        </p>
      </div>

      {/* Spec-sheet KPI cards */}
      <div className="mt-8 grid gap-5 sm:grid-cols-2 lg:grid-cols-4">
        <MetricCard
          label="Active Production Model"
          value={humanizeModelName(data.active_model)}
          subtext="Text-only TF-IDF (word + char)"
          icon={Cpu}
          accent="blue"
        />
        <MetricCard
          label="Test ROC-AUC"
          value={formatPercent(activeTest?.roc_auc)}
          subtext="Discrimination across held-out test split"
          icon={Activity}
          accent="green"
        />
        <MetricCard
          label="Test Macro F1"
          value={formatPercent(getF1(activeTest))}
          subtext={`Accuracy: ${formatPercent(activeTest?.accuracy)}`}
          icon={ShieldCheck}
        />
        <MetricCard
          label="RAG Evidence Chunks"
          value={health ? formatNumber(health.rag_stats.total_chunks) : '—'}
          subtext={
            health
              ? `${formatNumber(health.rag_stats.live_news_chunks)} live · ${formatNumber(health.rag_stats.liar_chunks)} archive`
              : 'Connect backend for live stats'
          }
          icon={Database}
        />
      </div>

      {/* Benchmark Comparison Table */}
      <section className="apple-card-lg mt-8 overflow-hidden">
        <div className="flex flex-wrap items-center justify-between gap-3 border-b border-black/[0.06] px-6 py-5">
          <div>
            <h2 className="text-[20px] font-semibold text-[#1d1d1f]">
              Model Benchmark Comparison
            </h2>
            <p className="mt-0.5 text-[13px] text-[#6e6e73]">
              Click any row to inspect its confusion matrix on the held-out test set.
            </p>
          </div>
          <span className="rounded-full bg-[#eef4ff] px-3 py-1 text-[11.5px] font-semibold text-[#0071e3]">
            Text-only · Zero train/serve skew
          </span>
        </div>

        <div className="overflow-x-auto">
          <table className="w-full min-w-[700px] border-collapse text-left">
            <thead>
              <tr className="border-b border-black/[0.05] bg-[#fbfbfd] text-[11.5px] font-semibold tracking-[0.02em] text-[#6e6e73] uppercase">
                <th className="px-6 py-3.5">Model</th>
                <th className="px-4 py-3.5 text-right">Valid F1</th>
                <th className="px-4 py-3.5 text-right">Test Acc</th>
                <th className="px-4 py-3.5 text-right">Precision</th>
                <th className="px-4 py-3.5 text-right">Recall</th>
                <th className="px-4 py-3.5 text-right">Macro F1</th>
                <th className="px-4 py-3.5 text-right">ROC-AUC</th>
                <th className="px-6 py-3.5 text-right">Brier</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-black/[0.05] text-[13.5px]">
              {benchmarks.map((bench) => {
                const isActive = bench.name === data.active_model
                const isSelected = bench.name === inspectedBench?.name
                const t = bench.test_metrics
                const v = bench.valid_metrics
                return (
                  <tr
                    key={bench.name}
                    onClick={() => setSelectedModel(bench.name)}
                    className={cn(
                      'cursor-pointer transition-colors',
                      isSelected ? 'bg-[#eef4ff]/60' : 'hover:bg-[#f5f5f7]/70',
                    )}
                  >
                    <td className="px-6 py-4 font-medium text-[#1d1d1f]">
                      <div className="flex items-center gap-2">
                        <span>{humanizeModelName(bench.name)}</span>
                        {isActive && (
                          <span className="inline-flex items-center gap-1 rounded-full bg-[#e8f5ee] px-2 py-0.5 text-[10.5px] font-semibold text-[#1d7a46]">
                            <CheckCircle2 className="h-3 w-3" />
                            Active
                          </span>
                        )}
                      </div>
                    </td>
                    <td className="tabular-nums px-4 py-4 text-right text-[#515154]">
                      {formatPercent(getF1(v))}
                    </td>
                    <td className="tabular-nums px-4 py-4 text-right text-[#515154]">
                      {formatPercent(t?.accuracy)}
                    </td>
                    <td className="tabular-nums px-4 py-4 text-right text-[#515154]">
                      {formatPercent(t?.precision)}
                    </td>
                    <td className="tabular-nums px-4 py-4 text-right text-[#515154]">
                      {formatPercent(t?.recall)}
                    </td>
                    <td className="tabular-nums px-4 py-4 text-right font-semibold text-[#1d1d1f]">
                      {formatPercent(getF1(t))}
                    </td>
                    <td className="tabular-nums px-4 py-4 text-right font-semibold text-[#0071e3]">
                      {formatPercent(t?.roc_auc)}
                    </td>
                    <td className="tabular-nums px-6 py-4 text-right text-[#6e6e73]">
                      {t?.brier_score !== undefined ? t.brier_score.toFixed(4) : '—'}
                    </td>
                  </tr>
                )
              })}
            </tbody>
          </table>
        </div>
      </section>

      {/* Confusion Matrix + Active RAG / LLM Config */}
      <div className="mt-8 grid gap-6 lg:grid-cols-12">
        <section className="apple-card p-6 sm:p-7 lg:col-span-7">
          <div className="mb-5 flex flex-wrap items-center justify-between gap-2">
            <div>
              <h2 className="text-[20px] font-semibold text-[#1d1d1f]">
                Confusion Matrix
              </h2>
              <p className="mt-0.5 text-[13px] text-[#6e6e73]">
                {inspectedBench
                  ? humanizeModelName(inspectedBench.name)
                  : 'Active Model'}{' '}
                on held-out test set
              </p>
            </div>
          </div>
          <ConfusionMatrix matrix={inspectedBench?.confusion_matrix ?? []} />
        </section>

        <section className="apple-card flex flex-col justify-between p-6 sm:p-7 lg:col-span-5">
          <div>
            <div className="flex items-center gap-2">
              <Sparkles className="h-4.5 w-4.5 text-[#0071e3]" />
              <h2 className="text-[20px] font-semibold text-[#1d1d1f]">
                RAG &amp; LLM Configuration
              </h2>
            </div>
            <p className="mt-1 text-[13px] text-[#6e6e73]">
              Active runtime retrieval and synthesis stack reported by FastAPI.
            </p>

            <dl className="mt-6 divide-y divide-black/[0.06] text-[13.5px]">
              <div className="flex items-center justify-between py-3">
                <dt className="text-[#6e6e73]">Database Engine</dt>
                <dd className="font-semibold text-[#1d1d1f]">
                  {health ? formatDbDialect(health.db_dialect) : '—'}
                </dd>
              </div>
              <div className="flex items-center justify-between py-3">
                <dt className="text-[#6e6e73]">LLM Provider</dt>
                <dd className="font-semibold text-[#1d1d1f]">
                  {health ? formatProviderName(health.llm_provider) : '—'}
                </dd>
              </div>
              <div className="flex items-center justify-between py-3">
                <dt className="text-[#6e6e73]">Embedding Mode</dt>
                <dd className="font-semibold text-[#1d1d1f]">
                  {health ? formatEmbeddingMode(health.rag_stats.embedding_mode) : '—'}
                </dd>
              </div>
              <div className="flex items-center justify-between py-3">
                <dt className="text-[#6e6e73]">LIAR Archive Chunks</dt>
                <dd className="tabular-nums font-medium text-[#1d1d1f]">
                  {health ? formatNumber(health.rag_stats.liar_chunks) : '—'}
                </dd>
              </div>
              <div className="flex items-center justify-between py-3">
                <dt className="text-[#6e6e73]">Live News Chunks</dt>
                <dd className="tabular-nums font-medium text-[#1d1d1f]">
                  {health ? formatNumber(health.rag_stats.live_news_chunks) : '—'}
                </dd>
              </div>
              <div className="flex items-center justify-between py-3">
                <dt className="text-[#6e6e73]">Configured Channels</dt>
                <dd className="tabular-nums font-medium text-[#1d1d1f]">
                  {health ? formatNumber(health.db_channels) : '—'}
                </dd>
              </div>
              <div className="flex items-center justify-between py-3">
                <dt className="text-[#6e6e73]">Indexed Articles</dt>
                <dd className="tabular-nums font-medium text-[#1d1d1f]">
                  {health ? formatNumber(health.db_articles) : '—'}
                </dd>
              </div>
            </dl>
          </div>

          {metadataBenchmark?.test_metrics && (
            <div className="mt-5 rounded-[16px] bg-[#f5f5f7] p-4 text-[12.5px] text-[#515154]">
              <p className="font-semibold text-[#1d1d1f]">
                Informational Metadata Benchmark (Non-Production)
              </p>
              <p className="mt-1 tabular-nums">
                With speaker/party metadata: ROC-AUC{' '}
                <strong>{formatPercent(metadataBenchmark.test_metrics.roc_auc)}</strong> ·
                F1 <strong>{formatPercent(getF1(metadataBenchmark.test_metrics))}</strong>
              </p>
            </div>
          )}
        </section>
      </div>

      {/* Dataset Integrity Summary */}
      {datasetRows.length > 0 && (
        <section className="apple-card-lg mt-8 overflow-hidden">
          <div className="flex items-center gap-2 border-b border-black/[0.06] px-6 py-5">
            <Layers className="h-4.5 w-4.5 text-[#515154]" />
            <div>
              <h2 className="text-[20px] font-semibold text-[#1d1d1f]">
                Dataset Integrity Summary
              </h2>
              <p className="text-[13px] text-[#6e6e73]">
                Before &amp; after deduplication, null removal, and cross-split overlap
                cleanup from the raw LIAR TSV files.
              </p>
            </div>
          </div>

          <div className="overflow-x-auto">
            <table className="w-full min-w-[600px] border-collapse text-left">
              <thead>
                <tr className="border-b border-black/[0.05] bg-[#fbfbfd] text-[11.5px] font-semibold tracking-[0.02em] text-[#6e6e73] uppercase">
                  <th className="px-6 py-3.5">Split</th>
                  <th className="px-4 py-3.5 text-right">Raw Rows</th>
                  <th className="px-4 py-3.5 text-right">Clean Rows</th>
                  <th className="px-4 py-3.5 text-right">Duplicates Removed</th>
                  <th className="px-4 py-3.5 text-right">Overlap Removed</th>
                  <th className="px-6 py-3.5 text-right">Nulls Dropped</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-black/[0.05] text-[13.5px]">
                {datasetRows.map(({ key, label, data: split }) => {
                  const before = split?.raw_rows ?? split?.before
                  const after = split?.final_rows ?? split?.cleaned_rows ?? split?.after
                  const dups =
                    split?.within_split_duplicates_removed ??
                    split?.duplicates_removed ??
                    0
                  const overlap =
                    split?.cross_split_overlap_removed ?? split?.overlap_removed ?? 0
                  const nulls =
                    split?.nulls_or_invalid_dropped ?? split?.nulls_dropped ?? 0
                  return (
                    <tr key={key} className="hover:bg-[#f5f5f7]/60">
                      <td className="px-6 py-4 font-mono text-[13px] font-medium text-[#1d1d1f]">
                        {label}
                      </td>
                      <td className="tabular-nums px-4 py-4 text-right text-[#6e6e73]">
                        {formatNumber(before)}
                      </td>
                      <td className="tabular-nums px-4 py-4 text-right font-semibold text-[#1d1d1f]">
                        {formatNumber(after)}
                      </td>
                      <td className="tabular-nums px-4 py-4 text-right text-[#515154]">
                        {formatNumber(dups)}
                      </td>
                      <td className="tabular-nums px-4 py-4 text-right text-[#515154]">
                        {formatNumber(overlap)}
                      </td>
                      <td className="tabular-nums px-6 py-4 text-right text-[#515154]">
                        {formatNumber(nulls)}
                      </td>
                    </tr>
                  )
                })}
              </tbody>
            </table>
          </div>
        </section>
      )}

      {/* Notes */}
      {notesList.length > 0 && (
        <section className="apple-card mt-8 p-6">
          <h3 className="text-[15px] font-semibold text-[#1d1d1f]">Methodology Notes</h3>
          <ul className="mt-3 space-y-2 text-[13.5px] leading-relaxed text-[#6e6e73]">
            {notesList.map((note, idx) => (
              <li key={idx} className="flex items-start gap-2.5">
                <span className="mt-2 h-1.5 w-1.5 shrink-0 rounded-full bg-[#86868b]" />
                <span>{note}</span>
              </li>
            ))}
          </ul>
        </section>
      )}
    </div>
  )
}
