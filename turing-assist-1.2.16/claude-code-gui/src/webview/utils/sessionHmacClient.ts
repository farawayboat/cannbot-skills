/**
 * Session HMAC Client (webview 端)
 *
 * R4.5 M3-6：前端计算 switchSession 请求的 HMAC-SHA256 签名，
 * 配合扩展侧 `sessionHmac.ts` 的 `verifySessionSwitch` 使用。
 *
 * 算法契约：HMAC-SHA256(key, "${sessionId}:${timestamp}") → hex 64 字符
 * 对齐扩展侧 `signSessionSwitch` 的实现；任何格式调整需两侧同步。
 *
 * Key 生命周期：
 *   - 扩展启动时 crypto.randomBytes(32) 一次性生成；进程活期不变
 *   - 前端第一次握手 postMessage({type:"getSessionHmacKey"}) → 扩展回 {type:"sessionHmacKey",keyBase64}
 *   - 前端缓存 CryptoKey 到内存（不持久化）；每次 switchSession 计算 hmac
 *
 * @module utils/sessionHmacClient
 */

let _cryptoKey: CryptoKey | null = null;
let _importPromise: Promise<CryptoKey> | null = null;

/**
 * 把 base64 字符串转成 ArrayBuffer。
 * 故意不依赖 Buffer polyfill（webview 环境运行时无 Node Buffer）。
 */
function base64ToArrayBuffer(base64: string): ArrayBuffer {
    const binary = atob(base64);
    const len = binary.length;
    const bytes = new Uint8Array(len);
    for (let i = 0; i < len; i++) {
        bytes[i] = binary.charCodeAt(i);
    }
    return bytes.buffer;
}

/**
 * Uint8Array → hex 字符串（lower-case）。
 */
function bytesToHex(bytes: Uint8Array): string {
    let hex = "";
    for (let i = 0; i < bytes.length; i++) {
        const b = bytes[i];
        hex += (b < 16 ? "0" : "") + b.toString(16);
    }
    return hex;
}

/**
 * 缓存扩展推送的 HMAC key（base64 形式）。
 * 调用时机：收到 `{type:"sessionHmacKey", keyBase64}` 消息后。
 */
export async function cacheSessionHmacKey(keyBase64: string): Promise<void> {
    if (!keyBase64) {
        throw new Error("[sessionHmacClient] keyBase64 为空");
    }
    const buf = base64ToArrayBuffer(keyBase64);
    _importPromise = crypto.subtle.importKey(
        "raw",
        buf,
        { name: "HMAC", hash: "SHA-256" },
        false, // non-extractable
        ["sign"],
    );
    _cryptoKey = await _importPromise;
}

/**
 * 清除已缓存的 HMAC key（测试用 / 处理 webview reload）。
 */
export function clearSessionHmacKey(): void {
    _cryptoKey = null;
    _importPromise = null;
}

/**
 * 是否已有可用 key。
 */
export function hasSessionHmacKey(): boolean {
    return _cryptoKey !== null;
}

/**
 * 计算 `HMAC-SHA256(key, "${sessionId}:${timestamp}")` 的 hex 字符串。
 * 无 key 时 throw。
 */
export async function signSessionSwitchClient(
    sessionId: string,
    timestamp: number,
): Promise<string> {
    if (!sessionId) {
        throw new Error("[sessionHmacClient] sessionId 必填");
    }
    if (!Number.isInteger(timestamp) || timestamp <= 0) {
        throw new Error("[sessionHmacClient] timestamp 必须正整数");
    }
    if (!_cryptoKey) {
        // 等待正在进行中的 importKey（避免竞态）
        if (_importPromise) {
            _cryptoKey = await _importPromise;
        } else {
            throw new Error("[sessionHmacClient] HMAC key 尚未握手，无法签名");
        }
    }
    const payload = new TextEncoder().encode(`${sessionId}:${timestamp}`);
    const sigBuf = await crypto.subtle.sign("HMAC", _cryptoKey, payload);
    return bytesToHex(new Uint8Array(sigBuf));
}
