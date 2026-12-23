import { useCallback, useState } from 'react'
import type { ChatSettings } from '../types'

const SETTINGS_KEY = 'ds_settings'

const DEFAULT_SETTINGS: ChatSettings = {
  model: 'deepseek-flash',
  thinking: false,
  webSearch: false,
}

function loadSettings(): ChatSettings {
  try {
    const raw = localStorage.getItem(SETTINGS_KEY)
    if (!raw) return DEFAULT_SETTINGS
    const parsed = JSON.parse(raw) as Partial<ChatSettings>
    return {
      model: parsed.model === 'deepseek-v4-pro' ? 'deepseek-v4-pro' : 'deepseek-flash',
      thinking: parsed.thinking === true,
      webSearch: parsed.webSearch === true,
    }
  } catch {
    return DEFAULT_SETTINGS
  }
}

export function useSettings() {
  const [settings, setSettings] = useState<ChatSettings>(loadSettings)

  const updateSettings = useCallback((patch: Partial<ChatSettings>) => {
    setSettings((prev) => {
      const next = { ...prev, ...patch }
      try {
        localStorage.setItem(SETTINGS_KEY, JSON.stringify(next))
      } catch {
        // storage may be unavailable (private mode); settings still work in memory
      }
      return next
    })
  }, [])

  return { settings, updateSettings }
}
