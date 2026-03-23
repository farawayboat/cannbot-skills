/**
 * Connection Atoms - 连接状态管理
 * 使用 Jotai 管理连接状态
 * 参照 palot 的 atoms/connection.ts
 */

import { atom } from "jotai"
import { OpenCodeConnectionStatus } from "../../shared/types/session"

// ============================================================
// Connection State Atoms
// ============================================================

/** 服务器 URL */
export const serverUrlAtom = atom<string | null>(null)

/** 认证 header（用于远程服务器） */
export const authHeaderAtom = atom<string | null>(null)

/** 连接状态 */
export const connectionStatusAtom = atom<OpenCodeConnectionStatus>(
  OpenCodeConnectionStatus.DISCONNECTED
)

/** 是否已连接到服务器 */
export const serverConnectedAtom = atom(false)

// ============================================================
// Action Atoms
// ============================================================

/** 设置服务器 URL */
export const setServerUrlAtom = atom(null, (_get, set, url: string | null) => {
  set(serverUrlAtom, url)
})

/** 设置连接状态 */
export const setConnectionStatusAtom = atom(
  null,
  (_get, set, status: OpenCodeConnectionStatus) => {
    set(connectionStatusAtom, status)
  }
)

/** 设置服务器连接状态 */
export const setServerConnectedAtom = atom(null, (_get, set, connected: boolean) => {
  set(serverConnectedAtom, connected)
})
