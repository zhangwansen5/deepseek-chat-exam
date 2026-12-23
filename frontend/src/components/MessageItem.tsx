import { useState } from 'react'
import {
  Brain,
  Check,
  ChevronDown,
  CircleAlert,
  Copy,
  Globe,
  LoaderCircle,
  Search,
} from 'lucide-react'
import type { Source, ToolCall, ToolEvent, UiMessage } from '../types'
import { modelLabel } from '../types'
import { copyText, formatTime, hostnameOf } from '../lib/format'
import MarkdownContent from './MarkdownContent'

interface Props {
  message: UiMessage
  streaming: boolean
  /** Wall-clock seconds since the current turn started (for the live timer). */
  elapsedSeconds: number
}

function findRunningCall(calls: ToolCall[]): ToolCall | undefined {
  return [...calls].reverse().find((call) => call.status === 'running')
}

export default function MessageItem({ message, streaming, elapsedSeconds }: Props) {
  const [copyState, setCopyState] = useState<'idle' | 'copied' | 'failed'>('idle')
  // null = follow automatic behaviour (open while thinking, collapsed afterwards)
  const [manualOpen, setManualOpen] = useState<boolean | null>(null)

  const isAssistant = message.role === 'assistant'
  const reasoning = message.reasoning_content ?? ''
  const hasReasoning = reasoning.length > 0
  const content = message.content
  const isStreaming = streaming && message.status === 'streaming'
  const isThinking = isStreaming && !content && (hasReasoning || Boolean(message.thinking_enabled))

  if (!isAssistant) {
    return (
      <div className="msg-row user">
        <div className="msg-user-bubble">{message.content}</div>
      </div>
    )
  }

  async function handleCopy() {
    const ok = await copyText(content)
    setCopyState(ok ? 'copied' : 'failed')
    window.setTimeout(() => setCopyState('idle'), 1600)
  }

  // ---- reasoning block state
  const autoOpen = isThinking
  const reasoningOpen = manualOpen ?? autoOpen
  const thinkingTitle = isThinking
    ? hasReasoning
      ? `思考中… ${elapsedSeconds}s`
      : '准备思考…'
    : message.thinkingSeconds != null
      ? `已深度思考（用时 ${message.thinkingSeconds} 秒）`
      : '已深度思考'

  // ---- search panel state
  const toolCalls = message.toolCalls ?? []
  const sources: Source[] = message.sources ?? []
  const hasSearchUi = message.web_search_enabled && (isStreaming || toolCalls.length > 0 || sources.length > 0)
  const runningCall = findRunningCall(toolCalls)
  const searching = isStreaming && Boolean(runningCall)

  let searchTitle = ''
  if (searching && runningCall) {
    const queries = runningCall.action?.queries?.join('、')
    const url = runningCall.action?.url ?? runningCall.page?.url
    searchTitle =
      runningCall.type === 'deepseek_read_url'
        ? `正在阅读：${url ?? '网页'}`
        : `正在搜索：${queries ?? '网络资料'}`
  } else if (isStreaming && message.web_search_enabled && toolCalls.length === 0 && !hasReasoning && !content) {
    searchTitle = '正在准备联网搜索…'
  } else {
    searchTitle = `已完成联网搜索，共找到 ${sources.length} 个来源`
  }

  return (
    <div className="msg-row assistant">
      <div className="msg-avatar" aria-hidden="true">
        <span style={{ fontSize: 13, fontWeight: 700 }}>DS</span>
      </div>
      <div className="msg-assistant-body">
        <div className="msg-meta">
          <span>{modelLabel(message.model) || 'DeepSeek'}</span>
          {message.created_at && !message.clientTemp && (
            <span style={{ fontWeight: 400, color: 'var(--text-muted)', fontSize: 12 }}>
              {formatTime(message.created_at)}
            </span>
          )}
        </div>

        {hasReasoning && (
          <div className={`reasoning${isThinking ? ' active' : ''}`}>
            <button
              type="button"
              className="reasoning-header"
              onClick={() => setManualOpen(!reasoningOpen)}
              aria-expanded={reasoningOpen}
            >
              {isThinking ? <LoaderCircle size={15} className="spin" /> : <Brain size={15} />}
              <span className="reasoning-title">{thinkingTitle}</span>
              <ChevronDown size={16} className={`reasoning-chevron${reasoningOpen ? ' open' : ''}`} />
            </button>
            {reasoningOpen && (
              <div className="reasoning-body">
                <MarkdownContent content={reasoning} streaming={isThinking} />
              </div>
            )}
          </div>
        )}

        {hasSearchUi && (
          <div className="search-panel">
            <div className={`search-header${searching ? ' active' : ''}`}>
              {searching ? <LoaderCircle size={15} className="spin" /> : <Globe size={15} />}
              <span>{searchTitle}</span>
            </div>

            {toolCalls.length > 0 && (
              <div className="search-steps">
                {toolCalls.map((call, index) => {
                  const running = call.status === 'running'
                  const label =
                    call.type === 'deepseek_read_url'
                      ? `阅读 ${call.page?.title || call.page?.url || call.action?.url || '网页'}`
                      : `搜索 ${call.action?.queries?.join('、') || '网络资料'}`
                  return (
                    <div key={call.id ?? index} className={`search-step ${running ? 'running' : 'done'}`}>
                      {running ? <LoaderCircle size={13} className="spin" /> : <Check size={13} />}
                      <span>{label}</span>
                    </div>
                  )
                })}
              </div>
            )}

            {sources.length > 0 && (
              <div className="sources">
                {sources.map((source, index) => (
                  <a
                    key={source.url}
                    className="source-card"
                    href={source.url}
                    target="_blank"
                    rel="noopener noreferrer"
                    title={source.snippet ?? source.title ?? source.url}
                  >
                    <span className="source-site">
                      {source.site_icon ? (
                        <img
                          className="source-favicon"
                          src={source.site_icon}
                          alt=""
                          loading="lazy"
                          onError={(e) => {
                            e.currentTarget.style.display = 'none'
                          }}
                        />
                      ) : (
                        <Search size={12} />
                      )}
                      <span>{source.site_name || hostnameOf(source.url)}</span>
                      <span>· [{index + 1}]</span>
                    </span>
                    <span className="source-title">{source.title || source.url}</span>
                    {source.snippet && <span className="source-snippet">{source.snippet}</span>}
                  </a>
                ))}
              </div>
            )}
          </div>
        )}

        {content && <MarkdownContent content={content} streaming={isStreaming} />}

        {isStreaming && !content && !hasReasoning && !hasSearchUi && (
          <div className="typing-row">
            <span className="dots">
              <span />
              <span />
              <span />
            </span>
            正在生成回答…
          </div>
        )}

        {isStreaming && !content && hasReasoning && !hasSearchUi && (
          <div className="typing-row" style={{ marginTop: 4 }}>
            <span className="dots">
              <span />
              <span />
              <span />
            </span>
            正在组织回答…
          </div>
        )}

        {message.status === 'error' && message.error_message && (
          <div className="msg-error" role="alert">
            <CircleAlert size={16} />
            <span>{message.error_message}</span>
          </div>
        )}

        {message.status === 'stopped' && <div className="msg-stopped">已停止生成</div>}

        {!isStreaming && content && message.status !== 'error' && (
          <div className="msg-actions">
            <button type="button" className="msg-action-btn" onClick={() => void handleCopy()}>
              {copyState === 'copied' ? <Check size={14} /> : <Copy size={14} />}
              {copyState === 'copied' ? '已复制' : copyState === 'failed' ? '复制失败' : '复制'}
            </button>
          </div>
        )}
      </div>
    </div>
  )
}

export type { ToolEvent }
