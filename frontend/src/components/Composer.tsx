import { useEffect, useRef, type KeyboardEvent } from 'react'
import { ArrowUp, Brain, ChevronDown, Globe, Square } from 'lucide-react'
import { MODEL_OPTIONS, type ChatSettings, type ModelId } from '../types'

interface Props {
  value: string
  onChange: (value: string) => void
  onSend: () => void
  onStop: () => void
  streaming: boolean
  settings: ChatSettings
  onSettingsChange: (patch: Partial<ChatSettings>) => void
  /** Increment to move focus into the textarea (e.g. after picking a suggestion). */
  focusKey?: number
}

const MAX_LENGTH = 8000

export default function Composer({
  value,
  onChange,
  onSend,
  onStop,
  streaming,
  settings,
  onSettingsChange,
  focusKey = 0,
}: Props) {
  const textareaRef = useRef<HTMLTextAreaElement>(null)

  useEffect(() => {
    if (focusKey <= 0) return
    const el = textareaRef.current
    if (!el) return
    el.focus()
    el.setSelectionRange(el.value.length, el.value.length)
  }, [focusKey])

  useEffect(() => {
    const el = textareaRef.current
    if (!el) return
    el.style.height = 'auto'
    el.style.height = `${Math.min(el.scrollHeight, 200)}px`
  }, [value])

  useEffect(() => {
    if (!streaming) textareaRef.current?.focus()
  }, [streaming])

  function handleKeyDown(event: KeyboardEvent<HTMLTextAreaElement>) {
    if (event.key === 'Enter' && !event.shiftKey && !event.nativeEvent.isComposing) {
      event.preventDefault()
      if (!streaming && value.trim()) onSend()
    }
  }

  const canSend = value.trim().length > 0 && value.length <= MAX_LENGTH && !streaming

  return (
    <div className="composer-wrap">
      <div className="composer">
        <textarea
          ref={textareaRef}
          className="composer-input"
          value={value}
          rows={1}
          maxLength={MAX_LENGTH}
          placeholder="给 DeepSeek 发送消息"
          onChange={(e) => onChange(e.target.value)}
          onKeyDown={handleKeyDown}
          disabled={streaming}
          aria-label="消息输入框"
        />

        <div className="composer-toolbar">
          <div className="composer-tools">
            <button
              type="button"
              className={`tool-toggle${settings.thinking ? ' active' : ''}`}
              aria-pressed={settings.thinking}
              onClick={() => onSettingsChange({ thinking: !settings.thinking })}
              title="开启后模型会先展示思考过程再作答"
            >
              <Brain size={16} />
              <span>深度思考</span>
            </button>

            <button
              type="button"
              className={`tool-toggle${settings.webSearch ? ' active' : ''}`}
              aria-pressed={settings.webSearch}
              onClick={() => onSettingsChange({ webSearch: !settings.webSearch })}
              title="开启后模型可联网搜索并给出参考来源"
            >
              <Globe size={16} />
              <span>联网搜索</span>
            </button>

            <div className="model-select" title="切换模型">
              <select
                value={settings.model}
                onChange={(e) => onSettingsChange({ model: e.target.value as ModelId })}
                aria-label="选择模型"
              >
                {MODEL_OPTIONS.map((option) => (
                  <option key={option.id} value={option.id}>
                    {option.label}
                  </option>
                ))}
              </select>
              <ChevronDown size={14} className="model-select-caret" />
            </div>
          </div>

          <div className="composer-send">
            {streaming ? (
              <button type="button" className="send-btn stop" onClick={onStop} title="停止生成" aria-label="停止生成">
                <Square size={14} fill="currentColor" />
              </button>
            ) : (
              <button
                type="button"
                className="send-btn"
                onClick={onSend}
                disabled={!canSend}
                title="发送（Enter）"
                aria-label="发送消息"
              >
                <ArrowUp size={18} strokeWidth={2.6} />
              </button>
            )}
          </div>
        </div>
      </div>
      <p className="composer-hint">内容由 AI 生成，请仔细甄别 · Enter 发送，Shift + Enter 换行</p>
    </div>
  )
}
