import * as assert from 'assert';
import * as fs from 'fs/promises';
import * as path from 'path';
import { L2DiskCache } from '../src/extension/services/cache/L2DiskCache';

describe('L2DiskCache', () => {
    const testCacheDir = path.join(__dirname, 'temp-test-cache');
    let cache: L2DiskCache;

    beforeEach(async () => {
        await fs.mkdir(testCacheDir, { recursive: true });
        cache = new L2DiskCache(testCacheDir, 50);
    });

    afterEach(async () => {
        try {
            await fs.rm(testCacheDir, { recursive: true, force: true });
        } catch (error) {
        }
    });

    it('should store and retrieve data correctly', async () => {
        const key = 'test-key-1';
        const value = { data: 'test-value', metadata: { important: true } };

        await cache.set(key, value);
        const retrievedValue = await cache.get<typeof value>(key);

        assert.deepStrictEqual(retrievedValue, value);
    });

    it('should return null for non-existent keys', async () => {
        const retrievedValue = await cache.get<string>('non-existent-key');
        assert.strictEqual(retrievedValue, null);
    });

    it('should handle importance-based eviction', async () => {
        for (let i = 0; i < 3; i++) {
            await cache.set(`high-${i}`, { data: `value-${i}` }, { importance: 0.9 });
        }

        for (let i = 0; i < 10; i++) {
            await cache.set(`low-${i}`, { data: `value-${i}` }, { importance: 0.1 });
        }

        const highItem = await cache.get<{ data: string }>('high-0');
        assert.ok(highItem !== null);
    });

    it('should provide accurate statistics', async () => {
        let stats = cache.getStats();
        assert.strictEqual(stats.size, 0);

        await cache.set('test-key', { data: 'test-value' });
        stats = cache.getStats();

        assert.strictEqual(stats.size, 1);
        assert.ok(stats.maxSize > 0);
        assert.ok(stats.utilization >= 0 && stats.utilization <= 1);
    });

    it('should clear all entries', async () => {
        await cache.set('clear-test-1', { data: 'value1' });
        await cache.set('clear-test-2', { data: 'value2' });

        let stats = cache.getStats();
        assert.strictEqual(stats.size, 2);

        await cache.clear();

        stats = cache.getStats();
        assert.strictEqual(stats.size, 0);

        const item1 = await cache.get<{ data: string }>('clear-test-1');
        const item2 = await cache.get<{ data: string }>('clear-test-2');
        assert.strictEqual(item1, null);
        assert.strictEqual(item2, null);
    });

    it('should clean up expired entries', async () => {
        await cache.set('valid-key', { data: 'valid-value' }, { ttl: 1000 });
        await cache.set('expired-key', { data: 'expired-value' }, { ttl: 10 });

        await new Promise(resolve => setTimeout(resolve, 20));

        await cache.cleanupExpired();

        const validValue = await cache.get<{ data: string }>('valid-key');
        const expiredValue = await cache.get<{ data: string }>('expired-key');

        assert.ok(validValue !== null);
        assert.strictEqual(expiredValue, null);

        const stats = cache.getStats();
        assert.strictEqual(stats.size, 1);
    });

    it('should handle concurrent operations', async () => {
        const promises = [];
        for (let i = 0; i < 5; i++) {
            promises.push(cache.set(`concurrent-${i}`, { data: `value-${i}` }));
        }

        await Promise.all(promises);

        const stats = cache.getStats();
        assert.strictEqual(stats.size, 5);

        for (let i = 0; i < 5; i++) {
            const value = await cache.get<{ data: string }>(`concurrent-${i}`);
            assert.deepStrictEqual(value, { data: `value-${i}` });
        }
    });
});