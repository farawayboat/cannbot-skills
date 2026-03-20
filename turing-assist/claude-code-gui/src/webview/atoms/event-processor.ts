/**
 * Event Processor - SSE 事件处理器
 * 统一处理所有 SSE 事件类型
 * 参照 palot 的 atoms/actions/event-processor.ts
 */

import { appStore } from "./store"
import { serverConnectedAtom } from "./connection"
import { upsertMessageAtom, updateMessageAtom, removeMessageAtom } from "./messages"
import { upsertPartAtom, applyPartDeltaAtom, removePartAtom, batchUpsertPartsAtom } from "./parts"
import {
  upsertSessionAtom,
  removeSessionAtom,
  setSessionStatusAtom,
  setSessionErrorAtom,
  SessionStatus,
  addPermissionAtom,
  removePermissionAtom,
  addQuestionAtom,
  removeQuestionAtom,
  PermissionRequest,
  QuestionRequest,
} from "./sessions"
import {
  updateStreamingPart,
  applyStreamingDelta,
  isStreamingPartType,
  isStreamingField,
  streamingVersionFamily,
  flushStreamingParts,
} from "./streaming"
import { setSessionDiffAtom } from "./ui"
import type { OpenCodePart } from "../../shared/types/session"

// ============================================================
// Types
// ============================================================

export interface SSEEvent {
  type: string
  properties: Record<string, unknown>
}

type Part = OpenCodePart & {
  messageID: string
  sessionID: string
}

// ============================================================
// Logger
// ============================================================

const log = {
  info: (...args: unknown[]) => console.log("[EventProcessor]", ...args),
  warn: (...args: unknown[]) => console.warn("[EventProcessor]", ...args),
  error: (...args: unknown[]) => console.error("[EventProcessor]", ...args),
}

// ============================================================
// Event Processor
// ============================================================

/**
 * 中央 SSE 事件分发器
 * 通过 store API 写入 Jotai atoms 的独立函数
 * 由 connection-manager 中的事件批处理器调用
 */
