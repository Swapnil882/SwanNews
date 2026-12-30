import { useState, type FormEvent } from 'react'
import { X, Rss, Loader2 } from 'lucide-react'
import type { ChannelCreate } from '../../types/api'

interface AddChannelModalProps {
  open: boolean
  onClose: () => void
  onSubmit: (payload: ChannelCreate) => Promise<void>
}

export function AddChannelModal({ open, onClose, onSubmit }: AddChannelModalProps) {
  const [name, setName] = useState('')
  const [region, setRegion] = useState('India')
  const [category, setCategory] = useState('General')
  const [rssUrl, setRssUrl] = useState('')
  const [homepageUrl, setHomepageUrl] = useState('')
  const [submitting, setSubmitting] = useState(false)
  const [error, setError] = useState<string | null>(null)

  if (!open) return null

  const resetAndClose = () => {
    setError(null)
    onClose()
  }

  const handleSubmit = async (e: FormEvent) => {
    e.preventDefault()
    setError(null)
    if (!name.trim() || !rssUrl.trim()) {
      setError('Channel name and RSS URL are required.')
      return
    }
    try {
      new URL(rssUrl.trim())
    } catch {
      setError('Please enter a valid http(s) RSS feed URL.')
      return
    }

    setSubmitting(true)
    try {
      await onSubmit({
        name: name.trim(),
        region: region.trim(),
        category: category.trim(),
        rss_url: rssUrl.trim(),
        homepage_url: homepageUrl.trim() || undefined,
      })
      setName('')
      setRssUrl('')
      setHomepageUrl('')
      setRegion('India')
      setCategory('General')
      onClose()
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Could not add channel.')
    } finally {
      setSubmitting(false)
    }
  }

  return (
    <div
      className="fixed inset-0 z-50 flex items-center justify-center bg-black/30 p-4 backdrop-blur-sm"
      role="dialog"
      aria-modal="true"
      aria-labelledby="add-channel-title"
      onClick={resetAndClose}
    >
      <div
        className="animate-fade-in-up w-full max-w-lg rounded-[26px] border border-black/[0.08] bg-white p-6 shadow-[0_24px_60px_rgba(0,0,0,0.16)] sm:p-7"
        onClick={(e) => e.stopPropagation()}
      >
        <div className="flex items-start justify-between gap-4">
          <div className="flex items-center gap-3">
            <div className="flex h-10 w-10 items-center justify-center rounded-[12px] bg-[#eef4ff] text-[#0071e3]">
              <Rss className="h-5 w-5" />
            </div>
            <div>
              <h2 id="add-channel-title" className="text-[19px] font-semibold text-[#1d1d1f]">
                Add Custom RSS Feed
              </h2>
              <p className="text-[12.5px] text-[#6e6e73]">
                Connect any public news or fact-checking RSS/Atom feed.
              </p>
            </div>
          </div>
          <button
            type="button"
            onClick={resetAndClose}
            className="rounded-full p-1.5 text-[#86868b] transition hover:bg-[#f5f5f7] hover:text-[#1d1d1f]"
            aria-label="Close modal"
          >
            <X className="h-4.5 w-4.5" />
          </button>
        </div>

        <form onSubmit={handleSubmit} className="mt-6 space-y-4">
          <div>
            <label className="mb-1.5 block text-[12.5px] font-medium text-[#515154]">
              Source Name
            </label>
            <input
              type="text"
              required
              value={name}
              onChange={(e) => setName(e.target.value)}
              placeholder="e.g. Mint Economy"
              className="w-full rounded-[14px] border border-black/[0.1] bg-[#f5f5f7]/60 px-3.5 py-2.5 text-[14px] text-[#1d1d1f] placeholder:text-[#86868b] focus:border-[#0071e3] focus:bg-white focus:ring-3 focus:ring-[#0071e3]/15 focus:outline-none"
            />
          </div>

          <div className="grid gap-4 sm:grid-cols-2">
            <div>
              <label className="mb-1.5 block text-[12.5px] font-medium text-[#515154]">
                Region
              </label>
              <select
                value={region}
                onChange={(e) => setRegion(e.target.value)}
                className="w-full rounded-[14px] border border-black/[0.1] bg-[#f5f5f7]/60 px-3.5 py-2.5 text-[14px] text-[#1d1d1f] focus:border-[#0071e3] focus:bg-white focus:ring-3 focus:ring-[#0071e3]/15 focus:outline-none"
              >
                <option value="India">India</option>
                <option value="Global">Global</option>
                <option value="US">US</option>
                <option value="Europe">Europe</option>
                <option value="Asia">Asia</option>
              </select>
            </div>
            <div>
              <label className="mb-1.5 block text-[12.5px] font-medium text-[#515154]">
                Category
              </label>
              <input
                type="text"
                value={category}
                onChange={(e) => setCategory(e.target.value)}
                placeholder="e.g. Fact-Check, Politics"
                className="w-full rounded-[14px] border border-black/[0.1] bg-[#f5f5f7]/60 px-3.5 py-2.5 text-[14px] text-[#1d1d1f] placeholder:text-[#86868b] focus:border-[#0071e3] focus:bg-white focus:ring-3 focus:ring-[#0071e3]/15 focus:outline-none"
              />
            </div>
          </div>

          <div>
            <label className="mb-1.5 block text-[12.5px] font-medium text-[#515154]">
              RSS / Atom Feed URL
            </label>
            <input
              type="url"
              required
              value={rssUrl}
              onChange={(e) => setRssUrl(e.target.value)}
              placeholder="https://example.com/rss.xml"
              className="w-full rounded-[14px] border border-black/[0.1] bg-[#f5f5f7]/60 px-3.5 py-2.5 text-[14px] text-[#1d1d1f] placeholder:text-[#86868b] focus:border-[#0071e3] focus:bg-white focus:ring-3 focus:ring-[#0071e3]/15 focus:outline-none"
            />
          </div>

          <div>
            <label className="mb-1.5 block text-[12.5px] font-medium text-[#515154]">
              Homepage URL <span className="text-[#86868b]">(optional)</span>
            </label>
            <input
              type="url"
              value={homepageUrl}
              onChange={(e) => setHomepageUrl(e.target.value)}
              placeholder="https://example.com"
              className="w-full rounded-[14px] border border-black/[0.1] bg-[#f5f5f7]/60 px-3.5 py-2.5 text-[14px] text-[#1d1d1f] placeholder:text-[#86868b] focus:border-[#0071e3] focus:bg-white focus:ring-3 focus:ring-[#0071e3]/15 focus:outline-none"
            />
          </div>

          {error && (
            <p className="rounded-[12px] bg-[#fdeceb] px-3.5 py-2.5 text-[13px] text-[#c4302b]">
              {error}
            </p>
          )}

          <div className="flex items-center justify-end gap-2.5 pt-2">
            <button
              type="button"
              onClick={resetAndClose}
              className="rounded-full px-4 py-2 text-[13.5px] font-medium text-[#515154] transition hover:bg-[#f5f5f7]"
            >
              Cancel
            </button>
            <button
              type="submit"
              disabled={submitting}
              className="inline-flex items-center gap-2 rounded-full bg-[#0071e3] px-5 py-2 text-[13.5px] font-medium text-white transition hover:bg-[#0077ed] disabled:opacity-60"
            >
              {submitting && <Loader2 className="h-4 w-4 animate-spin" />}
              Add Channel
            </button>
          </div>
        </form>
      </div>
    </div>
  )
}
