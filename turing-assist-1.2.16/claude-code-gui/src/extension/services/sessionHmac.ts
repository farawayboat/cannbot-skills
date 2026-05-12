/**
 * sessionHmac - R4.5 M2 P0-2（架构 §3.7 SEC-05 的前端 XSS 防护）
 *
 * extension 活期 HMAC-SHA256：扩展启动生成 32-byte key（`crypto.randomBytes(32)`），
 * 进程生命周期内不变。前端 postMessage `switchSession` 必须附带 hmac；扩展侧验签。
 *
 * 防护目标：
 *   - 前端被 XSS 劫持后，即使劫持者拿到 postMessage 接口也不能伪造合法 sessionId
 *     （因为 key 只在扩展侧）
 *   - 时间戳 30s 窗口防重放
 *
 * 使用方式：
 *   - 扩展启动时调用 `generateSessionHmacKey()` 存到 service
 *   - 前端首次握手时扩展 postMessage 发送 key（唯一一次；用 transfer 语义）
 *   - 前端后续每次 switchSession 计算 `sign(key, sessionId, now)` 附在消息里
 *   - 扩展验签 `verify(key, sessionId, timestamp, hmac)`；超 30s 或不匹配 throw
 */

import * as crypto from "crypto";

export const SESSION_HMAC_ALGORITHM = "sha256";
export const SESSION_HMAC_WINDOW_MS = 30_000;
export const SESSION_HMAC_KEY_BYTES = 32;

/**
 * 生成 32 字节随机 HMAC key（扩展启动时调用一次）。
 * 返回 Buffer 而非 base64 —— extension 侧直接 HMAC 计算；序列化给前端时再 toString("base64")。
 */
export function generateSessionHmacKey(): Buffer {
    return crypto.randomBytes(SESSION_HMAC_KEY_BYTES);
}

/**
 * 签名 payload：`HMAC-SHA256(key, "${sessionId}:${timestamp}")`，返回 hex。
 * 格式化为 hex 而非 base64 —— webview <-> extension postMessage 的字符串对比友好。
 *
 * 纯函数，可被扩展侧 / 前端 subtle crypto port / 单测共用。
 */
export function signSessionSwitch(
    key: Buffer | Uint8Array,
    sessionId: string,
    timestamp: number,
): string {
    if (!sessionId || typeof sessionId !== "string") {
        throw new Error("[sessionHmac.sign] sessionId 必填");
    }
    if (!Number.isInteger(timestamp) || timestamp <= 0) {
        throw new Error("[sessionHmac.sign] timestamp 必须正整数（epoch ms）");
    }
    const mac = crypto.createHmac(SESSION_HMAC_ALGORITHM, key);
    mac.update(`${sessionId}:${timestamp}`);
    return mac.digest("hex");
}

/**
 * 验签 + 时间戳窗口校验。
 *
 * @returns true 合法；其他情况抛具体错误（不 silent false，方便排查）
 * @throws SessionHmacError（type-discriminated 错误码）
 */
export function verifySessionSwitch(
    key: Buffer | Uint8Array,
    sessionId: string,
    timestamp: number,
    hmac: string,
    now: number = Date.now(),
): true {
    if (!sessionId) throw new SessionHmacError("EMPTY_SESSION_ID");
    if (!Number.isInteger(timestamp) || timestamp <= 0) {
        throw new SessionHmacError("INVALID_TIMESTAMP");
    }
    if (typeof hmac !== "string" || hmac.length !== 64) {
        // sha256 hex = 64 chars
        throw new SessionHmacError("INVALID_HMAC_FORMAT");
    }
    const drift = now - timestamp;
    if (drift < -SESSION_HMAC_WINDOW_MS) {
        // 时间戳在未来（超出窗口）→ 可能时钟不同步或前端伪造
        throw new SessionHmacError("TIMESTAMP_FUTURE", { drift });
    }
    if (drift > SESSION_HMAC_WINDOW_MS) {
        throw new SessionHmacError("TIMESTAMP_EXPIRED", { drift });
    }
    const expected = signSessionSwitch(key, sessionId, timestamp);
    // 常量时间比较防 timing attack
    const a = Buffer.from(expected, "hex");
    const b = Buffer.from(hmac, "hex");
    if (a.length !== b.length) throw new SessionHmacError("INVALID_HMAC_LENGTH");
    if (!crypto.timingSafeEqual(a, b)) {
        throw new SessionHmacError("HMAC_MISMATCH");
    }
    return true;
}

/**
 * 语义化错误码——上层按 code 决定 log level / 是否 alert 用户。
 */
export class SessionHmacError extends Error {
    public readonly code:
        | "EMPTY_SESSION_ID"
        | "INVALID_TIMESTAMP"
        | "INVALID_HMAC_FORMAT"
        | "INVALID_HMAC_LENGTH"
        | "TIMESTAMP_FUTURE"
        | "TIMESTAMP_EXPIRED"
        | "HMAC_MISMATCH";
    public readonly details?: Record<string, unknown>;

    constructor(
        code: SessionHmacError["code"],
        details?: Record<string, unknown>,
    ) {
        super(`[SessionHmacError] ${code}${details ? ": " + JSON.stringify(details) : ""}`);
        this.code = code;
        this.details = details;
        this.name = "SessionHmacError";
    }
}
