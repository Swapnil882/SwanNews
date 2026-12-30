import { BrowserRouter, Navigate, Route, Routes } from 'react-router-dom'
import { Layout } from './components/layout/Layout'
import { ToastProvider } from './components/common/Toast'
import { HealthProvider } from './hooks/useHealth'
import { HomePage } from './pages/HomePage'
import { LiveFeedPage } from './pages/LiveFeedPage'
import { VerifyPage } from './pages/VerifyPage'
import { ArticleDetailPage } from './pages/ArticleDetailPage'
import { ChannelsPage } from './pages/ChannelsPage'
import { ModelsPage } from './pages/ModelsPage'

export function App() {
  return (
    <BrowserRouter>
      <HealthProvider>
        <ToastProvider>
          <Layout>
            <Routes>
              <Route path="/" element={<HomePage />} />
              <Route path="/feed" element={<LiveFeedPage />} />
              <Route path="/verify" element={<VerifyPage />} />
              <Route path="/articles/:id" element={<ArticleDetailPage />} />
              <Route path="/channels" element={<ChannelsPage />} />
              <Route path="/models" element={<ModelsPage />} />
              <Route path="*" element={<Navigate to="/" replace />} />
            </Routes>
          </Layout>
        </ToastProvider>
      </HealthProvider>
    </BrowserRouter>
  )
}

export default App
