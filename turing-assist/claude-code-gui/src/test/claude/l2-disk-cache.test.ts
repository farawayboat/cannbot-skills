import { describe, it, expect, beforeEach, afterEach } from "vitest";
import * as fs from "fs/promises";
import * as path from "path";
import { L2DiskCache } from "../../extension/services/cache/L2DiskCache";

describe("L2DiskCache", () => {
    const testCacheDir = path.join(__dirname, "temp-test-cache");
    let cache: L2DiskCache;

    beforeEach(async () => {
        await fs.mkdir(testCacheDir, { recursive: true });
        cache = new L2DiskCache(testCacheDir, 50);
    });

    afterEach(async () => {
        try {
            await fs.rm(testCacheDir, { recursive: true, force: true });
        } catch (error) {}
    });

    it("should store and retrieve data correctly", async () => {
        const key = "test-key-1";
        const value = { data: "test-value", metadata: { important: true } };

        await cache.set(key, value);
        const retrievedValue = await cache.get<typeof value>(key);

        expect(retrievedValue).toEqual(value);
    });

    it("should return null for non-existent keys", async () => {
        const retrievedValue = await cache.get<string>("non-existent-key");
        expect(retrievedValue).toBeNull();
    });

    it("should handle importance-based eviction", async () => {
        for (let i = 0; i < 3; i++) {
            await cache.set(`high-${i}`, { data: `value-${i}` }, { importance: 0.9 });
        }

        for (let i = 0; i < 10; i++) {
            await cache.set(`low-${i}`, { data: `value-${i}` }, { importance: 0.1 });
        }

        const highItem = await cache.get<{ data: string }>("high-0");
        expect(highItem).not.toBeNull();
    });

    it("should provide accurate statistics", async () => {
        let stats = cache.getStats();
        expect(stats.size).toBe(0);

        await cache.set("test-key", { data: "test-value" });
        stats = cache.getStats();

        expect(stats.size).toBeGreaterThan(0);
        expect(stats.maxSize).toBe(52428800);
        expect(stats.utilization).toBeGreaterThanOrEqual(0);
        expect(stats.utilization).toBeLessThanOrEqual(1);
    });

    it("should clear all entries", async () => {
        await cache.set("clear-test-1", { data: "value1" });
        await cache.set("clear-test-2", { data: "value2" });

        let stats = cache.getStats();
        expect(stats.size).toBeGreaterThan(0);

        await cache.clear();

        stats = cache.getStats();
        expect(stats.size).toBe(0);

        const item1 = await cache.get<{ data: string }>("clear-test-1");
        const item2 = await cache.get<{ data: string }>("clear-test-2");
        expect(item1).toBeNull();
        expect(item2).toBeNull();
    });

    it("should clean up expired entries", async () => {
        await cache.set("valid-key", { data: "valid-value" }, { ttl: 1000 });
        await cache.set("expired-key", { data: "expired-value" }, { ttl: 10 });

        await new Promise((resolve) => setTimeout(resolve, 20));

        await cache.cleanupExpired();

        const validValue = await cache.get<{ data: string }>("valid-key");
        const expiredValue = await cache.get<{ data: string }>("expired-key");

        expect(validValue).not.toBeNull();
        expect(expiredValue).toBeNull();
    });

    it("should handle concurrent operations", async () => {
        const promises: Promise<void>[] = [];
        for (let i = 0; i < 5; i++) {
            promises.push(cache.set(`concurrent-${i}`, { data: `value-${i}` }));
        }

        await Promise.all(promises);

        const stats = cache.getStats();
        expect(stats.size).toBeGreaterThan(0);

        for (let i = 0; i < 5; i++) {
            const value = await cache.get<{ data: string }>(`concurrent-${i}`);
            expect(value).toEqual({ data: `value-${i}` });
        }
    });
});
