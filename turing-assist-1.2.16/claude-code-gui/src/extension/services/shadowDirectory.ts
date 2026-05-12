/**
 * shadowDirectory - R4.5 M1 基础设施
 *
 * 管理 per-team sibling 配置目录 `<workDir>/.opencode-<teamName>-<channel>/` 的
 * 安全构造与校验。见架构稿：
 *   plan/会话并行/R4.5-架构设计.md §3.4（物理布局）+ §SEC-07（路径注入防御）
 *
 * 硬前提（来自 M0 实测 LRN-20260422-011）：
 *   - server 不做 realpath 归一，symlink path != realpath 会被视为不同 directory
 *   - path.resolve + startsWith 防不住 `..` 注入；必须 realpath 双校验
 */

import * as fs from "fs/promises";
import * as path from "path";

/**
 * channel 枚举（架构 §Q5 / §3.4）
 */
export type SessionChannel = "stable" | "latest" | "user";

const VALID_CHANNELS: readonly SessionChannel[] = ["stable", "latest", "user"];

/**
 * teamName 白名单正则（架构 §SEC-07 + M0 实测 Test 3 验证）
 *
 * 规则：
 *   - 开头：a-z, A-Z, 0-9（禁止 - 或 _ 开头，避免与隐藏文件约定混淆）
 *   - 后续：a-z, A-Z, 0-9, _, -
 *   - 长度：1-64
 *
 * 拦截：
 *   - `../evil` / `..` / `a/b`（路径分隔符）
 *   - `name with space`（空白）
 *   - `unicode-ⓔvil`（unicode 同形攻击）
 *   - 空串
 */
const TEAM_NAME_REGEX = /^[a-zA-Z0-9][a-zA-Z0-9_-]{0,63}$/;

/**
 * 校验 teamName 是否符合白名单正则。
 *
 * 纯函数，不访问文件系统。构造路径前调用；下游再做 realpath 双校验。
 *
 * @throws Error 若不匹配
 */
export function assertValidTeamName(teamName: string): void {
    if (typeof teamName !== "string" || teamName.length === 0) {
        throw new Error(
            `[shadowDirectory] invalid teamName: empty or non-string`,
        );
    }
    if (!TEAM_NAME_REGEX.test(teamName)) {
        throw new Error(
            `[shadowDirectory] invalid teamName: "${teamName}" 不匹配 ${TEAM_NAME_REGEX} ` +
            `(SEC-07 路径注入防御)`,
        );
    }
}

/**
 * 校验 channel 是否在枚举内。
 *
 * @throws Error 若非 stable/latest/user
 */
export function assertValidChannel(channel: string): asserts channel is SessionChannel {
    if (!VALID_CHANNELS.includes(channel as SessionChannel)) {
        throw new Error(
            `[shadowDirectory] invalid channel: "${channel}" 非 ${VALID_CHANNELS.join("|")}`,
        );
    }
}

/**
 * 构造 sibling 配置目录名。纯字符串拼接，不访问文件系统。
 *
 * 命名规则：`.opencode-<teamName>-<channel>/`
 *
 * 注意：此函数只生成**相对名**，不保证 <workDir> 拼接后安全。
 * 安全由下游 resolveTeamConfigDir + realpath 双校验保证。
 */
export function buildTeamConfigDirName(
    teamName: string,
    channel: SessionChannel,
): string {
    assertValidTeamName(teamName);
    assertValidChannel(channel);
    return `.opencode-${teamName}-${channel}`;
}

/**
 * 解析并校验 per-team 配置目录绝对路径。
 *
 * 流程（SEC-07 双栈防御）：
 *   1. 白名单正则校验 teamName / channel
 *   2. `path.join(workDirRealpath, .opencode-<teamName>-<channel>)`
 *   3. 确保拼接后 realpath 仍在 workDirRealpath 内部（通过 path.relative 判断）
 *
 * 注意：此函数**不**对 target 做 realpath（因为目录可能尚未创建）。
 * 仅做"父路径在 workDir 内部"的静态拼接检查。
 * 真正的 realpath 校验在 mkdir 后的 `verifyTeamConfigDirExists` 做。
 *
 * @param workDirRealpath 已经 realpath 归一化的 workspace 根路径
 * @returns 配置目录的绝对路径（未必已创建）
 */
