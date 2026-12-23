import { memo, useRef, useState, type ComponentPropsWithoutRef, type ReactNode } from 'react'
import ReactMarkdown, { type Components } from 'react-markdown'
import remarkGfm from 'remark-gfm'
import rehypeHighlight from 'rehype-highlight'
import 'highlight.js/styles/github-dark.css'
import { Check, Copy } from 'lucide-react'
import { copyText } from '../lib/format'

interface Props {
  content: string
  streaming?: boolean
  className?: string
}

const remarkPlugins = [remarkGfm]
const rehypePlugins = [[rehypeHighlight, { detect: false, ignoreMissing: true }]] as never

function CodeBlock({
  language,
  raw,
  children,
}: {
  language: string
  raw: string
  children: ReactNode
}) {
  const [copyState, setCopyState] = useState<'idle' | 'copied' | 'failed'>('idle')
  const timer = useRef<number | null>(null)

  async function handleCopy() {
    const ok = await copyText(raw)
    setCopyState(ok ? 'copied' : 'failed')
    if (timer.current) window.clearTimeout(timer.current)
    timer.current = window.setTimeout(() => setCopyState('idle'), 1600)
  }

  return (
    <div className="code-block">
      <div className="code-header">
        <span>{language || 'text'}</span>
        <button type="button" className="copy-btn" onClick={() => void handleCopy()}>
          {copyState === 'copied' ? <Check size={13} /> : <Copy size={13} />}
          {copyState === 'copied' ? '已复制' : copyState === 'failed' ? '复制失败' : '复制代码'}
        </button>
      </div>
      <pre>
        <code className={language ? `hljs language-${language}` : 'hljs'}>{children}</code>
      </pre>
    </div>
  )
}

/** Flatten a React node tree (including rehype-highlight spans) back to plain text. */
function extractText(node: unknown): string {
  if (typeof node === 'string' || typeof node === 'number') return String(node)
  if (Array.isArray(node)) return node.map(extractText).join('')
  if (node && typeof node === 'object' && 'props' in node) {
    return extractText((node as { props?: { children?: unknown } }).props?.children)
  }
  return ''
}

const components: Components = {
  code({ className, children, ...rest }) {
    const match = /language-([\w+#.-]+)/.exec(className ?? '')
    const raw = extractText(children)
    if (match) {
      // Fenced code with a language: children already contain highlight.js spans.
      return (
        <CodeBlock language={match[1]} raw={raw.replace(/\n$/, '')}>
          {children}
        </CodeBlock>
      )
    }
    // react-markdown v10 no longer passes an `inline` prop: fenced code without a
    // language still contains newlines, inline code does not.
    if (raw.includes('\n')) {
      return (
        <CodeBlock language="" raw={raw.replace(/\n$/, '')}>
          {children}
        </CodeBlock>
      )
    }
    return (
      <code className="inline-code" {...rest}>
        {children}
      </code>
    )
  },
  pre({ children }) {
    // The code block chrome is rendered by the `code` component above.
    return <>{children}</>
  },
  a({ href, children, ...rest }) {
    return (
      <a href={href} target="_blank" rel="noopener noreferrer" {...rest}>
        {children}
      </a>
    )
  },
  table({ children, ...rest }: ComponentPropsWithoutRef<'table'>) {
    return (
      <div className="table-wrap">
        <table {...rest}>{children}</table>
      </div>
    )
  },
}

function MarkdownContent({ content, streaming = false, className = '' }: Props) {
  return (
    <div className={`markdown${className ? ` ${className}` : ''}`}>
      <ReactMarkdown remarkPlugins={remarkPlugins} rehypePlugins={rehypePlugins} components={components}>
        {content}
      </ReactMarkdown>
      {streaming && <span className="stream-cursor" aria-hidden="true" />}
    </div>
  )
}

export default memo(MarkdownContent)
