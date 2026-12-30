export const env = {
  appName: import.meta.env.VITE_APP_NAME?.trim() || 'SwanNews',
  apiBaseUrl: (import.meta.env.VITE_API_BASE_URL?.trim() || '/api/v1').replace(/\/+$/, ''),
} as const
