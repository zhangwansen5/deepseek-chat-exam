import { useState, type FormEvent } from 'react'
import { Eye, EyeOff, LoaderCircle, Lock, MessageSquareText, User as UserIcon } from 'lucide-react'
import { login, register } from '../api/auth'
import { ApiError } from '../api/http'
import type { User } from '../types'

type Mode = 'login' | 'register'

interface Props {
  onAuthenticated: (token: string, user: User) => void
}

export default function AuthPage({ onAuthenticated }: Props) {
  const [mode, setMode] = useState<Mode>('login')
  const [username, setUsername] = useState('')
  const [password, setPassword] = useState('')
  const [confirm, setConfirm] = useState('')
  const [showPassword, setShowPassword] = useState(false)
  const [error, setError] = useState('')
  const [submitting, setSubmitting] = useState(false)

  const isRegister = mode === 'register'

  function switchMode(next: Mode) {
    if (next === mode) return
    setMode(next)
    setError('')
    setConfirm('')
  }

  function validate(): string {
    const name = username.trim()
    if (name.length < 2 || name.length > 32) return '用户名长度需为 2-32 位'
    if (!/^[A-Za-z0-9_\u4e00-\u9fa5]+$/.test(name)) return '用户名只能包含字母、数字、下划线或中文'
    if (password.length < 6) return '密码长度至少为 6 位'
    if (password.length > 64) return '密码长度不能超过 64 位'
    if (isRegister && password !== confirm) return '两次输入的密码不一致'
    return ''
  }

  async function handleSubmit(event: FormEvent) {
    event.preventDefault()
    if (submitting) return
    const message = validate()
    if (message) {
      setError(message)
      return
    }
    setError('')
    setSubmitting(true)
    try {
      const name = username.trim()
      const data = isRegister ? await register(name, password) : await login(name, password)
      onAuthenticated(data.access_token, data.user)
    } catch (err) {
      setError(err instanceof ApiError ? err.message : '操作失败，请稍后重试')
    } finally {
      setSubmitting(false)
    }
  }

  return (
    <div className="auth-page">
      <div className="auth-card">
        <div className="auth-brand">
          <span className="brand-mark brand-mark-lg">
            <MessageSquareText size={26} strokeWidth={2.2} />
          </span>
          <h1>DeepSeek Chat</h1>
          <p>流式对话 · 深度思考 · 联网搜索</p>
        </div>

        <div className="auth-tabs" role="tablist">
          <button
            type="button"
            role="tab"
            aria-selected={!isRegister}
            className={!isRegister ? 'auth-tab active' : 'auth-tab'}
            onClick={() => switchMode('login')}
          >
            登录
          </button>
          <button
            type="button"
            role="tab"
            aria-selected={isRegister}
            className={isRegister ? 'auth-tab active' : 'auth-tab'}
            onClick={() => switchMode('register')}
          >
            注册
          </button>
        </div>

        <form className="auth-form" onSubmit={handleSubmit} noValidate>
          <label className="field">
            <span className="field-label">用户名</span>
            <div className="field-input">
              <UserIcon size={16} />
              <input
                type="text"
                value={username}
                onChange={(e) => setUsername(e.target.value)}
                placeholder="2-32 位字母、数字、下划线或中文"
                autoComplete="username"
                autoFocus
                disabled={submitting}
              />
            </div>
          </label>

          <label className="field">
            <span className="field-label">密码</span>
            <div className="field-input">
              <Lock size={16} />
              <input
                type={showPassword ? 'text' : 'password'}
                value={password}
                onChange={(e) => setPassword(e.target.value)}
                placeholder="至少 6 位"
                autoComplete={isRegister ? 'new-password' : 'current-password'}
                disabled={submitting}
              />
              <button
                type="button"
                className="field-eye"
                onClick={() => setShowPassword((v) => !v)}
                aria-label={showPassword ? '隐藏密码' : '显示密码'}
                tabIndex={-1}
              >
                {showPassword ? <EyeOff size={16} /> : <Eye size={16} />}
              </button>
            </div>
          </label>

          {isRegister && (
            <label className="field">
              <span className="field-label">确认密码</span>
              <div className="field-input">
                <Lock size={16} />
                <input
                  type={showPassword ? 'text' : 'password'}
                  value={confirm}
                  onChange={(e) => setConfirm(e.target.value)}
                  placeholder="再次输入密码"
                  autoComplete="new-password"
                  disabled={submitting}
                />
              </div>
            </label>
          )}

          {error && (
            <div className="auth-error" role="alert">
              {error}
            </div>
          )}

          <button type="submit" className="btn-primary auth-submit" disabled={submitting}>
            {submitting ? (
              <>
                <LoaderCircle size={16} className="spin" />
                {isRegister ? '注册中…' : '登录中…'}
              </>
            ) : isRegister ? (
              '注册并登录'
            ) : (
              '登录'
            )}
          </button>
        </form>

        <p className="auth-switch">
          {isRegister ? '已有账号？' : '还没有账号？'}
          <button type="button" onClick={() => switchMode(isRegister ? 'login' : 'register')}>
            {isRegister ? '去登录' : '立即注册'}
          </button>
        </p>
      </div>
      <p className="auth-footer">使用 DeepSeek 模型驱动 · 对话内容由 AI 生成</p>
    </div>
  )
}
