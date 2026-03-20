/**
 * Messages Atoms - 消息状态管理
 * 使用 Jotai 管理消息的状态
 * 参照 palot 的 atoms/messages.ts
 */

import { atom } from "jotai"
import { atomFamily } from "jotai-family"
import type { OpenCodeMessage } from "../../shared/types/session"
import { partsFamily } from "./parts"

// ============================================================
// Types
// ============================================================

type Message = OpenCodeMessage & {
  sessionID: string
}

// ============================================================
// Constants
// ============================================================

const MAX_MESSAGES_PER_SESSION = 200

// ============================================================
// Helpers
// ============================================================

/**
 * 二分查找
 * 返回 { found, index }
 */
function binarySearch<T>(
  arr: T[],
  target: string,
  key: (item: T) => string
): { found: boolean; index: number } {
  let lo = 0
  let hi = arr.length
  while (lo < hi) {
    const mid = (lo + hi) >>> 1
    const cmp = key(arr[mid]).localeCompare(target)
    if (cmp < 0) lo = mid + 1
    else if (cmp > 0) hi = mid
    else return { found: true, index: mid }
  }
  return { found: false, index: lo }
}

// ============================================================
// Per-session message list (sorted by id)
// ============================================================

export const messagesFamily = atomFamily((_sessionId: string) => atom<Message[]>([]))

// ============================================================
// Action atoms
// ============================================================

/**
 * 设置会话的消息（初始获取 + 与现有 SSE 数据合并）
 */
export const setMessagesAtom = atom(
  null,
  (
    get,
    set,
    args: {
      sessionId: string
      messages: Message[]
      parts: Record<string, any[]>
    }
  ) => {
    const existing = get(messagesFamily(args.sessionId))

    // 快速路径：无现有消息 - 直接设置所有内容
    if (!existing || existing.length === 0) {
      set(messagesFamily(args.sessionId), args.messages)
      for (const [messageId, msgParts] of Object.entries(args.parts)) {
        set(partsFamily(messageId), msgParts)
      }
      return
    }

    // 合并：构建合并的排序数组
    // 对于同时存在于获取数据和 SSE 累积存储中的消息，优先使用 SSE 版本（它可能更新）
    const existingIds = new Set(existing.map((m) => m.id))
    const merged = existing.slice()
    for (const msg of args.messages) {
      if (!existingIds.has(msg.id)) {
        const result = binarySearch(merged, msg.id, (m) => m.id)
        merged.splice(result.index, 0, msg)
      }
    }

    // 合并 parts：获取的 parts 填补空白，SSE parts 优先
    for (const [messageId, fetchedParts] of Object.entries(args.parts)) {
      const existingParts = get(partsFamily(messageId))
      if (!existingParts || existingParts.length === 0) {
        // 该消息尚无 SSE parts - 使用获取的
        set(partsFamily(messageId), fetchedParts)
      }
      // 否则保留 SSE 累积的 parts（更近期的）
    }

    set(messagesFamily(args.sessionId), merged)
  }
)

/**
 * Upsert 单个消息
 */
export const upsertMessageAtom = atom(null, (get, set, message: Message) => {
  const sessionId = message.sessionID
  let existing = get(messagesFamily(sessionId))

  // 当真实用户消息到达时，移除最旧的乐观占位符
  if (message.role === "user" && !message.id.startsWith("optimistic-")) {
    const optimisticIndex = existing.findIndex(
      (m) => m.id.startsWith("optimistic-") && m.role === "user"
    )
    if (optimisticIndex !== -1) {
      const optimisticId = existing[optimisticIndex].id
      // 清除乐观消息的 parts
      set(partsFamily(optimisticId), [])
      existing = existing.filter((_, i) => i !== optimisticIndex)
    }
  }

  const result = binarySearch(existing, message.id, (m) => m.id)

  if (result.found) {
    // 如果引用相等则跳过（无变化）
    if (existing[result.index] === message) return

    const updated = existing.slice()
    updated[result.index] = message
    // 限制为 MAX_MESSAGES_PER_SESSION
    if (updated.length > MAX_MESSAGES_PER_SESSION) {
      const removed = updated.shift()!
      set(partsFamily(removed.id), [])
    }
    set(messagesFamily(sessionId), updated)
    return
  }

  const updated = existing.slice()
  updated.splice(result.index, 0, message)
  // 限制为 MAX_MESSAGES_PER_SESSION
  if (updated.length > MAX_MESSAGES_PER_SESSION) {
    const removed = updated.shift()!
    set(partsFamily(removed.id), [])
  }
  set(messagesFamily(sessionId), updated)
})

/**
 * 更新单个消息
 */
export const updateMessageAtom = atom(
  null,
  (
    get,
    set,
    args: {
      sessionId: string
      messageId: string
      updates: Partial<Message>
    }
  ) => {
    const existing = get(messagesFamily(args.sessionId))
    if (!existing) return

    const result = binarySearch(existing, args.messageId, (m) => m.id)
    if (!result.found) return

    const updated = existing.slice()
    updated[result.index] = { ...updated[result.index], ...args.updates }
    set(messagesFamily(args.sessionId), updated)
  }
)

/**
 * 从会话中移除消息
 */
export const removeMessageAtom = atom(
  null,
  (get, set, args: { sessionId: string; messageId: string }) => {
    const existing = get(messagesFamily(args.sessionId))
    if (!existing) return
    const result = binarySearch(existing, args.messageId, (m) => m.id)
    if (!result.found) return
    const updated = [...existing]
    updated.splice(result.index, 1)
    set(partsFamily(args.messageId), [])
    set(messagesFamily(args.sessionId), updated)
  }
)

/**
 * 清除会话的所有消息
 */
export const clearMessagesAtom = atom(null, (_get, set, sessionId: string) => {
  const messages = set(messagesFamily(sessionId), [])
  // 注意：这里无法访问旧消息来清除它们的 parts
  // 在实际使用中，可能需要先获取消息列表再清除
})
