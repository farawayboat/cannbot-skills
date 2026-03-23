/**
 * Jotai Store Setup
 * 提供全局 store 访问，用于在非 React 代码中写入 atoms
 * 参照 palot 的 atoms/store.ts
 */

import { createStore } from "jotai"

/** 全局 Jotai store 实例 */
export const appStore = createStore()
