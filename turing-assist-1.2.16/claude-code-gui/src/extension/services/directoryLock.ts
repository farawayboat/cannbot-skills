/**
 * directoryLock - R4.5 M1 基础设施
 *
 * 进程内 per-workDir 互斥锁。架构 §3.6：
 *   - 用户快速连续切 tab A → B → A 时，两次 switchDirectory 交错 → symlink 中间态
 *   - 方案：Map<workDir, Promise> 链式串行
 *   - 粒度：按 workDir（等价 sessionDirectory）
 *   - 不同 workspace（多窗口）互不阻塞
 *
 * 线程模型：VS Code extension host 单线程事件循环。
 * 多条异步任务竞争时，通过 await prev 串行。
 */

export class DirectoryMutex {
    private readonly _locks: Map<string, Promise<unknown>> = new Map();

    /**
     * 以 workDir 为粒度串行化 fn。
     *
     * 正确性：
     *   - prev 是上一次调用的 promise；next 是本次将要写入 Map 的 promise
     *   - 内部先 await prev（等待排队）再执行 fn；finally release
     *   - 若本次 fn 抛错，仅影响本次调用；Map 仍前进到下一个等待者
     *
     * 注意：workDir 应该是 realpath 归一后的字符串（SEC-09 硬前提）。
     * 本类不做归一化，上游必须保证。
     */
    async withLock<T>(workDir: string, fn: () => Promise<T>): Promise<T> {
        const prev = this._locks.get(workDir);
        let release!: () => void;
        const next = new Promise<void>((resolve) => {
            release = resolve;
        });
        // 当前最新的 tail 是 next（prev.then next 会在 prev 完成后被 await 的那一刻接棒）
        const currentTail = prev ? prev.then(() => next) : next;
        this._locks.set(workDir, currentTail);
        try {
            if (prev) await prev.catch(() => {}); // 不让前一个的错影响本次排队
            return await fn();
        } finally {
            release();
            // 清理：若本次即 Map 当前 tail，则删除；否则说明后面又有人排队，让它继续
            if (this._locks.get(workDir) === currentTail) {
                this._locks.delete(workDir);
            }
        }
    }

    /** 测试用：当前持有的锁数量 */
    size(): number {
        return this._locks.size;
    }

    /** 测试用：清空所有锁（仅 teardown 时用） */
    clear(): void {
        this._locks.clear();
    }
}
