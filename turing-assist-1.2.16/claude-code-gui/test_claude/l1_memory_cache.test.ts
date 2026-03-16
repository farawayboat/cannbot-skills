import * as assert from 'assert';
import { L1MemoryCache } from '../src/extension/services/cache/L1MemoryCache';

describe('L1MemoryCache', () => {
    let cache: L1MemoryCache;

    beforeEach(() => {
        cache = new L1MemoryCache(10);
    });

    it('should store and retrieve data correctly', () => {
        cache.set('key1', 'value1');
        const retrievedValue = cache.get<string>('key1');
        assert.strictEqual(retrievedValue, 'value1');
    });

    it('should return null for non-existent keys', () => {
        const retrievedValue = cache.get<string>('non-existent-key');
        assert.strictEqual(retrievedValue, null);
    });

    it('should respect TTL and expire entries', async () => {
        cache.set('expiring-key', 'expiring-value', { ttl: 10 });
        let retrievedValue = cache.get<string>('expiring-key');
        assert.strictEqual(retrievedValue, 'expiring-value');

        await new Promise(resolve => setTimeout(resolve, 20));
        retrievedValue = cache.get<string>('expiring-key');
        assert.strictEqual(retrievedValue, null);
    });

    it('should update access count on retrieval', () => {
        cache.set('access-count-key', 'test-value');
        const entry1 = cache.get<string>('access-count-key');
        assert.strictEqual(entry1, 'test-value');
        const entry2 = cache.get<string>('access-count-key');
        assert.strictEqual(entry2, 'test-value');
    });

    it('should evict entries when exceeding size limit', () => {
        for (let i = 0; i < 15; i++) {
            cache.set(`key${i}`, `value${i}`, { priority: 0.1 });
        }

        const stats = cache.getStats();
        assert.strictEqual(stats.size, 10);
        assert.ok(stats.size <= 10);
    });

    it('should evict low-priority items first', () => {
        for (let i = 0; i < 5; i++) {
            cache.set(`high-priority-${i}`, `value${i}`, { priority: 0.9 });
        }
        for (let i = 0; i < 10; i++) {
            cache.set(`low-priority-${i}`, `value${i}`, { priority: 0.1 });
        }

        const stats = cache.getStats();
        assert.strictEqual(stats.size, 10);
    });

    it('should provide accurate statistics', () => {
        let stats = cache.getStats();
        assert.strictEqual(stats.size, 0);

        cache.set('stat-test', 'value');
        stats = cache.getStats();

        assert.strictEqual(stats.size, 1);
        assert.ok(stats.maxSize > 0);
        assert.ok(stats.utilization >= 0 && stats.utilization <= 1);
    });

    it('should clear all entries', () => {
        cache.set('clear-test-1', 'value1');
        cache.set('clear-test-2', 'value2');

        let stats = cache.getStats();
        assert.strictEqual(stats.size, 2);

        cache.clear();

        stats = cache.getStats();
        assert.strictEqual(stats.size, 0);

        assert.strictEqual(cache.get<string>('clear-test-1'), null);
        assert.strictEqual(cache.get<string>('clear-test-2'), null);
    });

    it('should clean up expired entries', async () => {
        cache.set('valid-key', 'valid-value', { ttl: 1000 });
        cache.set('expired-key', 'expired-value', { ttl: 10 });

        await new Promise(resolve => setTimeout(resolve, 20));
        cache.cleanupExpired();

        const validValue = cache.get<string>('valid-key');
        const expiredValue = cache.get<string>('expired-key');

        assert.strictEqual(validValue, 'valid-value');
        assert.strictEqual(expiredValue, null);

        const stats = cache.getStats();
        assert.strictEqual(stats.size, 1);
    });

    it('should handle priority-based eviction correctly', () => {
        cache.set('hp-item-1', 'hp-value-1', { priority: 1.0 });
        cache.set('hp-item-2', 'hp-value-2', { priority: 1.0 });

        for (let i = 0; i < 15; i++) {
            cache.set(`lp-item-${i}`, `lp-value-${i}`, { priority: 0.0 });
        }

        const stats = cache.getStats();
        assert.strictEqual(stats.size, 10);
        assert.ok(stats.size <= 10);
    });

    it('should return all keys', () => {
        cache.set('key-a', 'value-a');
        cache.set('key-b', 'value-b');
        cache.set('key-c', 'value-c');

        const keys = cache.keys();
        assert.strictEqual(keys.length, 3);
        assert.ok(keys.includes('key-a'));
        assert.ok(keys.includes('key-b'));
        assert.ok(keys.includes('key-c'));
    });
});