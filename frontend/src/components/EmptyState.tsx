import { BookOpen, Code2, Lightbulb, PenLine, Sparkles } from 'lucide-react'

interface Props {
  username: string
  onPick: (text: string) => void
}

const SUGGESTIONS = [
  {
    icon: Code2,
    title: '写一段代码',
    text: '用 Python 写一个快速排序，并解释时间复杂度',
    color: '#4D6BFE',
  },
  {
    icon: Lightbulb,
    title: '深度思考一个难题',
    text: '9.11 和 9.8 哪个大？请逐步说明理由',
    color: '#F59E0B',
  },
  {
    icon: BookOpen,
    title: '联网搜索最新资讯',
    text: 'DeepSeek V4 有哪些新特性？请结合最新资料总结',
    color: '#10B981',
  },
  {
    icon: PenLine,
    title: '润色一段文字',
    text: '帮我把下面这段话改写得更加简洁有力：我们本次项目的主要目标是……',
    color: '#8B5CF6',
  },
]

export default function EmptyState({ username, onPick }: Props) {
  return (
    <div className="empty-state">
      <div className="empty-logo">
        <Sparkles size={30} />
      </div>
      <h1 className="empty-title">你好，{username}</h1>
      <p className="empty-subtitle">我是 DeepSeek，很高兴见到你！我可以帮你写代码、查资料、深度思考各种问题。</p>
      <div className="suggestion-grid">
        {SUGGESTIONS.map((item) => {
          const Icon = item.icon
          return (
            <button
              key={item.title}
              type="button"
              className="suggestion-card"
              onClick={() => onPick(item.text)}
            >
              <span className="suggestion-icon" style={{ color: item.color, background: `${item.color}14` }}>
                <Icon size={18} />
              </span>
              <span className="suggestion-body">
                <strong>{item.title}</strong>
                <span>{item.text}</span>
              </span>
            </button>
          )
        })}
      </div>
    </div>
  )
}