export function resolveTeamConfigDir(
    workDirRealpath: string,
    teamName: string,
    channel: SessionChannel,
): string {
    if (!path.isAbsolute(workDirRealpath)) {
        throw new Error(
            `[shadowDirectory] workDirRealpath 必须为绝对路径: ${workDirRealpath}`,
        );
    }
    const dirName = buildTeamConfigDirName(teamName, channel);
    const target = path.join(workDirRealpath, dirName);
    // 静态防御：拼接后字符串路径不应含 `..` 片段
    // （buildTeamConfigDirName 已通过白名单拦 99%；此处是 defense-in-depth）
    const rel = path.relative(workDirRealpath, target);
    if (rel === "" || rel.startsWith("..") || path.isAbsolute(rel)) {
        throw new Error(
            `[shadowDirectory] resolveTeamConfigDir: 构造路径逃出 workDir: ` +
            `workDir=${workDirRealpath}, target=${target}, rel=${rel}`,
        );
    }
    return target;
}

/**
 * 对已创建的 target 目录做 realpath 校验。
 *
 * 流程：
 *   1. `fs.realpath(target)` —— symlink 解析
 *   2. `fs.realpath(workDir)` —— symlink 解析
 *   3. `path.relative` 判断 target 实体路径仍在 workDir 实体路径内部
 *
 * 用于防御：
 *   - 攻击者在 workDir 下提前放置 symlink `.opencode-<team>-<channel>` 指向 /etc
 *   - mkdir 后 realpath 会解析 symlink → 若指向外部会被检测
 *
 * @throws Error 若 realpath 后逃出 workDir
 */
export async function verifyTeamConfigDirRealpath(
    workDir: string,
    target: string,
): Promise<{ workDirRealpath: string; targetRealpath: string }> {
    let workDirRealpath: string;
    let targetRealpath: string;
    try {
        workDirRealpath = await fs.realpath(workDir);
    } catch (err: unknown) {
        throw new Error(
            `[shadowDirectory] realpath(workDir=${workDir}) 失败: ${
                err instanceof Error ? err.message : String(err)
            }`,
        );
    }
    try {
        targetRealpath = await fs.realpath(target);
    } catch (err: unknown) {
        throw new Error(
            `[shadowDirectory] realpath(target=${target}) 失败（目录未创建？）: ${
                err instanceof Error ? err.message : String(err)
            }`,
        );
    }
    const rel = path.relative(workDirRealpath, targetRealpath);
    if (rel === "" || rel.startsWith("..") || path.isAbsolute(rel)) {
        throw new Error(
            `[shadowDirectory] SEC-07 realpath 校验失败: ` +
            `target realpath ${targetRealpath} 不在 workDir realpath ${workDirRealpath} 内部 (rel=${rel})`,
        );
    }
    return { workDirRealpath, targetRealpath };
}

/**
 * 完整的"安全创建 team 配置目录"入口（推荐用法）。
 *
 * 顺序：正则校验 → 拼接 → mkdir → realpath 双校验。
 * 任一环节失败直接 throw，不留半成品。
 *
 * @returns 目录的 realpath（不是原始 join 结果）
 */
export async function ensureTeamConfigDir(
    workDir: string,
    teamName: string,
    channel: SessionChannel,
): Promise<string> {
    // 1. realpath workDir 先（SEC-09 硬前提：所有 directory 参数先 realpath）
    const workDirRealpath = await fs.realpath(workDir);
    // 2. 构造 target（内含正则校验 + 静态 relative 防御）
    const target = resolveTeamConfigDir(workDirRealpath, teamName, channel);
    // 3. 幂等创建
    await fs.mkdir(target, { recursive: true });
    // 4. realpath 双校验
    const { targetRealpath } = await verifyTeamConfigDirRealpath(
        workDirRealpath,
        target,
    );
    return targetRealpath;
}
