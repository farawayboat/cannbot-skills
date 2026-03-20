/**
 * Parts Atoms - Part 状态管理
 * 使用 Jotai 管理 message parts 的状态
 * 参照 palot 的 atoms/parts.ts
 */

import { atom } from "jotai"
import { atomFamily } from "jotai-family"
import type { OpenCodePart } from "../../shared/types/session"

// ============================================================
// Types
// ============================================================

type Part = OpenCodePart & {
  messageID: string
  sessionID: string
}

// ============================================================
// First-seen timestamps for tool parts
// ============================================================

/**
 * 模块级映射，跟踪每个 tool part 首次被客户端观察到的时间
 * 这记录的是工具卡片首次出现时的墙上时钟时间（通常在 "pending" 状态，LLM 开始流式传输工具参数时）
 * 而不是服务器端的执行开始时间
 *
 * 由 `getToolDuration()` 使用，显示与用户实际体验匹配的墙上时钟持续时间
 * 对于从 REST 加载的 parts（页面刷新、重连），回退到服务器端的 `state.time.start`
 */
const partFirstSeenAt = new Map<string, number>()

/** 记录 part 的首次见到时间戳，仅当尚未跟踪时 */
function trackFirstSeen(part: Part): void {
  if (part.type === "tool" && !partFirstSeenAt.has(part.id)) {
    partFirstSeenAt.set(part.id, Date.now())
  }
}

/** 查找 part 的首次见到时间戳 */
export function getPartFirstSeenAt(partId: string): number | undefined {
  return partFirstSeenAt.get(partId)
}

/** 清除 part 的首次见到时间戳 */
export function clearPartFirstSeenAt(partId: string): void {
  partFirstSeenAt.delete(partId)
}

/** 清除所有首次见到时间戳 */
export function clearAllPartFirstSeenAt(): void {
  partFirstSeenAt.clear()
}

// ============================================================
// Helpers
// ============================================================

/**
 * 二分查找
 * 返回 { found, index }
 * 如果找到，index 是匹配的位置
 * 如果未找到，index 是应该插入的位置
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
// Per-message part list (sorted by id)
// ============================================================

/**
 * 每消息的 part 列表 atom family
 * 按 part.id 排序
 */
export const partsFamily = atomFamily((_messageId: string) => atom<Part[]>([]))

// ============================================================
// Action atoms
// ============================================================

/** Upsert 单个 part */
export const upsertPartAtom = atom(null, (get, set, part: Part) => {
  trackFirstSeen(part)
  const messageId = part.messageID
  const existing = get(partsFamily(messageId))

  // 快速路径：该消息尚无 parts
  if (!existing || existing.length === 0) {
    set(partsFamily(messageId), [part])
    return
  }

  const result = binarySearch(existing, part.id, (p) => p.id)

  if (result.found) {
    if (existing[result.index] === part) return // 引用相等跳过
    const updated = existing.slice()
    updated[result.index] = part
    set(partsFamily(messageId), updated)
  } else {
    const updated = existing.slice()
    updated.splice(result.index, 0, part)
    set(partsFamily(messageId), updated)
  }
})

/** 批量 upsert parts（用于刷新流式缓冲区） */
export const batchUpsertPartsAtom = atom(null, (get, set, parts: Part[]) => {
  if (parts.length === 0) return

  // 按 messageId 分组以最小化 atom 写入
  const byMessage = new Map<string, Part[]>()
  for (const part of parts) {
    const group = byMessage.get(part.messageID) ?? []
    group.push(part)
    byMessage.set(part.messageID, group)
  }

  for (const [messageId, messageParts] of byMessage) {
    const existing = get(partsFamily(messageId))
    const updated = existing ? [...existing] : []

    for (const part of messageParts) {
      trackFirstSeen(part)
      const result = binarySearch(updated, part.id, (p) => p.id)
      if (result.found) {
        updated[result.index] = part
      } else {
        updated.splice(result.index, 0, part)
      }
    }

    set(partsFamily(messageId), updated)
  }
})

/** 对现有 part 的特定字段应用字符串增量 */
export const applyPartDeltaAtom = atom(
  null,
  (
    get,
    set,
    args: {
      messageId: string
      partId: string
      field: string
      delta: string
    }
  ) => {
    const existing = get(partsFamily(args.messageId))
    if (!existing || existing.length === 0) return
    const result = binarySearch(existing, args.partId, (p) => p.id)
    if (!result.found) return
    const part = existing[result.index]
    // Part 是可辨识联合；服务器将字段名作为普通字符串发送
    const record = part as unknown as Record<string, unknown>
    const current = record[args.field]
    const updated = existing.slice()
    updated[result.index] = {
      ...part,
      [args.field]: (typeof current === "string" ? current : "") + args.delta,
    }
    set(partsFamily(args.messageId), updated)
  }
)

/** 从消息中移除 part */
export const removePartAtom = atom(
  null,
  (get, set, args: { messageId: string; partId: string }) => {
    const existing = get(partsFamily(args.messageId))
    if (!existing) return
    const result = binarySearch(existing, args.partId, (p) => p.id)
    if (!result.found) return
    const updated = [...existing]
    updated.splice(result.index, 1)
    set(partsFamily(args.messageId), updated)
  }
)

/** 清除消息的所有 parts */
export const clearPartsAtom = atom(null, (_get, set, messageId: string) => {
  set(partsFamily(messageId), [])
})
