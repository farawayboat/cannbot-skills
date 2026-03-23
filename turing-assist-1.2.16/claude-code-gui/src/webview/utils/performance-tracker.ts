/**
 * Performance Tracker - 性能追踪工具
 *
 * 用于测量和诊断 OpenCode 模式的性能瓶颈
 * 帮助定位消息发送、流式输出、渲染等各阶段的耗时
 *
 * @module utils/performance-tracker
 */

// ============================================================
// Types
// ============================================================

interface PerformanceMark {
    label: string;
    startTime: number;
    endTime?: number;
    duration?: number;
    metadata?: Record<string, unknown>;
}

interface PerformanceMetric {
    label: string;
    count: number;
    totalTime: number;
    avgTime: number;
    minTime: number;
    maxTime: number;
}

// ============================================================
// Constants
// ============================================================

/** 是否启用性能追踪（仅在开发模式或显式启用时） */
const ENABLED =
    process.env.NODE_ENV === "development" ||
    (typeof localStorage !== "undefined" && localStorage.getItem("opencode_perf_debug") === "true");

// ============================================================
// Performance Tracker Class
// ============================================================

/**
 * 性能追踪器
 *
 * 使用方法：
 * ```typescript
 * // 开始计时
 * const tracker = PerformanceTracker.start("message-send");
 *
 * // ... 执行操作 ...
 *
 * // 结束计时并输出结果
 * tracker.end();
 *
 * // 或者使用快捷方法
 * PerformanceTracker.measure("render", () => {
 *     // 渲染逻辑
 * });
 * ```
 */
export class PerformanceTracker {
    private static marks = new Map<string, PerformanceMark>();
    private static metrics = new Map<string, number[]>();

    /**
     * 开始性能计时
     * @param label 计时标签
     * @param metadata 可选的元数据
     */
    static start(label: string, metadata?: Record<string, unknown>): PerformanceTracker {
        if (!ENABLED) {
            return new PerformanceTracker(label);
        }

        const mark: PerformanceMark = {
            label,
            startTime: performance.now(),
            metadata,
        };

        PerformanceTracker.marks.set(label, mark);
        console.debug(`[Perf] ⏱️ START: ${label}`, metadata || "");

        return new PerformanceTracker(label);
    }

    /**
     * 结束性能计时
     * @param label 计时标签（如果未提供则使用构造时的标签）
     */
    end(label?: string): number {
        const finalLabel = label || this.label;
        if (!ENABLED) {
            return 0;
        }

        const mark = PerformanceTracker.marks.get(finalLabel);
        if (!mark) {
            console.warn(`[Perf] ⚠️ No mark found for: ${finalLabel}`);
            return 0;
        }

        const endTime = performance.now();
        const duration = endTime - mark.startTime;

        mark.endTime = endTime;
        mark.duration = duration;

        // 记录到指标收集器
        const metrics = PerformanceTracker.metrics.get(finalLabel) || [];
        metrics.push(duration);
        PerformanceTracker.metrics.set(finalLabel, metrics);

        console.debug(
            `[Perf] ✅ END: ${finalLabel} - ${duration.toFixed(2)}ms`,
            mark.metadata || ""
        );

        // 清理 mark
        PerformanceTracker.marks.delete(finalLabel);

        return duration;
    }

    /**
     * 测量同步函数的执行时间
     */
    static measure<T>(label: string, fn: () => T): T {
        if (!ENABLED) {
            return fn();
        }

        const tracker = PerformanceTracker.start(label);
        try {
            return fn();
        } finally {
            tracker.end();
        }
    }

    /**
     * 测量异步函数的执行时间
     */
    static async measureAsync<T>(label: string, fn: () => Promise<T>): Promise<T> {
        if (!ENABLED) {
            return fn();
        }

        const tracker = PerformanceTracker.start(label);
        try {
            return await fn();
        } finally {
            tracker.end();
        }
    }

    /**
     * 获取性能指标摘要
     */
    static getMetrics(): Map<string, PerformanceMetric> {
        const result = new Map<string, PerformanceMetric>();

        PerformanceTracker.metrics.forEach((times, label) => {
            const count = times.length;
            const totalTime = times.reduce((sum, t) => sum + t, 0);
            const avgTime = totalTime / count;
            const minTime = Math.min(...times);
            const maxTime = Math.max(...times);

            result.set(label, {
                label,
                count,
                totalTime,
                avgTime,
                minTime,
                maxTime,
            });
        });

        return result;
    }

    /**
     * 打印性能指标摘要
     */
    static printSummary(): void {
        if (!ENABLED) {
            return;
        }

        console.group("[Perf] 📊 Performance Summary");

        const metrics = PerformanceTracker.getMetrics();
        metrics.forEach((metric) => {
            console.debug(
                `[Perf] ${metric.label}: ` +
                    `count=${metric.count}, ` +
                    `total=${metric.totalTime.toFixed(2)}ms, ` +
                    `avg=${metric.avgTime.toFixed(2)}ms, ` +
                    `min=${metric.minTime.toFixed(2)}ms, ` +
                    `max=${metric.maxTime.toFixed(2)}ms`
            );
        });

        console.groupEnd();
    }

    /**
     * 清除所有性能指标
     */
    static clearMetrics(): void {
        PerformanceTracker.metrics.clear();
        PerformanceTracker.marks.clear();
    }

    /**
     * 启用性能追踪（运行时）
     */
    static enable(): void {
        if (typeof localStorage !== "undefined") {
            localStorage.setItem("opencode_perf_debug", "true");
        }
    }

    /**
     * 禁用性能追踪（运行时）
     */
    static disable(): void {
        if (typeof localStorage !== "undefined") {
            localStorage.removeItem("opencode_perf_debug");
        }
        PerformanceTracker.clearMetrics();
    }

    /**
     * 检查是否启用
     */
    static isEnabled(): boolean {
        return ENABLED;
    }

    // ============================================================
    // Instance Members
    // ============================================================

    private constructor(private readonly label: string) {}
}

// ============================================================
// Convenience Functions
// ============================================================

/**
 * 快速开始性能计时
 */
export function perfStart(label: string, metadata?: Record<string, unknown>): PerformanceTracker {
    return PerformanceTracker.start(label, metadata);
}

/**
 * 快速结束性能计时
 */
export function perfEnd(label: string): number {
    const mark = PerformanceTracker["marks"].get(label);
    if (!mark) {
        return 0;
    }
    // Use the tracker instance that was created by perfStart
    const tracker = Object.create(PerformanceTracker.prototype) as PerformanceTracker;
    (tracker as any).label = label;
    return tracker.end(label);
}

/**
 * 测量同步函数执行时间
 */
export function perfMeasure<T>(label: string, fn: () => T): T {
    return PerformanceTracker.measure(label, fn);
}

/**
 * 测量异步函数执行时间
 */
export function perfMeasureAsync<T>(label: string, fn: () => Promise<T>): Promise<T> {
    return PerformanceTracker.measureAsync(label, fn);
}

export default PerformanceTracker;
