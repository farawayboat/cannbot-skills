/**
 * Event Batcher - 事件批处理器
 *
 * 参照 palot 的 connection-manager.ts 中的 createEventBatcher
 * 用于批量处理高频 SSE 事件，减少不必要的渲染
 *
 * 核心优化策略：
 * 1. 使用 requestAnimationFrame 与浏览器帧同步
 * 2. 高频事件合并（coalescing）- 相同 key 的事件只保留最新
 * 3. 流式 parts 直接路由到 streaming buffer
 * 4. 非 streaming parts 批量写入
 *
 * @module atoms/event-batcher
 */

import { processEvent, SSEEvent } from "./event-processor"
import {
    updateStreamingPart,
    applyStreamingDelta,
    flushStreamingParts,
    isStreamingPartType,
    isStreamingField,
    streamingVersionFamily,
} from "./streaming"
import { batchUpsertPartsAtom } from "./parts"
import { appStore } from "./store"
import type { OpenCodePart } from "../../shared/types/session"

// ============================================================
// Constants
// ============================================================

/** 帧预算 - 16ms 对应 60fps */
const FRAME_BUDGET_MS = 16

// ============================================================
// Types
// ============================================================

type Part = OpenCodePart & {
    messageID: string
    sessionID: string
}

// ============================================================
// Event Coalescing - 事件合并
// ============================================================

/**
 * 生成事件的合并 key
 * 相同 key 的事件会被合并，只保留最新的事件
 */
function coalescingKey(event: SSEEvent): string | undefined {
    switch (event.type) {
        case "message.part.updated": {
            const part = event.properties.part as Part | undefined
            if (!part) return undefined
            return `part:${part.messageID}:${part.id}`
        }
        case "message.part.delta": {
            const { messageID, partID } = event.properties as {
                messageID?: string
                partID?: string
            }
            if (!messageID || !partID) return undefined
            return `part:${messageID}:${partID}`
        }
        case "session.status": {
            const { sessionID } = event.properties as { sessionID?: string }
            if (!sessionID) return undefined
            return `status:${sessionID}`
        }
        default:
            return undefined
    }
}

// ============================================================
// Event Batcher Factory
// ============================================================

/**
 * 创建事件批处理器
 *
 * 使用方法：
 * ```typescript
 * const batcher = createEventBatcher()
 *
 * // 入队事件
 * batcher.enqueue(event)
 *
 * // 销毁时调用
 * batcher.dispose()
 * ```
 */
export function createEventBatcher() {
    let queue: SSEEvent[] = []
    const coalesced = new Map<string, SSEEvent>()
    let scheduled: number | undefined
    let lastFlush = 0

    /**
     * 刷新批处理队列
     * 处理所有排队和合并的事件
     */
    function flush() {
        const events = [...queue, ...coalesced.values()]
        queue = []
        coalesced.clear()
        scheduled = undefined
        lastFlush = performance.now()

        if (events.length === 0) return

        // 收集非流式 parts，以便批量写入
        const batchedParts: Part[] = []
        const batchedPartSessionIds = new Set<string>()

        for (const event of events) {
            // 流式 parts（text/reasoning）直接路由到 streaming buffer
            if (event.type === "message.part.updated") {
                const part = event.properties.part as Part
                if (part && isStreamingPartType(part)) {
                    updateStreamingPart(part)
                    continue
                }
            }

            // 流式 delta 直接路由到 streaming buffer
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
                        // 成功应用到流式缓冲区
                        continue
                    }
                    // Part 不在流式缓冲区，继续正常处理
                }
            }

            // 会话空闲时，刷新流式 parts 到主存储
            if (event.type === "session.status" || event.type === "session.idle") {
                const status = (event.properties as { status?: { type?: string } }).status
                if (status?.type === "idle") {
                    const flushedParts = flushStreamingParts()
                    if (flushedParts.length > 0) {
                        appStore.set(batchUpsertPartsAtom, flushedParts)
                    }
                }
            }

            // 非 streaming parts 收集起来批量处理
            if (event.type === "message.part.updated") {
                const part = event.properties.part as Part
                if (part && !isStreamingPartType(part)) {
                    batchedParts.push(part)
                    if (part.sessionID) {
                        batchedPartSessionIds.add(part.sessionID)
                    }
                    continue
                }
            }

            // 其他事件正常处理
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

    /**
     * 入队事件
     * 高频流式事件直接路由，其他事件排队等待刷新
     */
    function enqueue(event: SSEEvent) {
        // 快速路径：流式 part 更新直接路由到 streaming buffer
        if (event.type === "message.part.updated") {
            const part = event.properties.part as Part
            if (part && isStreamingPartType(part)) {
                updateStreamingPart(part)
                const key = coalescingKey(event)
                if (key) coalesced.set(key, event)

                // 如果没有调度，则调度刷新
                if (scheduled !== undefined) return
                const elapsed = performance.now() - lastFlush
                if (elapsed < FRAME_BUDGET_MS) {
                    scheduled = requestAnimationFrame(flush)
                } else {
                    flush()
                }
                return
            }
        }

        // 快速路径：流式 delta 直接路由到 streaming buffer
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

                    if (scheduled !== undefined) return
                    const elapsed = performance.now() - lastFlush
                    if (elapsed < FRAME_BUDGET_MS) {
                        scheduled = requestAnimationFrame(flush)
                    } else {
                        flush()
                    }
                    return
                }
                // Part 不在流式缓冲区，继续正常处理
            }
        }

        // 会话空闲时，刷新流式 parts
        if (event.type === "session.status") {
            const status = (event.properties as { status?: { type?: string } }).status
            if (status?.type === "idle") {
                const flushedParts = flushStreamingParts()
                if (flushedParts.length > 0) {
                    appStore.set(batchUpsertPartsAtom, flushedParts)
                }
            }
        }

        // 合并相同 key 的事件
        const key = coalescingKey(event)
        if (key) {
            coalesced.set(key, event)
        } else {
            queue.push(event)
        }

        // 调度刷新
        if (scheduled !== undefined) return

        const elapsed = performance.now() - lastFlush
        if (elapsed < FRAME_BUDGET_MS) {
            scheduled = requestAnimationFrame(flush)
        } else {
            flush()
        }
    }

    /**
     * 销毁批处理器
     * @param discard 是否丢弃未处理的事件
     */
    function dispose(discard = false) {
        if (scheduled !== undefined) {
            cancelAnimationFrame(scheduled)
            scheduled = undefined
        }
        if (discard) {
            // 丢弃未处理的事件（用于断开连接时）
            queue = []
            coalesced.clear()
        } else {
            // 刷新剩余事件
            flush()
        }
    }

    return { enqueue, dispose, flush }
}

// ============================================================
// Global Event Batcher Instance
// ============================================================

let globalBatcher: ReturnType<typeof createEventBatcher> | null = null

/**
 * 获取全局事件批处理器实例
 */
export function getEventBatcher() {
    if (!globalBatcher) {
        globalBatcher = createEventBatcher()
    }
    return globalBatcher
}

/**
 * 销毁全局事件批处理器
 */
export function disposeEventBatcher(discard = false) {
    if (globalBatcher) {
        globalBatcher.dispose(discard)
        globalBatcher = null
    }
}

/**
 * 便捷方法：入队事件到全局批处理器
 */
export function enqueueEvent(event: SSEEvent) {
    getEventBatcher().enqueue(event)
}
