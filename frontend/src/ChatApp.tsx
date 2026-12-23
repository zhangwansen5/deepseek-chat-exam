import { useState } from 'react'
import { LoaderCircle } from 'lucide-react'
import type { ConversationSummary, User } from './types'
import { useChat } from './hooks/useChat'
import Sidebar from './components/Sidebar'
import ChatHeader from './components/ChatHeader'
import EmptyState from './components/EmptyState'
import Composer from './components/Composer'
import ConfirmDialog from './components/ConfirmDialog'

interface Props {
  user: User
  onLogout: () => void
}

export default function ChatApp({ user, onLogout }: Props) {
  const chat = useChat()
  const [sidebarOpen, setSidebarOpen] = useState(false)
  const [draft, setDraft] = useState('')
  const [deleteTarget, setDeleteTarget] = useState<ConversationSummary | null>(null)
  const [deleting, setDeleting] = useState(false)

  const title = chat.activeConversation?.title ?? '新对话'

  async function confirmDelete() {
    if (!deleteTarget) return
    setDeleting(true)
    try {
      await chat.removeConversation(deleteTarget.id)
      setDeleteTarget(null)
    } finally {
      setDeleting(false)
    }
  }

  function handleSelect(id: number) {
    setSidebarOpen(false)
    void chat.selectConversation(id)
  }

  function handleNew() {
    setSidebarOpen(false)
    void chat.newConversation()
  }

  return (
    <div className="app-shell">
      <aside className={`sidebar-wrap${sidebarOpen ? ' open' : ''}`}>
        <Sidebar
          conversations={chat.conversations}
          activeId={chat.activeId}
          loading={chat.loadingList}
          listError={chat.listError}
          disabled={false}
          user={user}
          onSelect={handleSelect}
          onNew={handleNew}
          onRename={chat.renameConversation}
          onDelete={(id) => {
            const target = chat.conversations.find((item) => item.id === id) ?? null
            setDeleteTarget(target)
          }}
          onLogout={onLogout}
        />
      </aside>

      {sidebarOpen && <div className="sidebar-overlay" onClick={() => setSidebarOpen(false)} />}

      <main className="main">
        <ChatHeader title={title} model={chat.settings.model} onOpenSidebar={() => setSidebarOpen(true)} />

        <section className="chat-body">
          {chat.loadingConversation ? (
            <div className="center-loading">
              <LoaderCircle size={22} className="spin" /> 加载会话中…
            </div>
          ) : chat.messages.length === 0 ? (
            <EmptyState username={user.username} onPick={(text) => setDraft(text)} />
          ) : (
            <div className="messages">
              {chat.messages.map((message) => (
                <div key={message.id} className={`msg-row ${message.role}`}>
                  <div className="msg-content">{message.content}</div>
                </div>
              ))}
            </div>
          )}
        </section>

        <Composer
          value={draft}
          onChange={setDraft}
          onSend={() => {
            if (!draft.trim()) return
            chat.showToast('流式对话将在下一任务中接入')
          }}
          onStop={() => undefined}
          streaming={false}
          settings={chat.settings}
          onSettingsChange={chat.updateSettings}
        />
      </main>

      <ConfirmDialog
        open={deleteTarget !== null}
        title="删除会话"
        message={`确定要删除「${deleteTarget?.title ?? ''}」吗？该会话中的所有消息将一并删除，且无法恢复。`}
        confirmText="删除"
        danger
        loading={deleting}
        onConfirm={() => void confirmDelete()}
        onCancel={() => setDeleteTarget(null)}
      />

      {chat.toast && (
        <div className="toast" role="status" key={chat.toast.id}>
          {chat.toast.message}
        </div>
      )}
    </div>
  )
}
