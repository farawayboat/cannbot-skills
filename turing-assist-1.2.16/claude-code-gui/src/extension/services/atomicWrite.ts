/**
 * atomicWrite - R4.5 M1 基础设施
 *
 * Tmp-then-rename 原子写，参考架构 §3.8。
 *
 * 语义：
 *   - 写入 `${target}.tmp.${pid}.${ts}`
 *   - 打开 fd + fsync 保证内容落盘
 *   - `fs.rename(tmp, target)` 原子替换（同文件系统内保证）
 *
 * 失败语义：
 *   - rename 前任何失败 → 旧 target 不变、临时文件可能残留（交给启动期 GC）
 *   - rename 成功后即 commit
 *
 * 使用场景：
 *   - per-team `.opencode-<team>-<channel>/opencode.json`
 *   - cannbot-manifest.json
 *   - ignore 文件等
 *
 * 不适用于：symlink 原子切换（见 atomicRelink，单独 helper）
 */

import * as fs from "fs/promises";
import * as path from "path";

export interface AtomicWriteOptions {
    /** 默认 "utf8"；传 null 写 Buffer 原样 */
    encoding?: BufferEncoding | null;
    /** 默认 0o644 */
    mode?: number;
}

/**
 * 原子写文本/二进制文件。
 *
 * @param target 目标绝对路径；调用方负责保证其父目录已存在
 * @param data string 或 Buffer
 */
export async function writeFileAtomic(
    target: string,
    data: string | Buffer,
    options: AtomicWriteOptions = {},
): Promise<void> {
    const encoding = options.encoding ?? "utf8";
    const mode = options.mode ?? 0o644;
    const tmp = `${target}.tmp.${process.pid}.${Date.now()}.${Math.random()
        .toString(36)
        .slice(2, 8)}`;
    let fh: fs.FileHandle | undefined;
    try {
        fh = await fs.open(tmp, "w", mode);
        if (typeof data === "string") {
            await fh.writeFile(data, { encoding });
        } else {
            await fh.writeFile(data);
        }
        // fsync 保证内容落盘后再 rename
        await fh.sync();
        await fh.close();
        fh = undefined;
        // rename 原子替换
        await fs.rename(tmp, target);
    } catch (err) {
        // 失败清理：关闭 fh + 删 tmp，不吞原错
        try {
            if (fh) await fh.close();
        } catch {
            /* ignore */
        }
        try {
            await fs.unlink(tmp);
        } catch {
            /* ignore */
        }
        throw err;
    }
}

/**
 * 原子 symlink relink —— R4.5 M1 SEC-06 "staging + rename" 方案。
 *
 * 问题：常规 `unlink + symlink` 有空窗口（unlink 成功后 symlink 之前）。
 * 期间 server 或工具若触发访问会读到 ENOENT。
 *
 * 方案：
 *   1. 在同父目录下先建一个新的 tmp symlink（指向 newTarget）
 *   2. `fs.rename(tmp, linkPath)` 原子替换原 symlink（POSIX 保证同一文件系统内原子）
 *   3. 旧 symlink 的 inode 在最后一个引用释放时自然 GC
 *
 * 兼容幂等：linkPath 不存在时直接新建；存在非 symlink 文件时 throw（避免误删用户文件）。
 *
 * @param linkPath 目标 symlink 的绝对路径
 * @param newTarget symlink 指向目标（可相对可绝对；保持 fs.symlink 原语义）
 */
export async function atomicRelink(
    linkPath: string,
    newTarget: string,
): Promise<void> {
    if (!path.isAbsolute(linkPath)) {
        throw new Error(`[atomicRelink] linkPath 必须为绝对路径: ${linkPath}`);
    }

    // 1. 若存在非 symlink 的实体文件/目录 → throw（避免覆写用户数据）
    let existingIsSymlink = false;
    try {
        const st = await fs.lstat(linkPath);
        if (st.isSymbolicLink()) {
            existingIsSymlink = true;
        } else {
            throw new Error(
                `[atomicRelink] ${linkPath} 存在且非 symlink；拒绝覆盖`,
            );
        }
    } catch (err: unknown) {
        const code = (err as NodeJS.ErrnoException)?.code;
        if (code !== "ENOENT") {
            // 非不存在 → 向上抛（包括上面人为抛的覆盖拒绝）
            throw err;
        }
    }

    // 2. 不存在 → 直接 symlink
    if (!existingIsSymlink) {
        await fs.symlink(newTarget, linkPath);
        return;
    }

    // 3. 已存在 symlink → staging rename 原子替换
    const parent = path.dirname(linkPath);
    const tmp = path.join(
        parent,
        `.${path.basename(linkPath)}.relink.${process.pid}.${Date.now()}.${Math.random()
            .toString(36)
            .slice(2, 8)}`,
    );
    try {
        await fs.symlink(newTarget, tmp);
        await fs.rename(tmp, linkPath); // POSIX 原子
    } catch (err) {
        try {
            await fs.unlink(tmp);
        } catch {
            /* ignore */
        }
        throw err;
    }
}
