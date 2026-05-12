/**
 * Event Batcher - 事件批处理器
 *
 * 批处理 handlePartUpdate 中的非文本 store 写入，减少 Zustand setState 调用频率。
 * 文本 delta 已统一走 streaming buffer（stores/streaming.ts），此处只处理完整 parts 替换。
 *
 * 刷新策略：requestAnimationFrame 驱动，每帧最多一次 store 写入。
 */

import { useOpenCodeStore } from "../stores/opencodeStore"

// ============================================================
// Types
// ============================================================

interface PendingUpdate {
  sessionId: string
  messageId: string
  parts: any[]
}

export interface DeltaBatcher {
  /** 累积一个完整 parts 更新（同 message 只保留最新） */
  enqueueUpdate: (sessionId: string, messageId: string, parts: any[]) => void
  /** 立即刷新到 store */
  flush: () => void
  /** 丢弃所有待处理的数据（abort 时用） */
  discard: () => void
  /** 销毁（取消 RAF） */
  dispose: (discardPending?: boolean) => void
}

// ============================================================
// Constants
// ============================================================

const FRAME_BUDGET_MS = 16

// ============================================================
// Batcher Factory
// ============================================================

export function createDeltaBatcher(): DeltaBatcher {
  /** key: "sessionId:messageId" */
  let updates = new Map<string, PendingUpdate>()
  let rafId: number | undefined
  let lastFlush = 0

  function flush(): void {
    rafId = undefined
    lastFlush = performance.now()

    if (updates.size === 0) return

    const pendingUpdates = Array.from(updates.values())
    updates.clear()

    const store = useOpenCodeStore.getState()

    // 一次性写入 store
    const writes = pendingUpdates.map((u) => ({
      sessionId: u.sessionId,
      messageId: u.messageId,
      parts: u.parts,
    }))

    store.batchUpdateMessages(writes)
  }

  function scheduleFlush(): void {
    if (rafId !== undefined) return

    const elapsed = performance.now() - lastFlush
    if (elapsed >= FRAME_BUDGET_MS) {
      flush()
    } else {
      rafId = requestAnimationFrame(() => {
        rafId = undefined
        flush()
      })
    }
  }

  function enqueueUpdate(sessionId: string, messageId: string, parts: any[]): void {
    updates.set(`${sessionId}:${messageId}`, { sessionId, messageId, parts })
    scheduleFlush()
  }

  function discard(): void {
    if (rafId !== undefined) {
      cancelAnimationFrame(rafId)
      rafId = undefined
    }
    updates.clear()
  }

  function dispose(discardPending = false): void {
    if (discardPending) {
      discard()
    } else {
      if (rafId !== undefined) {
        cancelAnimationFrame(rafId)
        rafId = undefined
      }
      flush()
    }
  }

  return { enqueueUpdate, flush, discard, dispose }
}

// ============================================================
// Singleton
// ============================================================

let globalBatcher: DeltaBatcher | null = null

export function getGlobalDeltaBatcher(): DeltaBatcher {
  if (!globalBatcher) {
    globalBatcher = createDeltaBatcher()
  }
  return globalBatcher
}

export function resetGlobalDeltaBatcher(): void {
  if (globalBatcher) {
    globalBatcher.dispose(true)
    globalBatcher = null
  }
}
