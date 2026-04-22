/**
 * OpenCode 服务器进程 lockfile 管理
 *
 * 每个 VS Code 扩展宿主进程启动一个 opencode serve 子进程，写一份 lock 文件
 * 记录 { extensionPid, serverPid, port, startedAt, instanceId }。
 *
 * 在清理孤儿 server 时，只需扫描 lock 目录，检查 extensionPid 是否还活着——
 * 若已死则对其 serverPid 发 SIGKILL 并删除 lock。避免 `pkill -f opencode`
 * 这种广播式清理，防止一个窗口清掉其他窗口的 server 进程。
 */

import * as fs from "fs";
import * as os from "os";
import * as path from "path";

const LOCK_DIR = path.join(os.tmpdir(), "claude-code-gui", "locks");

export interface LockInfo {
    extensionPid: number;
    serverPid: number;
    port: number;
    startedAt: number;
    instanceId: string;
}

export interface OrphanLock extends LockInfo {
    lockPath: string;
}

/**
 * 检查指定 PID 的进程是否存活。
 * `process.kill(pid, 0)` 不真正发信号，只做权限/存在性检查：
 *  - ESRCH: 进程不存在
 *  - EPERM: 进程存在但无权限（仍视为存活，避免误杀）
 */
export function isProcessAlive(pid: number): boolean {
    if (!Number.isFinite(pid) || pid <= 0) {
        return false;
    }
    try {
        process.kill(pid, 0);
        return true;
    } catch (err) {
        const code = (err as NodeJS.ErrnoException).code;
        if (code === "EPERM") {
            return true;
        }
        return false;
    }
}

async function ensureLockDir(): Promise<void> {
    await fs.promises.mkdir(LOCK_DIR, { recursive: true });
}

function lockPathFor(extensionPid: number): string {
    return path.join(LOCK_DIR, `opencode-${extensionPid}.json`);
}

/**
 * 写入 lock 文件，startServer 成功 spawn 后调用。
 */
export async function writeLock(info: LockInfo): Promise<void> {
    await ensureLockDir();
    const tmp = path.join(LOCK_DIR, `.tmp-${info.extensionPid}-${Date.now()}`);
    const payload = JSON.stringify(info);
    await fs.promises.writeFile(tmp, payload, "utf-8");
    await fs.promises.rename(tmp, lockPathFor(info.extensionPid));
}

/**
 * 删除 lock 文件，child.once("exit") 或 shutdown 时调用。
 */
export async function removeLock(extensionPid: number): Promise<void> {
    const p = lockPathFor(extensionPid);
    try {
        await fs.promises.unlink(p);
    } catch (err) {
        if ((err as NodeJS.ErrnoException).code !== "ENOENT") {
            throw err;
        }
    }
}

/**
 * 读取自己的 lock（根据当前 process.pid）。
 */
export async function readOwnLock(extensionPid: number = process.pid): Promise<LockInfo | null> {
    try {
        const raw = await fs.promises.readFile(lockPathFor(extensionPid), "utf-8");
        return JSON.parse(raw) as LockInfo;
    } catch {
        return null;
    }
}

/**
 * 扫描所有 lock，返回 extensionPid 已死的孤儿 lock。
 */
export async function scanOrphanLocks(): Promise<OrphanLock[]> {
    let entries: string[];
    try {
        entries = await fs.promises.readdir(LOCK_DIR);
    } catch (err) {
        if ((err as NodeJS.ErrnoException).code === "ENOENT") {
            return [];
        }
        throw err;
    }

    const orphans: OrphanLock[] = [];
    for (const name of entries) {
        if (!name.startsWith("opencode-") || !name.endsWith(".json")) {
            continue;
        }
        const full = path.join(LOCK_DIR, name);
        let info: LockInfo;
        try {
            const raw = await fs.promises.readFile(full, "utf-8");
            info = JSON.parse(raw) as LockInfo;
        } catch {
            // 损坏的 lock 文件，删掉当垃圾
            try { await fs.promises.unlink(full); } catch { /* ignore */ }
            continue;
        }

        if (!isProcessAlive(info.extensionPid)) {
            orphans.push({ ...info, lockPath: full });
        }
    }
    return orphans;
}

/**
 * 列出所有 lock（包括自己的），供诊断/测试用。
 */
export async function listAllLocks(): Promise<Array<LockInfo & { lockPath: string }>> {
    let entries: string[];
    try {
        entries = await fs.promises.readdir(LOCK_DIR);
    } catch (err) {
        if ((err as NodeJS.ErrnoException).code === "ENOENT") {
            return [];
        }
        throw err;
    }
    const out: Array<LockInfo & { lockPath: string }> = [];
    for (const name of entries) {
        if (!name.startsWith("opencode-") || !name.endsWith(".json")) continue;
        const full = path.join(LOCK_DIR, name);
        try {
            const raw = await fs.promises.readFile(full, "utf-8");
            out.push({ ...(JSON.parse(raw) as LockInfo), lockPath: full });
        } catch { /* ignore corrupted */ }
    }
    return out;
}

/**
 * 删除指定 lock 文件（用于孤儿清理后调用）。
 */
export async function deleteLockFile(lockPath: string): Promise<void> {
    try {
        await fs.promises.unlink(lockPath);
    } catch (err) {
        if ((err as NodeJS.ErrnoException).code !== "ENOENT") {
            throw err;
        }
    }
}

export const LOCK_DIR_PATH = LOCK_DIR;