export function processEvent(event: SSEEvent): void {
  const { set } = appStore
  const { type, properties } = event

  // 提取 sessionId
  const sessionId = extractSessionId(properties)

  switch (type) {
    case "server.connected":
      set(serverConnectedAtom, true)
      break

    case "server.instance.disposed": {
      const directory = properties.directory as string | undefined
      if (directory) {
        log.info("Instance disposed, invalidating queries for directory:", directory)
        // 这里可以触发 query invalidation
      }
      break
    }

    case "global.disposed":
      log.info("Global dispose, invalidating all queries")
      break

    case "project.updated": {
      // 项目更新事件
      log.info("Project updated:", properties)
      break
    }

    case "session.created": {
      const info = properties.info as any
      if (info) {
        set(upsertSessionAtom, {
          sessionId: info.id,
          status: info.status || "idle",
          directory: info.directory,
          projectName: info.projectName,
          createdAt: info.createdAt || Date.now(),
          updatedAt: Date.now(),
        })
      }
      break
    }

    case "session.updated": {
      const info = properties.info as any
      if (info) {
        set(upsertSessionAtom, {
          sessionId: info.id,
          status: info.status,
          directory: info.directory,
          projectName: info.projectName,
          createdAt: info.createdAt,
          updatedAt: Date.now(),
        })
      }
      break
    }

    case "session.deleted":
      if (properties.info) {
        set(removeSessionAtom, (properties.info as any).id)
      }
      break

    case "session.status":
      if (sessionId && properties.status) {
        set(setSessionStatusAtom, {
          sessionId,
          status: properties.status as SessionStatus,
        })
        // 当会话开始工作时清除错误
        if ((properties.status as SessionStatus).type !== "idle") {
          set(setSessionErrorAtom, { sessionId, error: undefined })
        }
      }
      break

    case "session.idle": {
      // 会话空闲 - 所有工作已完成
      log.info("Session idle:", sessionId)

      // 将流式 parts 刷新到主存储
      const flushedParts = flushStreamingParts()
      if (flushedParts.length > 0) {
        set(batchUpsertPartsAtom, flushedParts)
      }

      if (sessionId) {
        set(setSessionStatusAtom, {
          sessionId,
          status: { type: "idle" },
        })
      }
      break
    }

    case "session.error": {
      const { sessionID, error } = properties as {
        sessionID?: string
        error?: { name: string; data?: unknown }
      }
      if (sessionID && error) {
        set(setSessionErrorAtom, {
          sessionId: sessionID,
          error: { name: error.name, data: error.data },
        })
      }
      break
    }

    case "permission.asked": {
      // 权限请求 - 添加到会话的权限列表
      const { sessionID, request } = properties as {
        sessionID?: string
        request?: {
          id: string
          requestID: string
          tool?: string
          path?: string
          command?: string
          message?: string
          suggestions?: Array<{ type: string; description: string }>
        }
      }
      if (sessionID && request) {
        const permission: PermissionRequest = {
          id: request.id || request.requestID,
          sessionID,
          requestID: request.requestID,
          tool: request.tool,
          path: request.path,
          command: request.command,
          message: request.message,
          suggestions: request.suggestions,
        }
        set(addPermissionAtom, { sessionId: sessionID, permission })
        log.info("Permission added:", { sessionId: sessionID, permissionId: permission.id })
      }
      break
    }

    case "permission.replied": {
      // 权限已响应 - 从会话的权限列表中移除
      const { sessionID, requestID } = properties as {
        sessionID?: string
        requestID?: string
      }
      if (sessionID && requestID) {
        set(removePermissionAtom, { sessionId: sessionID, permissionId: requestID })
        log.info("Permission removed:", { sessionId: sessionID, permissionId: requestID })
      }
      break
    }

    case "question.asked": {
      // 问题请求 - 添加到会话的问题列表
      const { sessionID, question } = properties as {
        sessionID?: string
        question?: {
          id: string
          requestID: string
          toolCallId?: string
          questions?: Array<{ question: string; default?: string }>
        }
      }
      if (sessionID && question) {
        const questionRequest: QuestionRequest = {
          id: question.id || question.requestID,
          sessionID,
          requestID: question.requestID,
          toolCallId: question.toolCallId,
          questions: question.questions,
        }
        set(addQuestionAtom, { sessionId: sessionID, question: questionRequest })
        log.info("Question added:", { sessionId: sessionID, questionId: questionRequest.id })
      }
      break
    }

    case "question.replied":
    case "question.rejected": {
      // 问题已响应/拒绝 - 从会话的问题列表中移除
      const { sessionID, requestID } = properties as {
        sessionID?: string
        requestID?: string
      }
      if (sessionID && requestID) {
        set(removeQuestionAtom, { sessionId: sessionID, requestId: requestID })
        log.info("Question removed:", { sessionId: sessionID, requestId: requestID })
      }
      break
    }

    case "message.updated": {
      const info = properties.info as any
      if (info) {
        set(upsertMessageAtom, {
          ...info,
          sessionID: sessionId || info.sessionID,
        })
      }
      break
    }

    case "message.removed": {
      const sessionID = properties.sessionID as string | undefined
      const messageID = properties.messageID as string | undefined
      if (sessionID && messageID) {
        set(removeMessageAtom, { sessionId: sessionID, messageId: messageID })
      }
      break
    }

    case "message.part.updated": {
      const part = properties.part as Part | undefined
      if (!part) break

      if (isStreamingPartType(part)) {
        // 高频 text/reasoning 更新 → 流式缓冲区
        updateStreamingPart(part)
      } else {
        // 其他 part 类型（tool, file 等）→ 直接写入
        set(upsertPartAtom, part)
        // 由于组件可能命令式地读取 parts，需要触发版本更新
        if (part.sessionID) {
          set(streamingVersionFamily(part.sessionID), (v: number) => v + 1)
        }
      }
      break
    }

    case "message.part.delta": {
      const { messageID, partID, field, delta, sessionID } = properties as {
        messageID: string
        partID: string
        field: string
        delta: string
        sessionID: string
      }

      if (isStreamingField(field)) {
        // 高频文本增量 → 流式缓冲区
        const applied = applyStreamingDelta(messageID, partID, field, delta, sessionID)
        if (!applied) {
          // Part 不在流式缓冲区中，直接写入
          set(applyPartDeltaAtom, { messageId: messageID, partId: partID, field, delta })
        }
      } else {
        // 非流式字段增量 → 直接写入
        set(applyPartDeltaAtom, { messageId: messageID, partId: partID, field, delta })
        set(streamingVersionFamily(sessionID), (v: number) => v + 1)
      }
      break
    }

    case "message.part.removed": {
      const { messageID, partID, sessionID } = properties as {
        messageID: string
        partID: string
        sessionID: string
      }
      set(removePartAtom, { messageId: messageID, partId: partID })
      set(streamingVersionFamily(sessionID), (v: number) => v + 1)
      break
    }

    case "session.diff": {
      const { sessionID, diff } = properties as {
        sessionID: string
        diff: any[]
      }
      if (sessionID && diff) {
        set(setSessionDiffAtom, { sessionId: sessionID, diffs: diff })
      }
      break
    }

    default:
      // 未处理的事件类型
      log.info("Unhandled event type:", type)
  }
}

// ============================================================
// Helpers
// ============================================================

function extractSessionId(properties: Record<string, unknown>): string | undefined {
  if (properties.sessionID) {
    return properties.sessionID as string
  }
  if (properties.info && typeof properties.info === "object") {
    return (properties.info as any).sessionID
  }
  if (properties.part && typeof properties.part === "object") {
    return (properties.part as any).sessionID
  }
  return undefined
}
