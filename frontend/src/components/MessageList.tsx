import { useEffect, useRef } from 'react'
import { ArrowDown } from 'lucide-react'
import type { UiMessage } from '../types'
import MessageItem from './MessageItem'
import EmptyState from './EmptyState'
import { useState } from 'react'

interface Props {
  messages: UiMessage[]
  streaming: boolean
  elapsedSeconds: number
  username: string
  onPick: (text: string) => void
}

export default function MessageList({ messages, streaming, elapsedSeconds, username, onPick }: Props) {
  const scrollRef = useRef<HTMLDivElement>(null)
  const stickToBottom = useRef(true)
  const [showJump, setShowJump] = useState(false)

  function handleScroll() {
    const el = scrollRef.current
    if (!el) return
    const distance = el.scrollHeight - el.scrollTop - el.clientHeight
    stickToBottom.current = distance < 80
    setShowJump(distance >= 120)
  }

  useEffect(() => {
    const el = scrollRef.current
    if (!el || !stickToBottom.current) return
    el.scrollTop = el.scrollHeight
  }, [messages, elapsedSeconds])

  function jumpToBottom() {
    const el = scrollRef.current
    if (!el) return
    stickToBottom.current = true
    el.scrollTo({ top: el.scrollHeight, behavior: 'smooth' })
  }

  if (messages.length === 0) {
    return (
      <div className="chat-body" ref={scrollRef}>
        <EmptyState username={username} onPick={onPick} />
      </div>
    )
  }

  return (
    <div className="chat-body" ref={scrollRef} onScroll={handleScroll}>
      <div className="messages">
        {messages.map((message) => (
          <MessageItem
            key={message.id}
            message={message}
            streaming={streaming}
            elapsedSeconds={elapsedSeconds}
          />
        ))}
      </div>
      {showJump && (
        <button type="button" className="jump-bottom" onClick={jumpToBottom} aria-label="回到底部">
          <ArrowDown size={18} />
        </button>
      )}
    </div>
  )
}
