import { useState, type KeyboardEvent } from 'react'
import { Check, Edit3, MessageSquare, Plus, Trash2, X } from 'lucide-react'
import type { ConversationSummary, User } from '../types'
import { formatRelativeTime } from '../lib/format'

interface Props {
  conversations: ConversationSummary[]
  activeId: number | null
  loading: boolean
  listError: string
  disabled: boolean
  user: User
  onSelect: (id: number) => void
  onNew: () => void
  onRename: (id: number, title: string) => Promise<void>
  onDelete: (id: number) => void
  onLogout: () => void
}

export default function Sidebar({
  conversations,
  activeId,
  loading,
  listError,
  disabled,
  user,
  onSelect,
  onNew,
  onRename,
  onDelete,
  onLogout,
}: Props) {
  const [editingId, setEditingId] = useState<number | null>(null)
  const [draftTitle, setDraftTitle] = useState('')
  const [saving, setSaving] = useState(false)

  function startRename(conversation: ConversationSummary) {
    setEditingId(conversation.id)
    setDraftTitle(conversation.title)
  }

  async function submitRename(conversation: ConversationSummary) {
    if (saving) return
    const title = draftTitle.trim().replace(/\s+/g, ' ')
    if (!title || title === conversation.title) {
      setEditingId(null)
      return
    }
    if (title.length > 60) {
      setDraftTitle(title.slice(0, 60))
      return
    }
    setSaving(true)
    try {
      await onRename(conversation.id, title)
      setEditingId(null)
    } catch {
      // The error is already surfaced as a toast; keep the editor open for a retry.
    } finally {
      setSaving(false)
    }
  }

  function handleEditKeyDown(event: KeyboardEvent<HTMLInputElement>, conversation: ConversationSummary) {
    if (event.key === 'Enter') {
      event.preventDefault()
      void submitRename(conversation)
    } else if (event.key === 'Escape') {
      setEditingId(null)
    }
  }

  return (
    <div className="sidebar">
      <div className="sidebar-head">
        <div className="brand">
          <span className="brand-mark">
            <MessageSquare size={18} strokeWidth={2.4} />
          </span>
          <span className="brand-name">DeepSeek Chat</span>
        </div>
        <button
          type="button"
          className="btn-new-chat"
          onClick={onNew}
          disabled={disabled}
          title={disabled ? '请先停止当前回答' : '新建会话'}
        >
          <Plus size={16} />
          <span>新建会话</span>
        </button>
      </div>

      <div className="sidebar-section-title">历史会话</div>

      <div className="conversation-list">
        {loading && conversations.length === 0 && (
          <div className="sidebar-hint">
            <span className="spinner" /> 加载中…
          </div>
        )}
        {!loading && listError && <div className="sidebar-hint sidebar-error">{listError}</div>}
        {!loading && !listError && conversations.length === 0 && (
          <div className="sidebar-hint">暂无会话，点击「新建会话」开始聊天</div>
        )}

        {conversations.map((conversation) => {
          const active = conversation.id === activeId
          const editing = editingId === conversation.id
          return (
            <div key={conversation.id} className={`conversation-row${active ? ' active' : ''}`}>
              {editing ? (
                <div className="conversation-edit">
                  <input
                    autoFocus
                    value={draftTitle}
                    maxLength={60}
                    disabled={saving}
                    aria-label="会话标题"
                    onChange={(e) => setDraftTitle(e.target.value)}
                    onKeyDown={(e) => handleEditKeyDown(e, conversation)}
                  />
                  <button
                    type="button"
                    className="edit-btn confirm"
                    title="保存"
                    onClick={() => void submitRename(conversation)}
                    disabled={saving}
                  >
                    <Check size={15} />
                  </button>
                  <button
                    type="button"
                    className="edit-btn"
                    title="取消"
                    onClick={() => setEditingId(null)}
                    disabled={saving}
                  >
                    <X size={15} />
                  </button>
                </div>
              ) : (
                <>
                  <button
                    type="button"
                    className="conversation-item"
                    onClick={() => {
                      if (!disabled) onSelect(conversation.id)
                    }}
                    title={conversation.title}
                  >
                    <span className="conversation-title">{conversation.title}</span>
                    <span className="conversation-meta">
                      {formatRelativeTime(conversation.updated_at)}
                      {conversation.message_count > 0 && ` · ${conversation.message_count} 条`}
                    </span>
                  </button>
                  <div className="conversation-actions">
                    <button
                      type="button"
                      className="row-action"
                      title="重命名"
                      onClick={() => startRename(conversation)}
                      disabled={disabled}
                    >
                      <Edit3 size={15} />
                    </button>
                    <button
                      type="button"
                      className="row-action danger"
                      title="删除"
                      onClick={() => onDelete(conversation.id)}
                      disabled={disabled}
                    >
                      <Trash2 size={15} />
                    </button>
                  </div>
                </>
              )}
            </div>
          )
        })}
      </div>

      <div className="sidebar-foot">
        <div className="user-badge" title={user.username}>
          <span className="avatar">{user.username.slice(0, 1).toUpperCase()}</span>
          <span className="username">{user.username}</span>
        </div>
        <button type="button" className="btn-logout" onClick={onLogout} disabled={disabled}>
          退出登录
        </button>
      </div>
    </div>
  )
}
