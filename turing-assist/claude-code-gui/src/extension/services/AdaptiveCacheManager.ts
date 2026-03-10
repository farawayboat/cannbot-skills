/**
 * Adaptive Cache Manager
 *
 * Main cache manager that coordinates L1, L2, and L3 caches with adaptive sizing
 * and intelligent data flow between cache tiers.
 *
 * @module extension/services/AdaptiveCacheManager
 */

import { L1MemoryCache } from "./cache/L1MemoryCache";
import { L2DiskCache } from "./cache/L2DiskCache";
import { L3SummaryCache } from "./cache/L3SummaryCache";
import { CompressedContext } from "./ContextCompressor";
import * as os from "os";

/**
 * Configuration for the adaptive cache manager
 */
export interface AdaptiveCacheConfig {
    l1Size: number; // Size for L1 cache (number of entries)
    l2Size: number; // Size for L2 cache (MB)
    l3Size: number; // Size for L3 cache (number of entries)
    l1TTL: number; // TTL for L1 cache (milliseconds)
    l2TTL: number; // TTL for L2 cache (milliseconds)
    l3TTL: number; // TTL for L3 cache (milliseconds)
    maxMemoryThreshold: number; // Max memory usage percentage (0-100)
    adjustmentInterval: number; // Interval to adjust cache sizes (milliseconds)
}

/**
 * Cache tier types
 */
export type CacheTier = "L1" | "L2" | "L3";

/**
 * Statistics for the cache manager
 */
export interface CacheStats {
    l1: ReturnType<L1MemoryCache["getStats"]>;
    l2: ReturnType<L2DiskCache["getStats"]>;
    l3: ReturnType<L3SummaryCache["getStats"]>;
    systemMemoryUsage: number;
    effectiveL1Size: number;
    effectiveL2Size: number;
    effectiveL3Size: number;
}

/**
 * Main cache manager coordinating all cache tiers
 */
export class AdaptiveCacheManager {
    private l1Cache: L1MemoryCache;
    private l2Cache: L2DiskCache;
    private l3Cache: L3SummaryCache;
    private config: AdaptiveCacheConfig;
    private adjustmentIntervalId: NodeJS.Timeout | null = null;

    constructor(config?: Partial<AdaptiveCacheConfig>) {
        // Set default configuration
        this.config = {
            l1Size: config?.l1Size ?? 50,
            l2Size: config?.l2Size ?? 100, // 100MB
            l3Size: config?.l3Size ?? 200,
            l1TTL: config?.l1TTL ?? 300000, // 5 minutes
            l2TTL: config?.l2TTL ?? 3600000, // 1 hour
            l3TTL: config?.l3TTL ?? 7200000, // 2 hours
            maxMemoryThreshold: config?.maxMemoryThreshold ?? 80, // 80% of available memory
            adjustmentInterval: config?.adjustmentInterval ?? 30000, // 30 seconds
        };

        // Initialize cache tiers
        this.l1Cache = new L1MemoryCache(this.config.l1Size);
        this.l2Cache = new L2DiskCache(os.tmpdir() + "/claude-cache", this.config.l2Size);
        this.l3Cache = new L3SummaryCache(this.config.l3Size);
    }

    /**
     * Get data from cache tiers (L1 -> L2 -> L3)
     */
    async get<T>(key: string, tier?: CacheTier): Promise<T | null> {
        // If specific tier requested, check only that tier
        if (tier === "L1") {
            return this.l1Cache.get<T>(key);
        } else if (tier === "L2") {
            return await this.l2Cache.get<T>(key);
        } else if (tier === "L3") {
            return this.l3Cache.getCompressedContext(key) as T | null;
        }

        // Otherwise, check in order: L1 -> L2 -> L3
        let result = this.l1Cache.get<T>(key);
        if (result !== null) {
            return result;
        }

        result = await this.l2Cache.get<T>(key);
        if (result !== null) {
            // Promote to L1 cache for faster access next time
            this.l1Cache.set(key, result, { ttl: this.config.l1TTL });
            return result;
        }

        result = this.l3Cache.getCompressedContext(key) as T | null;
        if (result !== null) {
            // Promote to L2 cache for faster access next time
            await this.l2Cache.set(key, result, { ttl: this.config.l2TTL });
            return result;
        }

        return null;
    }

    /**
     * Set data in cache tiers (cascading to appropriate tier)
     */
    async set<T>(
        key: string,
        value: T,
        tier: CacheTier = "L1",
        importance?: number,
    ): Promise<void> {
        // Calculate importance if not provided (higher for more important data)
        const effectiveImportance = importance ?? this.calculateImportance(key, value);

        switch (tier) {
            case "L1":
                this.l1Cache.set(key, value, {
                    ttl: this.config.l1TTL,
                    priority: effectiveImportance,
                });
                break;
            case "L2":
                await this.l2Cache.set(key, value, {
                    ttl: this.config.l2TTL,
                    importance: effectiveImportance,
                });
                break;
            case "L3":
                if (typeof value === "object" && value !== null && "level" in value) {
                    this.l3Cache.storeCompressedContext(key, value as unknown as CompressedContext);
                }
                break;
        }
    }

