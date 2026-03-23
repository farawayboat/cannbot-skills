/**
 * UI State Atoms - UI 状态管理
 * 管理 diff、permission 等临时 UI 状态
 */

import { atom } from "jotai"
import { atomFamily } from "jotai-family"

// ============================================================
// Session Diff State
// ============================================================

/** 每会话的 diff 结果 */
export const sessionDiffFamily = atomFamily((_sessionId: string) => atom<any[]>([]))

/** 设置会话 diff */
export const setSessionDiffAtom = atom(
  null,
  (
    _get,
    set,
    args: {
      sessionId: string
      diffs: any[]
    }
  ) => {
    set(sessionDiffFamily(args.sessionId), args.diffs)
  }
)

/** 清除会话 diff */
export const clearSessionDiffAtom = atom(null, (_get, set, sessionId: string) => {
  set(sessionDiffFamily(sessionId), [])
})

// ============================================================
// Permission State
// ============================================================

export interface PermissionRequest {
  id: string
  sessionID: string
  tool?: {
    name: string
    callID: string
  }
  permission: {
    name: string
    value: string
  }
}

/** 每会话的权限请求列表 */
export const permissionsFamily = atomFamily((_sessionId: string) => atom<PermissionRequest[]>([]))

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
    const existing = get(permissionsFamily(args.sessionId))
    // 避免重复添加
    if (existing.some((p) => p.id === args.permission.id)) return
    set(permissionsFamily(args.sessionId), [...existing, args.permission])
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
    const existing = get(permissionsFamily(args.sessionId))
    set(
      permissionsFamily(args.sessionId),
      existing.filter((p) => p.id !== args.permissionId)
    )
  }
)

// ============================================================
// Question State
// ============================================================

export interface QuestionRequest {
  id: string
  sessionID: string
  questions: Array<{
    question: string
    options?: Array<{ label: string; description?: string }>
    multiple?: boolean
  }>
  tool?: {
    callID: string
  }
}

/** 每会话的问题请求列表 */
export const questionsFamily = atomFamily((_sessionId: string) => atom<QuestionRequest[]>([]))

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
    const existing = get(questionsFamily(args.sessionId))
    if (existing.some((q) => q.id === args.question.id)) return
    set(questionsFamily(args.sessionId), [...existing, args.question])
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
    const existing = get(questionsFamily(args.sessionId))
    set(
      questionsFamily(args.sessionId),
      existing.filter((q) => q.id !== args.requestId)
    )
  }
)
