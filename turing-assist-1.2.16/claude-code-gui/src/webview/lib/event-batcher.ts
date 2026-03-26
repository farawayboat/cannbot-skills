/**
 * Event Batcher - 事件批处理器
 * 使用 16ms 帧预算批处理高频事件，减少 React 重渲染
 * 参照 palot 的 connection-manager.ts 中的批处理逻辑
 */

import { processEvent, type SSEEvent } from "../atoms/event-processor"
import {
  updateStreamingPart,
  applyStreamingDelta,
  flushStreamingParts,
  isStreamingField,
  isStreamingPartType,
  streamingVersionFamily,
} from "../atoms/streaming"
import { batchUpsertPartsAtom } from "../atoms/parts"
import { appStore } from "../atoms/store"
import type { OpenCodePart } from "../../shared/types/session"

// ============================================================
// Types
// ============================================================

type Part = OpenCodePart & {
  messageID: string
  sessionID: string
}

// ============================================================
// Constants
// ============================================================

/** 帧预算 - 约 60fps */
const FRAME_BUDGET_MS = 16

// ============================================================
// Coalescing Key
// ============================================================

/**
 * 生成事件的合并 key
 * 相同 key 的事件会被合并，只保留最新的
 */
function coalescingKey(event: SSEEvent): string | undefined {
  switch (event.type) {
    case "message.part.updated": {
      const part = event.properties.part as Part | undefined
      if (!part) return undefined
      return `part:${part.messageID}:${part.id}`
    }
    case "message.part.delta": {
      const messageID = event.properties.messageID as string | undefined
      const partID = event.properties.partID as string | undefined
      if (!messageID || !partID) return undefined
      return `part:${messageID}:${partID}`
    }
    case "session.status": {
      const sessionID = event.properties.sessionID as string | undefined
      if (!sessionID) return undefined
      return `status:${sessionID}`
    }
    default:
      return undefined
  }
}

// ============================================================
// Event Batcher
// ============================================================

export interface EventBatcher {
  /** 将事件加入队列 */
  enqueue: (event: SSEEvent) => void
  /** 处理待处理事件并清理 */
  dispose: (discard?: boolean) => void
  /** 立即处理待处理事件 */
  flush: () => void
}

export function createEventBatcher(): EventBatcher {
  let queue: SSEEvent[] = []
  const coalesced = new Map<string, SSEEvent>()
  let scheduled: ReturnType<typeof requestAnimationFrame> | undefined
  let lastFlush = 0

  function flush(): void {
    const events = [...queue, ...coalesced.values()]
    queue = []
    coalesced.clear()
    scheduled = undefined
    lastFlush = performance.now()

    if (events.length === 0) return

    // 在批次中收集非流式 parts，以便批量写入
    const batchedParts: Part[] = []
    const batchedPartSessionIds = new Set<string>()

    for (const event of events) {
      if (event.type === "message.part.updated") {
        const part = event.properties.part as Part | undefined
        if (part && !isStreamingPartType(part)) {
          batchedParts.push(part)
          batchedPartSessionIds.add(part.sessionID)
          continue
        }
      }
      processEvent(event)
    }

    // 批量写入非流式 parts
    if (batchedParts.length > 0) {
      appStore.set(batchUpsertPartsAtom, batchedParts)
      // 更新每会话的 streaming version 以触发 UI 更新
      for (const sid of batchedPartSessionIds) {
        appStore.set(streamingVersionFamily(sid), (v: number) => v + 1)
      }
    }
  }

  function scheduleFlush(): void {
    if (scheduled !== undefined) return

    const elapsed = performance.now() - lastFlush
    if (elapsed >= FRAME_BUDGET_MS) {
      // 已经超过帧预算，立即执行
      flush()
    } else {
      // 在下一帧执行
      scheduled = requestAnimationFrame(() => {
        scheduled = undefined
        flush()
      })
    }
  }

  function enqueue(event: SSEEvent): void {
    // 快速路径：将高频 text/reasoning part 更新路由到流式缓冲区
    if (event.type === "message.part.updated") {
      const part = event.properties.part as Part | undefined
      if (part && isStreamingPartType(part)) {
        updateStreamingPart(part)
        const key = coalescingKey(event)
        if (key) coalesced.set(key, event)
        scheduleFlush()
        return
      }
    }

    // 快速路径：将增量 text/reasoning deltas 路由到流式缓冲区
    if (event.type === "message.part.delta") {
      const { messageID, partID, field, delta, sessionID } = event.properties as {
        messageID: string
        partID: string
        field: string
        delta: string
        sessionID: string
      }
      if (isStreamingField(field)) {
        const applied = applyStreamingDelta(messageID, partID, field, delta, sessionID)
        if (applied) {
          const key = coalescingKey(event)
          if (key) coalesced.set(key, event)
          scheduleFlush()
          return
        }
        // Part 不在流式缓冲区中，继续正常处理
      }
    }

    // 当会话变为空闲时，将流式 parts 刷新到主存储
    if (event.type === "session.status") {
      const status = event.properties.status as { type: string } | undefined
      if (status?.type === "idle") {
        const flushedParts = flushStreamingParts()
        if (flushedParts.length > 0) {
          appStore.set(batchUpsertPartsAtom, flushedParts)
        }
      }
    }

    // 正常事件入队
    const key = coalescingKey(event)
    if (key) {
      coalesced.set(key, event)
    } else {
      queue.push(event)
    }

    scheduleFlush()
  }

  function dispose(discard = false): void {
    if (scheduled !== undefined) {
      cancelAnimationFrame(scheduled)
      scheduled = undefined
    }
    if (discard) {
      // 过时的连接 - 丢弃缓冲事件而不是刷新它们
      queue = []
      coalesced.clear()
    } else {
      flush()
    }
  }

  return { enqueue, dispose, flush }
}

// ============================================================
// Singleton Event Batcher
// ============================================================

let globalBatcher: EventBatcher | null = null

/**
 * 获取全局事件批处理器
 */
export function getGlobalEventBatcher(): EventBatcher {
  if (!globalBatcher) {
    globalBatcher = createEventBatcher()
  }
  return globalBatcher
}

/**
 * 重置全局事件批处理器
 */
export function resetGlobalEventBatcher(): void {
  if (globalBatcher) {
    globalBatcher.dispose(true)
    globalBatcher = null
  }
}
