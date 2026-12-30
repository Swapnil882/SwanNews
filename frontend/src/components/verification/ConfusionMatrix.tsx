interface ConfusionMatrixProps {
  matrix: number[][]
  labels?: [string, string]
}

export function ConfusionMatrix({
  matrix,
  labels = ['Misleading', 'Credible'],
}: ConfusionMatrixProps) {
  if (
    !Array.isArray(matrix) ||
    matrix.length < 2 ||
    !Array.isArray(matrix[0]) ||
    matrix[0].length < 2 ||
    !Array.isArray(matrix[1]) ||
    matrix[1].length < 2
  ) {
    return (
      <div className="rounded-[18px] bg-[#f5f5f7] p-6 text-center text-[13px] text-[#86868b]">
        Confusion matrix unavailable for this model.
      </div>
    )
  }

  const tn = Number(matrix[0][0]) || 0
  const fp = Number(matrix[0][1]) || 0
  const fn = Number(matrix[1][0]) || 0
  const tp = Number(matrix[1][1]) || 0
  const total = Math.max(1, tn + fp + fn + tp)
  const maxVal = Math.max(1, tn, fp, fn, tp)

  const cells = [
    { row: 0, col: 0, val: tn, tag: 'True Negative', correct: true },
    { row: 0, col: 1, val: fp, tag: 'False Positive', correct: false },
    { row: 1, col: 0, val: fn, tag: 'False Negative', correct: false },
    { row: 1, col: 1, val: tp, tag: 'True Positive', correct: true },
  ]

  return (
    <div className="space-y-3">
      <div className="pl-20 text-center text-[11px] font-semibold tracking-[0.06em] text-[#86868b] uppercase">
        Predicted Label
      </div>
      <div className="grid grid-cols-[5rem_1fr_1fr] gap-2.5">
        <div />
        <div className="text-center text-[12px] font-medium text-[#515154]">
          {labels[0]}
        </div>
        <div className="text-center text-[12px] font-medium text-[#515154]">
          {labels[1]}
        </div>

        {[0, 1].map((rowIdx) => (
          <div key={rowIdx} className="contents">
            <div className="flex flex-col items-end justify-center pr-2 text-right">
              {rowIdx === 0 && (
                <span className="text-[10px] font-semibold tracking-[0.05em] text-[#86868b] uppercase">
                  Actual
                </span>
              )}
              <span className="text-[12px] font-medium text-[#515154]">
                {labels[rowIdx]}
              </span>
            </div>
            {[0, 1].map((colIdx) => {
              const cell = cells.find((c) => c.row === rowIdx && c.col === colIdx)!
              const intensity = 0.12 + (cell.val / maxVal) * 0.72
              const isDark = cell.correct && intensity > 0.52
              return (
                <div
                  key={`${rowIdx}-${colIdx}`}
                  className="flex flex-col items-center justify-center rounded-[18px] border border-black/[0.05] px-4 py-6 transition-transform hover:scale-[1.01]"
                  style={{
                    backgroundColor: cell.correct
                      ? `rgba(0, 113, 227, ${intensity})`
                      : `rgba(196, 48, 43, ${Math.min(0.42, 0.06 + (cell.val / maxVal) * 0.36)})`,
                    color: isDark ? '#ffffff' : '#1d1d1f',
                  }}
                >
                  <span className="tabular-nums text-[28px] leading-none font-semibold">
                    {cell.val.toLocaleString('en-IN')}
                  </span>
                  <span
                    className="mt-1.5 tabular-nums text-[12px] font-medium"
                    style={{ opacity: isDark ? 0.9 : 0.72 }}
                  >
                    {((cell.val / total) * 100).toFixed(1)}%
                  </span>
                  <span
                    className="mt-1 text-[10.5px] font-medium"
                    style={{ opacity: isDark ? 0.8 : 0.6 }}
                  >
                    {cell.tag}
                  </span>
                </div>
              )
            })}
          </div>
        ))}
      </div>
    </div>
  )
}
