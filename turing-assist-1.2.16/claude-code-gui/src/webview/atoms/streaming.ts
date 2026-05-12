/**
 * Streaming Buffer - 流式缓冲区
 * 管理 text/reasoning 部分的增量更新，减少 Zustand 写入频率
 * 参照 palot 的 atoms/streaming.ts
 *
 * 优化策略：
 * 1. 使用 requestAnimationFrame 与浏览器帧同步
 * 2. 每会话独立通知，避免全局更新
 * 3. 16ms 帧预算保持流畅输出
 */

import type { OpenCodePart } from "../../shared/types/session"
import { useOpenCodeStore } from "../stores/opencodeStore"

// ============================================================
// Constants
// ============================================================

/** 帧预算 - 16ms 对应 60fps */
const FRAME_BUDGET_MS = 16

/** 是否使用 requestAnimationFrame（更流畅）或 setTimeout（更兼容） */
const USE_RAF = typeof requestAnimationFrame === "function"

// ============================================================
// Types
// ============================================================

type Part = OpenCodePart & {
  messageID: string
  sessionID: string
}

// ============================================================
// Streaming Buffer - 模块级缓冲区（非 atoms）
// ============================================================

/** 按 messageID -> partID -> Part 对象索引的缓冲区 */
let buffer: Record<string, Record<string, Part>> = {}

// ============================================================
// Per-session Notification with RAF
// ============================================================

/**
 * 每会话版本计数器 — 通过 Zustand streamingVersions Map 实现
 * 只有正在流式传输的会话才会更新计数器，其他会话的组件保持空闲
 *
 * 注意：这些导出仅用于 lib/event-batcher.ts 的类型兼容
 * 实际版本更新通过 incrementStreamingVersion() 完成
 */

/**
 * 增加指定会话的流式版本（触发订阅该会话的组件重渲染）
 */
function incrementSessionVersion(sessionId: string): void {
  useOpenCodeStore.getState().incrementStreamingVersion(sessionId)
}

/**
 * @deprecated 使用 incrementSessionVersion(sessionId) 代替
 * 保留此导出以兼容 lib/event-batcher.ts 中的引用
 */
export const streamingVersionFamily = (_sessionId: string) => {
  // This is a compatibility shim — the actual increment is done via incrementSessionVersion
  return { toString: () => `streamingVersion:${_sessionId}` }
}

/**
 * @deprecated 使用 incrementSessionVersion(sessionId) 代替
 */
export const streamingVersionAtom = { toString: () => "streamingVersion:global" }

/** 每会话节流状态 - 支持 RAF 和 setTimeout 两种调度方式 */
const sessionThrottle = new Map<
  string,
  {
    scheduledRAF: number | undefined
    scheduledTimeout: ReturnType<typeof setTimeout> | undefined
    lastFlush: number
  }
>()

/** 自上次刷新以来被标记为脏的会话 ID 集合 */
const dirtySessionIds = new Set<string>()

function getThrottle(sessionId: string) {
  let t = sessionThrottle.get(sessionId)
  if (!t) {
    t = { scheduledRAF: undefined, scheduledTimeout: undefined, lastFlush: 0 }
    sessionThrottle.set(sessionId, t)
  }
  return t
}

function notifySession(sessionId: string): void {
  const t = getThrottle(sessionId)
  t.scheduledRAF = undefined
  t.scheduledTimeout = undefined
  t.lastFlush = performance.now()
  dirtySessionIds.delete(sessionId)
  incrementSessionVersion(sessionId)
}

