/**
 * 流式缓冲管理
 *
 * 参考 palot/apps/desktop/src/renderer/atoms/streaming.ts 实现
 *
 * 使用模块级缓冲区（非 Zustand store）存储流式数据，
 * 通过每会话版本计数器触发 React 组件重渲染。
 * 这样只有受影响的会话组件会重渲染，而不是全局重渲染。
 *
 * @module stores/streaming
 */

import type { Part } from "@opencode-ai/sdk/v2/client"
import { useOpenCodeStore } from "./opencodeStore"

// ============================================================
// 常量
// ============================================================

/** 节流间隔 — ~20 updates/sec */
const FLUSH_THROTTLE_MS = 50

// ============================================================
// 模块级缓冲区（非 React 状态）
// ============================================================

/**
 * 流式部件缓冲区
 * 结构：messageID -> partID -> Part
 * 仅存储正在流式传输的部件（text, reasoning）
 */
let buffer: Record<string, Record<string, Part>> = {}

/**
 * 消息 ID -> 会话 ID 映射
 * 用于快速查找消息所属的会话
 */
const messageSessionMap = new Map<string, string>()

/**
 * 每会话节流状态
 */
const sessionThrottle = new Map<
    string,
    { scheduled: ReturnType<typeof setTimeout> | undefined; lastFlush: number }
>()

/**
 * 已变更的会话 ID 集合（自上次刷新以来）
 */
const dirtySessionIds = new Set<string>()

// ============================================================
// 节流通知
// ============================================================

/**
 * 获取或创建会话的节流状态
 */
function getThrottle(sessionId: string) {
    let t = sessionThrottle.get(sessionId)
    if (!t) {
        t = { scheduled: undefined, lastFlush: 0 }
        sessionThrottle.set(sessionId, t)
    }
    return t
}

/**
 * 通知会话更新（触发版本计数器增加）
 */
function notifySession(sessionId: string): void {
    const t = getThrottle(sessionId)
    t.scheduled = undefined
    t.lastFlush = performance.now()
    dirtySessionIds.delete(sessionId)

    // 增加 store 中的版本计数器
    useOpenCodeStore.getState().incrementStreamingVersion(sessionId)
}

/**
 * 调度会话通知（带节流）
 */
function scheduleNotifySession(sessionId: string): void {
    const t = getThrottle(sessionId)
    if (t.scheduled) return

    const elapsed = performance.now() - t.lastFlush
    if (elapsed >= FLUSH_THROTTLE_MS) {
        notifySession(sessionId)
    } else {
        t.scheduled = setTimeout(
            () => notifySession(sessionId),
            FLUSH_THROTTLE_MS - elapsed
        )
    }
}

// ============================================================
// 公共 API
// ============================================================

/**
 * 获取消息所属的会话 ID
 */
export function getSessionForMessage(messageId: string): string | undefined {
    return messageSessionMap.get(messageId)
}

/**
 * 获取特定会话的流式部件
 */
export function getStreamingPartsForSession(
    sessionId: string,
): Record<string, Record<string, Part>> {
    const result: Record<string, Record<string, Part>> = {}
    for (const messageId in buffer) {
        if (messageSessionMap.get(messageId) === sessionId) {
            result[messageId] = buffer[messageId]
        }
    }
    return result
}

/**
 * 获取特定消息的流式部件
 */
export function getStreamingPartsForMessage(
    messageId: string,
): Record<string, Part> | undefined {
    return buffer[messageId]
}

/**
 * 获取特定消息中特定部件的流式数据
 */
export function getStreamingPart(
    messageId: string,
    partId: string,
): Part | undefined {
    return buffer[messageId]?.[partId]
}

/**
 * 写入流式部件到缓冲区
 * 在每个 text/reasoning SSE 事件时调用
 */
export function updateStreamingPart(part: Part): void {
    const { messageID, sessionID } = part
    if (!messageID || !sessionID) return

    // 注册消息 ID -> 会话 ID 映射
    messageSessionMap.set(messageID, sessionID)

    // 写入缓冲区
    if (!buffer[messageID]) buffer[messageID] = {}
    buffer[messageID][part.id] = part

    // 标记会话已变更并调度通知
    dirtySessionIds.add(sessionID)
    scheduleNotifySession(sessionID)
}

/**
 * 应用增量更新到流式部件的字段
 * 用于 text/reasoning 的增量更新（message.part.delta 事件）
 *
 * @returns true 如果成功应用，false 如果部件不存在
 */
export function applyStreamingDelta(
    messageId: string,
    partId: string,
    field: string,
    delta: string,
    sessionId: string,
): boolean {
    // 注册消息 ID -> 会话 ID 映射
    messageSessionMap.set(messageId, sessionId)

    const msgParts = buffer[messageId]
    if (!msgParts?.[partId]) return false

    const part = msgParts[partId]
    // Part 是联合类型，使用 Record 访问字段
    const record = part as Record<string, unknown>
    const existing = record[field]

    // 创建浅拷贝并追加增量
    msgParts[partId] = {
        ...part,
        [field]: (typeof existing === "string" ? existing : "") + delta,
    }

    // 标记会话已变更并调度通知
    dirtySessionIds.add(sessionId)
    scheduleNotifySession(sessionId)

    return true
}

/**
 * 检查部件类型是否需要流式缓冲
 */
export function isStreamingPartType(part: Part): boolean {
    return part.type === "text" || part.type === "reasoning"
}

/**
 * 检查字段名是否是流式文本字段
 */
export function isStreamingField(field: string): boolean {
    return field === "content" || field === "text" || field === "reasoning"
}

/**
 * 检查是否有流式缓冲数据
 */
export function hasStreamingParts(): boolean {
    return Object.keys(buffer).length > 0
}

/**
 * 获取所有流式部件
 */
export function getAllStreamingParts(): Record<string, Record<string, Part>> {
    return buffer
}

/**
 * 刷新所有流式部件到主 store
 * 在会话变为 idle 时调用
 *
 * @returns 刷新的部件数组（用于批量 upsert）
 */
export function flushStreamingParts(): Part[] {
    // 取消所有待处理的定时器
    for (const [, t] of sessionThrottle) {
        if (t.scheduled) {
            clearTimeout(t.scheduled)
            t.scheduled = undefined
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

    // 清空缓冲区
    buffer = {}
    dirtySessionIds.clear()

    // 通知受影响的会话
    for (const sid of affectedSessions) {
        useOpenCodeStore.getState().incrementStreamingVersion(sid)
    }

    return allParts
}

/**
 * 清除特定会话的流式数据
 * 用于会话删除或重置
 */
export function clearStreamingPartsForSession(sessionId: string): void {
    const messageIds: string[] = []
    for (const [messageId, sid] of messageSessionMap.entries()) {
        if (sid === sessionId) {
            messageIds.push(messageId)
        }
    }

    for (const messageId of messageIds) {
        delete buffer[messageId]
        messageSessionMap.delete(messageId)
    }

    // 取消该会话的定时器
    const t = sessionThrottle.get(sessionId)
    if (t?.scheduled) {
        clearTimeout(t.scheduled)
    }
    sessionThrottle.delete(sessionId)
    dirtySessionIds.delete(sessionId)
}
