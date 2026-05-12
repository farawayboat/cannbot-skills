/**
 * Team 白名单解析工具
 *
 * 单一事实源：给 getSkills / getAgents（应用层 UI 过滤）
 * 和 enterTeamMode（写 .opencode/opencode.json 的 permission.skill/task）共用。
 *
 * 设计决策参见 plan/skill-platform/实施-改动3-设计.md（2026-04-22，Lead 拍板）：
 *   - user-allowlist 路径：~/.config/cannbot/user-allowlist.json
 *   - pattern 语法：仅 `*` glob（对齐 OpenCode permission.skill 语义）
 *   - 损坏 JSON / 文件不存在：静默降级，不抛不阻塞 team 进入
 *   - 非 team 模式（manifest=null）：返回 `["*"]` 放行一切
 *
 * V2: SDK directory parameter (per-team client) provides isolation.
 * Only user-facing allowlist read/write operations remain.
 */

import * as fs from "fs/promises";
import * as os from "os";
import * as path from "path";

// ---------------------------------------------------------------------------
// 类型
// ---------------------------------------------------------------------------

/**
 * ~/.config/cannbot/user-allowlist.json schema
 * 用户永久白名单：跨 team 跨 workspace。
 * 阶段一仅支持手动编辑（无 UI）。
 */
export interface UserAllowlist {
    version: number;
    skills?: string[];
    agents?: string[];
    updated_at?: string;
}

// ---------------------------------------------------------------------------
// 常量
// ---------------------------------------------------------------------------

/**
 * 用户永久白名单文件绝对路径
 * 与 developer-1 的 permission 写入复用同一常量，避免路径不一致。
 */
export function getUserAllowlistPath(): string {
    return path.join(os.homedir(), ".config", "cannbot", "user-allowlist.json");
}

// ---------------------------------------------------------------------------
// IO（带静默降级）
// ---------------------------------------------------------------------------

/**
 * 读 ~/.config/cannbot/user-allowlist.json。
 * 文件不存在 → 返回 null（首次合理）
 * JSON 坏 / version≠1 / schema 错 → warn + 返回 null（不抛、不阻塞 team 进入）
 */
export async function readUserAllowlist(): Promise<UserAllowlist | null> {
    const allowlistPath = getUserAllowlistPath();
    try {
        const raw = await fs.readFile(allowlistPath, "utf-8");
        const parsed = JSON.parse(raw);
        if (typeof parsed !== "object" || parsed === null) {
            console.warn("[teamAllowlist] user-allowlist.json 不是对象，忽略:", allowlistPath);
            return null;
        }
        const allow = parsed as Partial<UserAllowlist>;
        if (allow.version !== 1) {
            console.warn(
                `[teamAllowlist] user-allowlist.json version=${allow.version}，期望 1；忽略:`,
                allowlistPath,
            );
            return null;
        }
        return {
            version: 1,
            skills: Array.isArray(allow.skills) ? allow.skills.filter((s): s is string => typeof s === "string") : [],
            agents: Array.isArray(allow.agents) ? allow.agents.filter((s): s is string => typeof s === "string") : [],
            updated_at: typeof allow.updated_at === "string" ? allow.updated_at : undefined,
        };
    } catch (e: unknown) {
        if (isEnoent(e)) return null; // 正常：用户未配置
        console.warn("[teamAllowlist] 读取 user-allowlist.json 失败（降级为空白名单）:", allowlistPath, e);
        return null;
    }
}

/**
 * 写 ~/.config/cannbot/user-allowlist.json。
 * 原子写入：先写 .tmp 再 rename。
 */
export async function writeUserAllowlist(allow: UserAllowlist): Promise<void> {
    const allowlistPath = getUserAllowlistPath();
    try {
        await fs.mkdir(path.dirname(allowlistPath), { recursive: true });
    } catch {
        // 目录可能已存在
    }
    const tmpPath = allowlistPath + ".tmp";
    const content = JSON.stringify(
        { ...allow, updated_at: new Date().toISOString() },
        null,
        2,
    );
    await fs.writeFile(tmpPath, content, "utf-8");
    await fs.rename(tmpPath, allowlistPath);
}

// ---------------------------------------------------------------------------
// 内部工具
// ---------------------------------------------------------------------------

function isEnoent(e: unknown): boolean {
    return typeof e === "object" && e !== null && (e as { code?: string }).code === "ENOENT";
}
