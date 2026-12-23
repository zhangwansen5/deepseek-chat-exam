import { Menu } from 'lucide-react'
import { modelShortLabel } from '../types'

interface Props {
  title: string
  model: string
  onOpenSidebar: () => void
}

export default function ChatHeader({ title, model, onOpenSidebar }: Props) {
  return (
    <header className="chat-header">
      <button
        type="button"
        className="icon-btn sidebar-toggle"
        onClick={onOpenSidebar}
        aria-label="打开侧边栏"
      >
        <Menu size={20} />
      </button>
      <h2 className="chat-title" title={title}>
        {title || '新对话'}
      </h2>
      <span className="header-model" title="当前模型">
        {modelShortLabel(model)}
      </span>
    </header>
  )
}
