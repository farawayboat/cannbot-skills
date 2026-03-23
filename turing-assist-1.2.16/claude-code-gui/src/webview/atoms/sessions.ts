/**
 * Sessions Atoms - 会话状态管理
 * 使用 Jotai 管理会话的状态
 * 参照 palot 的 atoms/sessions.ts
 */

import { atom } from "jotai"
import { atomFamily } from "jotai-family"
import { OpenCodeSessionStatus } from "../../shared/types/session"

// ============================================================
// Types
// ============================================================

/** 权限请求类型 */
export interface PermissionRequest {
  id: string
  sessionID: string
  requestID: string
  tool?: string
  path?: string
  command?: string
  message?: string
  suggestions?: Array<{ type: string; description: string }>
}

/** 问题请求类型 */
export interface QuestionRequest {
  id: string
  sessionID: string
  requestID: string
  toolCallId?: string
  questions?: Array<{ question: string; default?: string }>
}

export interface SessionInfo {
  sessionId: string
  status: OpenCodeSessionStatus
  directory?: string
  projectName?: string
  createdAt: number
  updatedAt: number
  error?: { name: string; data?: unknown }
  /** 待处理的权限请求 */
  permissions?: PermissionRequest[]
  /** 待处理的问题请求 */
  questions?: QuestionRequest[]
}

export interface SessionStatus {
  type: "idle" | "running" | "waiting" | "busy" | "error" | "retry"
  message?: string
}

// ============================================================
// Session State Atoms
// ============================================================

/** 当前会话 ID */
export const currentSessionIdAtom = atom<string | null>(null)

/** 所有会话信息 */
export const sessionsAtom = atom<Map<string, SessionInfo>>(new Map())

/** 会话状态（运行/空闲/重试） */
export const sessionStatusFamily = atomFamily((_sessionId: string) =>
  atom<SessionStatus>({ type: "idle" })
)

/** 每会话的 diff 结果 */
export const sessionDiffFamily = atomFamily((_sessionId: string) =>
  atom<any[]>([])
)

// ============================================================
// Action Atoms
// ============================================================

/** 设置当前会话 ID */
export const setCurrentSessionIdAtom = atom(null, (_get, set, sessionId: string | null) => {
  set(currentSessionIdAtom, sessionId)
})

/** Upsert 会话 */
export const upsertSessionAtom = atom(null, (get, set, session: SessionInfo) => {
  const existing = get(sessionsAtom)
  const updated = new Map(existing)
  updated.set(session.sessionId, {
    ...session,
    updatedAt: Date.now(),
  })
  set(sessionsAtom, updated)
})

/** 更新会话状态 */
export const setSessionStatusAtom = atom(
  null,
  (
    get,
    set,
    args: {
      sessionId: string
      status: SessionStatus
    }
  ) => {
    set(sessionStatusFamily(args.sessionId), args.status)

    // 同时更新会话信息中的状态
    const sessions = get(sessionsAtom)
    const session = sessions.get(args.sessionId)
    if (session) {
      const statusMap: Record<string, OpenCodeSessionStatus> = {
        idle: OpenCodeSessionStatus.IDLE,
        running: OpenCodeSessionStatus.RUNNING,
        waiting: OpenCodeSessionStatus.WAITING,
        busy: OpenCodeSessionStatus.RUNNING,
        error: OpenCodeSessionStatus.ERROR,
        retry: OpenCodeSessionStatus.ERROR,
      }
      const updated = new Map(sessions)
      updated.set(args.sessionId, {
        ...session,
        status: statusMap[args.status.type] || OpenCodeSessionStatus.IDLE,
        updatedAt: Date.now(),
      })
      set(sessionsAtom, updated)
    }
  }
)

/** 设置会话错误 */
export const setSessionErrorAtom = atom(
  null,
  (
    get,
    set,
    args: {
      sessionId: string
      error?: { name: string; data?: unknown }
    }
  ) => {
    const sessions = get(sessionsAtom)
    const session = sessions.get(args.sessionId)
    if (session) {
      const updated = new Map(sessions)
      updated.set(args.sessionId, {
        ...session,
        error: args.error,
        updatedAt: Date.now(),
      })
      set(sessionsAtom, updated)
    }
  }
)