function scheduleNotifySession(sessionId: string): void {
  const t = getThrottle(sessionId)

  // 如果已有调度，不重复调度
  if (t.scheduledRAF !== undefined || t.scheduledTimeout !== undefined) {
    return
  }

  const elapsed = performance.now() - t.lastFlush

  // 如果已经超过帧预算，立即通知
  if (elapsed >= FRAME_BUDGET_MS) {
    notifySession(sessionId)
    return
  }

  // 否则调度到下一帧
  if (USE_RAF) {
    t.scheduledRAF = requestAnimationFrame(() => notifySession(sessionId))
  } else {
    t.scheduledTimeout = setTimeout(
      () => notifySession(sessionId),
      FRAME_BUDGET_MS - elapsed
    )
  }
}

// ============================================================
// Session ID Lookup - messageID -> sessionID
// ============================================================

/**
 * 从 messageID 到 sessionID 的轻量级映射
 * 在流式 parts 到达时填充（Part.sessionID 在每个 SDK Part 变体上都存在）
 */
const messageSessionMap = new Map<string, string>()

/** 查找消息属于哪个会话 */
export function getSessionForMessage(messageId: string): string | undefined {
  return messageSessionMap.get(messageId)
}

/**
 * 获取特定会话的流式 parts
 * 只返回属于该会话消息的 parts
 */
export function getStreamingPartsForSession(
  sessionId: string
): Record<string, Record<string, Part>> {
  const result: Record<string, Record<string, Part>> = {}
  for (const messageId in buffer) {
    if (messageSessionMap.get(messageId) === sessionId) {
      result[messageId] = buffer[messageId]
    }
  }
  return result
}

// ============================================================
// Public API - 从事件批处理器调用（非 React 代码）
// ============================================================

/**
 * 将 part 写入流式缓冲区
 * 在每次 text/reasoning SSE 事件时由 connection-manager 调用
 */
export function updateStreamingPart(part: Part): void {
  const { messageID, sessionID } = part
  // 注册 messageID -> sessionID 映射
  messageSessionMap.set(messageID, sessionID)

  if (!buffer[messageID]) buffer[messageID] = {}
  buffer[messageID][part.id] = part

  dirtySessionIds.add(sessionID)
  scheduleNotifySession(sessionID)
}

/**
 * 对流式缓冲区中现有 part 的字段应用字符串增量
 * 用于增量 text/reasoning 更新（message.part.delta 事件）
 * 如果增量被应用返回 true，如果 part 未找到返回 false
 *
 * 支持嵌套字段路径，如 "input.content"
 */
export function applyStreamingDelta(
  messageId: string,
  partId: string,
  field: string,
  delta: string,
  sessionId: string
): boolean {
  messageSessionMap.set(messageId, sessionId)

  const msgParts = buffer[messageId]
  if (!msgParts?.[partId]) return false

  const part = msgParts[partId]

  // 处理嵌套字段路径（如 "input.content"）
  if (field.includes(".")) {
    const pathParts = field.split(".")
    const record = part as unknown as Record<string, unknown>

    // 导航到目标对象
    let current: Record<string, unknown> = record
    for (let i = 0; i < pathParts.length - 1; i++) {
      const key = pathParts[i]
      const next = current[key]
      if (!next || typeof next !== "object") {
        // 路径不存在，无法应用增量
        return false
      }
      current = next as Record<string, unknown>
    }

    // 应用增量到最后一个字段
    const lastKey = pathParts[pathParts.length - 1]
    const existing = current[lastKey]
    current[lastKey] = (typeof existing === "string" ? existing : "") + delta

    // 触发更新（需要创建新对象以触发 React 更新）
    msgParts[partId] = { ...part }

    dirtySessionIds.add(sessionId)
    scheduleNotifySession(sessionId)
    return true
  }

  // 顶层字段处理
  const record = part as unknown as Record<string, unknown>
  const existing = record[field]
  // 创建带有追加字段值的浅拷贝
  msgParts[partId] = {
    ...part,
    [field]: (typeof existing === "string" ? existing : "") + delta,
  }

  dirtySessionIds.add(sessionId)
  scheduleNotifySession(sessionId)
  return true
}

