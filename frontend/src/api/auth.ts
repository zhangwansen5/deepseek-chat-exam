import type { User } from '../types'
import { apiFetch } from './http'

export interface AuthResponse {
  access_token: string
  token_type: string
  user: User
}

export function register(username: string, password: string): Promise<AuthResponse> {
  return apiFetch<AuthResponse>('/api/auth/register', {
    method: 'POST',
    body: { username, password },
    skipAuthRedirect: true,
  })
}

export function login(username: string, password: string): Promise<AuthResponse> {
  return apiFetch<AuthResponse>('/api/auth/login', {
    method: 'POST',
    body: { username, password },
    skipAuthRedirect: true,
  })
}

export function fetchMe(): Promise<User> {
  return apiFetch<User>('/api/auth/me')
}
