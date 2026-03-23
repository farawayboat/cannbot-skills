/**
 * Atoms Index
 * 导出所有 atoms
 */

// Store
export { appStore } from "./store"

// Connection
export {
  serverUrlAtom,
  authHeaderAtom,
  connectionStatusAtom,
  serverConnectedAtom,
  setServerUrlAtom,
  setConnectionStatusAtom,
  setServerConnectedAtom,
} from "./connection"

// Streaming
export {
  streamingVersionFamily,
  streamingVersionAtom,
  getSessionForMessage,
  getStreamingPartsForSession,
  updateStreamingPart,
  applyStreamingDelta,
  isStreamingPartType,
  isStreamingField,
  getStreamingPartsForMessage,
  getAllStreamingParts,
  hasStreamingParts,
  getStreamingPart,
  flushStreamingParts,
  clearStreamingPartsForMessage,
  clearAllStreamingParts,
} from "./streaming"

// Parts
export {
  partsFamily,
  upsertPartAtom,
  batchUpsertPartsAtom,
  applyPartDeltaAtom,
  removePartAtom,
  clearPartsAtom,
  getPartFirstSeenAt,
  clearPartFirstSeenAt,
  clearAllPartFirstSeenAt,
} from "./parts"

// Messages
export {
  messagesFamily,
  setMessagesAtom,
  upsertMessageAtom,
  updateMessageAtom,
  removeMessageAtom,
  clearMessagesAtom,
} from "./messages"

// Sessions
export {
  currentSessionIdAtom,
  sessionsAtom,
  sessionStatusFamily,
  sessionDiffFamily,
  setCurrentSessionIdAtom,
  upsertSessionAtom,
  setSessionStatusAtom,
  setSessionErrorAtom,
  removeSessionAtom,
  setSessionsAtom,
  setSessionDiffAtom,
  type SessionInfo,
  type SessionStatus,
} from "./sessions"

// UI State (注意：sessionDiffFamily 和 setSessionDiffAtom 已在 sessions.ts 中定义)
export {
  clearSessionDiffAtom,
  permissionsFamily,
  addPermissionAtom,
  removePermissionAtom,
  questionsFamily,
  addQuestionAtom,
  removeQuestionAtom,
  type PermissionRequest,
  type QuestionRequest,
} from "./ui"

// Event Processor
export { processEvent, type SSEEvent } from "./event-processor"

// Event Batcher
export {
  createEventBatcher,
  getEventBatcher,
  disposeEventBatcher,
  enqueueEvent,
} from "./event-batcher"
