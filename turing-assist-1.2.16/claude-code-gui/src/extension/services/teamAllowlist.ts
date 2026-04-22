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
 */

import * as fs from "fs/promises";
import * as os from "os";
import * as path from "path";

// ---------------------------------------------------------------------------
// 类型
// ---------------------------------------------------------------------------

/**
 * cannbot-manifest.json schema（init.sh L300-312 写入）
 * 仅声明本模块关心的字段；其他字段用 unknown 接纳以容忍 schema 扩展。
 */
export interface CannbotManifest {
    brand?: string;
    version?: string;
    team?: string;
    level?: string;
    tool?: string;
    installed_skills?: string[];
    installed_agents?: string[];
    [k: string]: unknown;
}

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

/**
 * computeAllowList 输出
 */
export interface AllowList {
    /** 用于 getSkills UI 过滤 + permission.skill */
    skillPatterns: string[];
    /** 用于 getAgents UI 过滤 + permission.task（控 subagent） */
    taskPatterns: string[];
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
// 纯函数
// ---------------------------------------------------------------------------

/**
 * 合并 team manifest 白名单与用户永久白名单。
 *
 * 行为表（见设计 §4）：
 *   | manifest | userAllow | 输出                                            |
 *   |----------|-----------|-------------------------------------------------|
 *   | null     | *         | `{skillPatterns:["*"], taskPatterns:["*"]}`     |
 *   | 有字段    | 有        | 两者并集去重                                      |
 *   | 字段缺失  | 有        | 仅 userAllow                                    |
 *   | 有       | null      | 仅 manifest                                     |
 *
 * 纯函数，易单测。
 */
export function computeAllowList(
    manifest: CannbotManifest | null,
    userAllow: UserAllowlist | null,
): AllowList {
    // 非 team 模式：完全放行，退化为现状
    if (!manifest) {
        return { skillPatterns: ["*"], taskPatterns: ["*"] };
    }

    const manifestSkills = manifest.installed_skills ?? [];
    const manifestAgents = manifest.installed_agents ?? [];
    const userSkills = userAllow?.skills ?? [];
    const userAgents = userAllow?.agents ?? [];

    // 坑 2（设计中已知风险）：manifest 有 installed_skills 但无 installed_agents
    // 会导致非 builtIn agent 全部消失。此处仅打 warn，不改变语义——交由 tester
    // 在验收时检查各 team manifest 字段完整性。
    if (manifest.installed_skills !== undefined && manifest.installed_agents === undefined) {
        console.warn(
            "[teamAllowlist] manifest 有 installed_skills 但缺 installed_agents；" +
                "非 builtIn agent 将被全部过滤（仅 user-allowlist.agents 可补救）。" +
                " team=",
            manifest.team,
        );
    }

    const skillPatterns = dedupe([...manifestSkills, ...userSkills]);
    const taskPatterns = dedupe([...manifestAgents, ...userAgents]);

    return { skillPatterns, taskPatterns };
}

/**
 * 判断 name 是否匹配 patterns 中任一 pattern。
 *
 * 语法（对齐 OpenCode permission.skill）：
 *   - "*"         → 匹配任何 name
 *   - "foo"       → 精确匹配
 *   - "foo-*"     → 前缀 glob
 *   - 其他含 "*"  → 通配（仅 `*` 转 `.*`，其余正则元字符转义）
 *
 * 非法 pattern（如构造 RegExp 失败）跳过 + warn，不影响其他 pattern。
 */
export function matchAny(name: string, patterns: string[]): boolean {
    for (const p of patterns) {
        if (!p) continue;
        if (p === "*") return true;
        if (p === name) return true;
        if (p.includes("*")) {
            try {
                const re = globToRegExp(p);
                if (re.test(name)) return true;
            } catch (e) {
                console.warn(`[teamAllowlist] 非法 pattern "${p}" 已跳过:`, e);
                continue;
            }
        }
    }
    return false;
}

// ---------------------------------------------------------------------------
// IO（带静默降级）
// ---------------------------------------------------------------------------

/**
 * 读 <cwd>/.opencode/cannbot-manifest.json。
 * 文件不存在（非 team 模式）→ 返回 null
 * JSON 坏 / 读失败 → warn + 返回 null（视同非 team）
 *
 * **入口归一化（ERR-20260422-001 治根）**：
 * init.sh 采集 `installed_agents` 时写入的是文件名形式（带 `.md`，如 "foo.md"），
 * 而 OpenCode server `agent.name` 与 `permission.task` key 都使用 agent id（不带 `.md`）。
 * 历史上归一化散落在每个消费端（getAgents 忘做、_writeTeamPermissions 自己做），
 * 导致 UI/server 语义不一致。现在在入口统一剥 `.md`：
 *   - `computeAllowList` 产出的 taskPatterns 永远是纯 agent id
 *   - 所有消费端（getAgents 匹配、_writeTeamPermissions 写 permission.task）直接用，无需再剥
 * `installed_skills` init.sh 采集时已经是裸 id，无需归一化。
 */
export async function readCannbotManifest(cwd: string): Promise<CannbotManifest | null> {
    if (!cwd) return null;
    const manifestPath = path.join(cwd, ".opencode", "cannbot-manifest.json");
    try {
        const raw = await fs.readFile(manifestPath, "utf-8");
        const parsed = JSON.parse(raw) as CannbotManifest;
        if (typeof parsed !== "object" || parsed === null) {
            console.warn("[teamAllowlist] cannbot-manifest.json 不是对象，视为非 team 模式:", manifestPath);
            return null;
        }
        // 入口归一化 installed_agents：剥 .md 后缀，让下游拿到的永远是 agent id。
        // 对幂等：多次调用或字段本就不带后缀，结果相同；非字符串 / 空串直接跳过。
        if (Array.isArray(parsed.installed_agents)) {
            parsed.installed_agents = parsed.installed_agents
                .filter((a): a is string => typeof a === "string" && a.length > 0)
                .map((a) => (a.endsWith(".md") ? a.slice(0, -3) : a));
        }
        return parsed;
    } catch (e: unknown) {
        if (isEnoent(e)) return null; // 正常：非 team 模式
        console.warn("[teamAllowlist] 读取 cannbot-manifest.json 失败（降级为非 team）:", manifestPath, e);
        return null;
    }
}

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

// ---------------------------------------------------------------------------
// 内部工具
// ---------------------------------------------------------------------------

function dedupe(arr: string[]): string[] {
    const seen = new Set<string>();
    const out: string[] = [];
    for (const x of arr) {
        if (typeof x !== "string" || !x) continue;
        if (seen.has(x)) continue;
        seen.add(x);
        out.push(x);
    }
    return out;
}

/**
 * 将 glob pattern 编译为 RegExp。
 * 仅支持 `*` 通配（匹配任意字符，含空字符串），对齐 OpenCode。
 * 其他正则元字符全部转义，确保 "foo.bar" 不会被当正则。
 */
function globToRegExp(pattern: string): RegExp {
    // 先转义所有正则元字符（含 "*"），再把转义后的 "\*" 换回 ".*"
    const escaped = pattern.replace(/[.+?^${}()|[\]\\*]/g, "\\$&");
    const regex = escaped.replace(/\\\*/g, ".*");
    return new RegExp("^" + regex + "$");
}

function isEnoent(e: unknown): boolean {
    return typeof e === "object" && e !== null && (e as { code?: string }).code === "ENOENT";
}