/**
 * 检查 part 类型是否应该通过流式缓冲区处理
 * 包括 text、reasoning 和处于 pending/running 状态的 tool 类型
 */
export function isStreamingPartType(part: Part): boolean {
  if (part.type === "text" || part.type === "reasoning") {
    return true
  }
  // Write/Edit 工具在 pending/running 状态下也走流式缓冲区
  // 这样可以更频繁地更新内容，避免卡顿
  if (part.type === "tool") {
    const toolPart = part as Part & { tool?: string; state?: { status?: string } }
    const tool = toolPart.tool
    const status = toolPart.state?.status
    if ((tool === "write" || tool === "edit") && (status === "pending" || status === "running")) {
      return true
    }
  }
  return false
}

/**
 * 检查字段名是否对应可流式文本字段
 * 包括 text/reasoning 的内容字段，以及 tool 的 input.content 字段
 */
export function isStreamingField(field: string): boolean {
  // 基础流式字段
  if (field === "content" || field === "text" || field === "reasoning") {
    return true
  }
  // Write/Edit 工具的输入字段路径
  // 当 delta 事件的 field 为 "input.content" 时，也需要流式处理
  if (field === "input.content" || field === "input.oldString" || field === "input.newString") {
    return true
  }
  return false
}

/**
 * 获取特定消息的流式 parts（在派生 atoms 中使用）
 */
export function getStreamingPartsForMessage(
  messageId: string
): Record<string, Part> | undefined {
  return buffer[messageId]
}

/**
 * 获取所有流式 parts
 */
export function getAllStreamingParts(): Record<string, Record<string, Part>> {
  return buffer
}

/**
 * 检查是否有缓冲的流式 parts
 */
export function hasStreamingParts(): boolean {
  return Object.keys(buffer).length > 0
}

/**
 * 获取给定消息 + part ID 的当前流式 part
 */
export function getStreamingPart(
  messageId: string,
  partId: string
): Part | undefined {
  return buffer[messageId]?.[partId]
}

/**
 * 将所有流式 parts 刷新到主 Jotai atoms
 * 在会话变为空闲时调用
 * 返回刷新的 parts 作为扁平数组用于批量 upsert
 */
export function flushStreamingParts(): Part[] {
  // 取消所有待处理的每会话计时器
  for (const [, t] of sessionThrottle) {
    if (t.scheduledRAF) {
      cancelAnimationFrame(t.scheduledRAF)
      t.scheduledRAF = undefined
    }
    if (t.scheduledTimeout) {
      clearTimeout(t.scheduledTimeout)
      t.scheduledTimeout = undefined
    }
  }

  const allParts: Part[] = []
  const affectedSessions = new Set<string>()

  for (const messageId in buffer) {
    const sid = messageSessionMap.get(messageId)
    if (sid) affectedSessions.add(sid)
    for (const partId in buffer[messageId]) {
      allParts.push(buffer[messageId][partId])
    }
  }

  buffer = {}
  dirtySessionIds.clear()

  // 通知受影响的会话流式数据已刷新
  for (const sid of affectedSessions) {
    incrementSessionVersion(sid)
  }

  return allParts
}

/**
 * 清除特定消息的流式缓冲区
 */
export function clearStreamingPartsForMessage(messageId: string): void {
  const sid = messageSessionMap.get(messageId)
  delete buffer[messageId]
  messageSessionMap.delete(messageId)
  if (sid) {
    dirtySessionIds.add(sid)
    scheduleNotifySession(sid)
  }
}

/**
 * 清除所有流式缓冲区
 */
export function clearAllStreamingParts(): void {
  const affectedSessions = new Set<string>()
  for (const messageId in buffer) {
    const sid = messageSessionMap.get(messageId)
    if (sid) affectedSessions.add(sid)
  }

  buffer = {}
  messageSessionMap.clear()
  dirtySessionIds.clear()

  for (const sid of affectedSessions) {
    incrementSessionVersion(sid)
  }
}