/** 移除会话 */
export const removeSessionAtom = atom(null, (get, set, sessionId: string) => {
  const existing = get(sessionsAtom)
  const updated = new Map(existing)
  updated.delete(sessionId)
  set(sessionsAtom, updated)
})

/** 设置会话 diff */
export const setSessionDiffAtom = atom(
  null,
  (get, set, args: { sessionId: string; diffs: any[] }) => {
    set(sessionDiffFamily(args.sessionId), args.diffs)
  }
)

/** 批量设置会话列表 */
export const setSessionsAtom = atom(
  null,
  (get, set, sessions: SessionInfo[]) => {
    const existing = get(sessionsAtom)
    const updated = new Map(existing)
    for (const session of sessions) {
      const existingSession = updated.get(session.sessionId)
      if (existingSession) {
        // 更新现有会话，保留本地状态（包括权限和问题请求）
        updated.set(session.sessionId, {
          ...existingSession,
          ...session,
          permissions: existingSession.permissions || [],
          questions: existingSession.questions || [],
          updatedAt: Date.now(),
        })
      } else {
        updated.set(session.sessionId, {
          ...session,
          permissions: [],
          questions: [],
          createdAt: session.createdAt || Date.now(),
          updatedAt: Date.now(),
        })
      }
    }
    set(sessionsAtom, updated)
  }
)

// ============================================================
// Permission Atoms - 权限请求管理
// ============================================================

/** 添加权限请求 */
export const addPermissionAtom = atom(
  null,
  (
    get,
    set,
    args: {
      sessionId: string
      permission: PermissionRequest
    }
  ) => {
    const sessions = get(sessionsAtom)
    const session = sessions.get(args.sessionId)
    if (!session) return

    const updated = new Map(sessions)
    const existingPermissions = session.permissions || []

    // 避免重复添加
    if (existingPermissions.some((p) => p.id === args.permission.id)) return

    updated.set(args.sessionId, {
      ...session,
      permissions: [...existingPermissions, args.permission],
      updatedAt: Date.now(),
    })
    set(sessionsAtom, updated)
  }
)

/** 移除权限请求 */
export const removePermissionAtom = atom(
  null,
  (
    get,
    set,
    args: {
      sessionId: string
      permissionId: string
    }
  ) => {
    const sessions = get(sessionsAtom)
    const session = sessions.get(args.sessionId)
    if (!session) return

    const updated = new Map(sessions)
    updated.set(args.sessionId, {
      ...session,
      permissions: (session.permissions || []).filter((p) => p.id !== args.permissionId),
      updatedAt: Date.now(),
    })
    set(sessionsAtom, updated)
  }
)

// ============================================================
// Question Atoms - 问题请求管理
// ============================================================

/** 添加问题请求 */
export const addQuestionAtom = atom(
  null,
  (
    get,
    set,
    args: {
      sessionId: string
      question: QuestionRequest
    }
  ) => {
    const sessions = get(sessionsAtom)
    const session = sessions.get(args.sessionId)
    if (!session) return

    const updated = new Map(sessions)
    const existingQuestions = session.questions || []

    // 避免重复添加
    if (existingQuestions.some((q) => q.id === args.question.id)) return

    updated.set(args.sessionId, {
      ...session,
      questions: [...existingQuestions, args.question],
      updatedAt: Date.now(),
    })
    set(sessionsAtom, updated)
  }
)

/** 移除问题请求 */
export const removeQuestionAtom = atom(
  null,
  (
    get,
    set,
    args: {
      sessionId: string
      requestId: string
    }
  ) => {
    const sessions = get(sessionsAtom)
    const session = sessions.get(args.sessionId)
    if (!session) return

    const updated = new Map(sessions)
    updated.set(args.sessionId, {
      ...session,
      questions: (session.questions || []).filter((q) => q.id !== args.requestId),
      updatedAt: Date.now(),
    })
    set(sessionsAtom, updated)
  }
)