    /**
     * Store conversation summary in L3 cache
     */
    storeSummary(key: string, summary: any): void {
        this.l3Cache.storeSummary(key, summary);
    }

    /**
     * Get compressed context from L3 cache
     */
    getCompressedContext(key: string): CompressedContext | null {
        return this.l3Cache.getCompressedContext(key);
    }

    /**
     * Calculate data importance for caching decisions
     */
    private calculateImportance<T>(key: string, value: T): number {
        // Simple importance calculation based on data characteristics
        let importance = 0.5; // Base importance

        // Boost for certain key patterns (session data, etc.)
        if (key.includes("session") || key.includes("conversation")) {
            importance += 0.2;
        }

        // Boost for structured data
        if (typeof value === "object" && value !== null) {
            importance += 0.1;

            // Boost for objects with code-related properties
            if ("code" in value || "files" in value || "context" in value) {
                importance += 0.2;
            }
        }

        // Clamp to valid range
        return Math.min(importance, 1.0);
    }

    /**
     * Start the cache size adjustment mechanism
     */
    startAdjustmentMechanism(): void {
        if (this.adjustmentIntervalId) {
            this.stopAdjustmentMechanism();
        }

        this.adjustmentIntervalId = setInterval(() => {
            this.adjustCacheSizes();
        }, this.config.adjustmentInterval);
    }

    /**
     * Stop the cache size adjustment mechanism
     */
    stopAdjustmentMechanism(): void {
        if (this.adjustmentIntervalId) {
            clearInterval(this.adjustmentIntervalId);
            this.adjustmentIntervalId = null;
        }
    }

    /**
     * Adjust cache sizes based on system resources and usage patterns
     */
    adjustCacheSizes(): void {
        const systemMemoryUsage = this.getSystemMemoryUsagePercentage();

        // If system memory usage is high, shrink caches
        if (systemMemoryUsage > this.config.maxMemoryThreshold) {
            // Reduce L1 cache size temporarily
            const newL1Size = Math.max(10, Math.floor(this.config.l1Size * 0.8));
            this.l1Cache = new L1MemoryCache(newL1Size);
            console.log(
                `[AdaptiveCacheManager] Reduced L1 cache size due to high memory usage (${systemMemoryUsage.toFixed(2)}%)`,
            );
        } else {
            // Otherwise, ensure cache sizes match configuration
            const currentL1Size = (this.l1Cache as any).maxSize; // Access private property
            if (currentL1Size !== this.config.l1Size) {
                this.l1Cache = new L1MemoryCache(this.config.l1Size);
            }
        }
    }

    /**
     * Get system memory usage percentage
     */
    private getSystemMemoryUsagePercentage(): number {
        const totalMemory = os.totalmem();
        const freeMemory = os.freemem();
        const usedMemory = totalMemory - freeMemory;
        return (usedMemory / totalMemory) * 100;
    }

    /**
     * Get comprehensive cache statistics
     */
    getStats(): CacheStats {
        return {
            l1: this.l1Cache.getStats(),
            l2: this.l2Cache.getStats(),
            l3: this.l3Cache.getStats(),
            systemMemoryUsage: this.getSystemMemoryUsagePercentage(),
            effectiveL1Size: (this.l1Cache as any).maxSize,
            effectiveL2Size: this.config.l2Size,
            effectiveL3Size: (this.l3Cache as any).maxSize,
        };
    }

    /**
     * Warm up cache with specific session IDs
     */
    async warmUpCache(sessionIds: string[]): Promise<void> {
        // In a real implementation, this would pre-populate the cache
        // with the most likely needed data for these sessions
        console.log(`[AdaptiveCacheManager] Warming up cache for ${sessionIds.length} sessions`);

        // Placeholder implementation - would typically prefetch data for these sessions
        for (const sessionId of sessionIds) {
            // Trigger a lookup to move frequently accessed items to faster tiers
            await this.get(`${sessionId}-context`);
        }
    }

    /**
     * Cleanup expired entries from all cache tiers
     */
    async cleanupExpired(): Promise<void> {
        this.l1Cache.cleanupExpired();
        await this.l2Cache.cleanupExpired();
        this.l3Cache.cleanupExpired();
    }

    /**
     * Clear all cache tiers
     */
    async clearAll(): Promise<void> {
        this.l1Cache.clear();
        await this.l2Cache.clear();
        this.l3Cache.clear();
    }

    /**
     * Get the cache configuration
     */
    getConfig(): AdaptiveCacheConfig {
        return { ...this.config };
    }

    /**
     * Update cache configuration dynamically
     */
    updateConfig(newConfig: Partial<AdaptiveCacheConfig>): void {
        this.config = { ...this.config, ...newConfig };

        // Reinitialize caches with new sizes
        this.l1Cache = new L1MemoryCache(this.config.l1Size);
        this.l2Cache = new L2DiskCache(os.tmpdir() + "/claude-cache", this.config.l2Size);
        this.l3Cache = new L3SummaryCache(this.config.l3Size);
    }
}
