import {
  createContext,
  useCallback,
  useContext,
  useEffect,
  useState,
  type ReactNode,
} from 'react'
import { api } from '../api/client'
import type { HealthResponse } from '../types/api'

interface HealthContextValue {
  health: HealthResponse | null
  online: boolean
  loading: boolean
  refresh: () => Promise<void>
}

const HealthContext = createContext<HealthContextValue>({
  health: null,
  online: false,
  loading: true,
  refresh: async () => {},
})

export function HealthProvider({ children }: { children: ReactNode }) {
  const [health, setHealth] = useState<HealthResponse | null>(null)
  const [online, setOnline] = useState(false)
  const [loading, setLoading] = useState(true)

  const refresh = useCallback(async () => {
    try {
      const data = await api.health()
      setHealth(data)
      setOnline(true)
    } catch {
      setOnline(false)
    } finally {
      setLoading(false)
    }
  }, [])

  useEffect(() => {
    void refresh()
    const timer = window.setInterval(() => {
      void refresh()
    }, 30000)
    return () => window.clearInterval(timer)
  }, [refresh])

  return (
    <HealthContext.Provider value={{ health, online, loading, refresh }}>
      {children}
    </HealthContext.Provider>
  )
}

export function useHealth() {
  return useContext(HealthContext)
}
