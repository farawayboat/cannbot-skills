/**
 * Audit Log Writer
 *
 * R4.5 M4：user-allowlist 变更审计日志。
 * JSON-Lines 格式，每行一条：{timestamp, action, pattern, scope, ...}
 * 文件路径：~/.config/cannbot/audit.log
 *
 * @module services/auditLog
 */

import * as fs from "fs/promises";
import * as os from "os";
import * as path from "path";

/** 审计日志事件类型 */
export type AuditAction =
    | "allowlist_add"
    | "allowlist_remove"
    | "allowlist_pin"
    | "allowlist_unpin"
    | "allowlist_migrate"
    | "allowlist_clear";

/** 审计日志条目 */
export interface AuditLogEntry {
    /** 时间戳（ISO 8601） */
    timestamp: string;
    /** 操作类型 */
    action: AuditAction;
    /** pattern（skill 或 agent 名称/通配符） */
    pattern?: string;
    /** 作用域（"skill" | "agent"） */
    scope?: string;
    /** 触发者（"user" | "extension" | "migration"） */
    triggeredBy?: string;
    /** 可选备注 */
    note?: string;
}

let _logPath: string | null = null;

/** 审计日志文件绝对路径 */
export function getAuditLogPath(): string {
    if (!_logPath) {
        _logPath = path.join(os.homedir(), ".config", "cannbot", "audit.log");
    }
    return _logPath;
}

/**
 * 写入一条审计日志（JSON-Lines 追加模式）。
 * 失败静默降级（不阻塞主流程）。
 */
export async function writeAuditLog(entry: Omit<AuditLogEntry, "timestamp">): Promise<void> {
    const fullEntry: AuditLogEntry = {
        ...entry,
        timestamp: new Date().toISOString(),
    };
    const line = JSON.stringify(fullEntry) + "\n";
    const logPath = getAuditLogPath();
    try {
        await fs.mkdir(path.dirname(logPath), { recursive: true });
        await fs.appendFile(logPath, line, "utf-8");
    } catch (err) {
        console.warn("[AuditLog] 写入审计日志失败（非致命）:", err);
    }
}

/**
 * 读取最近 N 条审计日志。
 */
export async function readRecentAuditLogs(limit = 50): Promise<AuditLogEntry[]> {
    const logPath = getAuditLogPath();
    try {
        const content = await fs.readFile(logPath, "utf-8");
        const lines = content.trim().split("\n").filter(Boolean);
        const entries: AuditLogEntry[] = [];
        // 从后往前读最近 N 条
        for (let i = lines.length - 1; i >= 0 && entries.length < limit; i--) {
            try {
                entries.unshift(JSON.parse(lines[i]));
            } catch {
                // 跳过坏行
            }
        }
        return entries;
    } catch {
        // 文件不存在或读不到
        return [];
    }
}
