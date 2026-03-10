/**
 * Comprehensive test suite for Claude Code GUI's enhanced session management and caching systems
 * Validates the implementation of session state synchronization and advanced caching strategies.
 */

import * as assert from 'assert';
import { SessionStateManager } from '../src/extension/services/SessionStateManager';
import { SessionSyncMiddleware } from '../src/extension/services/SessionSyncMiddleware';
import { L1MemoryCache } from '../src/extension/services/cache/L1MemoryCache';
import { L2DiskCache } from '../src/extension/services/cache/L2DiskCache';
import { L3SummaryCache } from '../src/extension/services/cache/L3SummaryCache';
import { AdaptiveCacheManager } from '../src/extension/services/AdaptiveCacheManager';
import * as os from 'os';
import * as path from 'path';

describe('Enhanced Session Management and Caching Systems', () => {
    describe('SessionStateManager', () => {
        let sessionManager: SessionStateManager;

        beforeEach(() => {
            sessionManager = new SessionStateManager();
        });

        afterEach(() => {
            // Cleanup after each test
            const allSessionIds = Array.from((sessionManager as any).sessions.keys());
            allSessionIds.forEach(id => sessionManager.clearSession(id));
        });

        it('should register a new session', () => {
            sessionManager.registerSession('test-session-1', 'process-instance-1');

            const state = sessionManager.getSessionState('test-session-1');
            assert.ok(state);
            assert.strictEqual(state!.sessionId, 'test-session-1');
            assert.strictEqual(state!.processInstanceId, 'process-instance-1');
            assert.strictEqual(state!.status, 'idle');
        });

        it('should update session state', () => {
            sessionManager.registerSession('test-session-2', 'process-instance-1');

            sessionManager.updateSessionState('test-session-2', {
                status: 'processing',
                contextTokens: 500
            });

            const state = sessionManager.getSessionState('test-session-2');
            assert.ok(state);
            assert.strictEqual(state!.status, 'processing');
            assert.strictEqual(state!.contextTokens, 500);
        });

        it('should handle session restoration', async () => {
            sessionManager.registerSession('test-session-3', 'process-instance-1');

            const result = await sessionManager.restoreSession('test-session-3');
            assert.strictEqual(result, true);
        });

        it('should clean up stale sessions', () => {
            sessionManager.registerSession('stale-session', 'process-instance-1');

            // Manually manipulate the lastUpdated time to make it stale
            const session = (sessionManager as any).sessions.get('stale-session');
            if (session) {
                session.lastUpdated = Date.now() - 40 * 60 * 1000; // 40 minutes ago
                (sessionManager as any).sessions.set('stale-session', session);
            }

            sessionManager.cleanupStaleSessions(30 * 60 * 1000); // 30 minutes timeout

            const state = sessionManager.getSessionState('stale-session');
            assert.strictEqual(state, null);
        });
    });

    describe('SessionSyncMiddleware', () => {
        let sessionManager: SessionStateManager;
        let syncMiddleware: SessionSyncMiddleware;

        beforeEach(() => {
            sessionManager = new SessionStateManager();
            syncMiddleware = new SessionSyncMiddleware(sessionManager);
        });

        afterEach(() => {
            // Cleanup after each test
            const allSessionIds = Array.from((sessionManager as any).sessions.keys());
            allSessionIds.forEach(id => sessionManager.clearSession(id));
        });

        it('should intercept and synchronize session updates', async () => {
            sessionManager.registerSession('sync-test-1', 'process-1');

            await syncMiddleware.interceptSessionUpdate('sync-test-1', {
                status: 'processing',
                contextTokens: 750
            });

            const state = sessionManager.getSessionState('sync-test-1');
            assert.ok(state);
            assert.strictEqual(state!.status, 'processing');
            assert.strictEqual(state!.contextTokens, 750);
        });

        it('should handle session migration', async () => {
            sessionManager.registerSession('migration-test', 'process-1');

            await syncMiddleware.handleSessionMigration('process-1', 'process-2', 'migration-test');

            const state = sessionManager.getSessionState('migration-test');
            assert.ok(state);
            assert.strictEqual(state!.processInstanceId, 'process-2');
            assert.strictEqual(state!.status, 'idle'); // Should be reset to idle
        });

        it('should resolve session conflicts', () => {
            sessionManager.registerSession('conflict-test', 'process-1');

            const conflictResult = syncMiddleware.resolveSessionConflict('conflict-test', {
                status: 'paused',
                lastUpdated: Date.now() + 10000 // Future time, so this should win
            });

            assert.strictEqual(conflictResult.success, true);
        });
    });

    describe('L1 Memory Cache', () => {
        let l1Cache: L1MemoryCache;

        beforeEach(() => {
            l1Cache = new L1MemoryCache(10); // Small size for testing
        });

        it('should store and retrieve data', () => {
            l1Cache.set('key1', 'value1');
            const result = l1Cache.get<string>('key1');
            assert.strictEqual(result, 'value1');
        });

        it('should respect TTL', () => {
            l1Cache.set('expiring-key', 'expiring-value', { ttl: 10 }); // 10ms TTL

            // Wait for expiration
            setTimeout(() => {
                const result = l1Cache.get<string>('expiring-key');
                assert.strictEqual(result, null);
            }, 20);
        });

        it('should evict entries when full', () => {
            // Fill cache beyond capacity
            for (let i = 0; i < 15; i++) {
                l1Cache.set(`key${i}`, `value${i}`, { priority: i < 5 ? 0.9 : 0.1 });
            }

            // Should have exactly maxSize entries
            const stats = l1Cache.getStats();
            assert.strictEqual(stats.size, 10);

            // High priority items should remain
            const value4 = l1Cache.get<string>('key4');
            assert.strictEqual(value4, 'value4');
        });
    });

    describe('L2 Disk Cache', () => {
        let l2Cache: L2DiskCache;
        const testDir = path.join(os.tmpdir(), 'claude-test-cache');

        before(() => {
            l2Cache = new L2DiskCache(testDir, 10); // 10MB limit for testing
        });

        after(async () => {
            await l2Cache.clear();
        });

        it('should store and retrieve data', async () => {
            await l2Cache.set('disk-key1', 'disk-value1');
            const result = await l2Cache.get<string>('disk-key1');
            assert.strictEqual(result, 'disk-value1');
        });

        it('should apply importance scoring', async () => {
            await l2Cache.set('important-data', { value: 'important' }, { importance: 0.9 });
            await l2Cache.set('regular-data', { value: 'regular' }, { importance: 0.5 });

            const importantResult = await l2Cache.get<any>('important-data');
            const regularResult = await l2Cache.get<any>('regular-data');

            assert.deepStrictEqual(importantResult, { value: 'important' });
            assert.deepStrictEqual(regularResult, { value: 'regular' });
        });
    });

    describe('L3 Summary Cache', () => {
        let l3Cache: L3SummaryCache;

        beforeEach(() => {
            l3Cache = new L3SummaryCache(5); // Small size for testing
        });

        it('should store and retrieve conversation summaries', () => {
            const summary = {
                id: 'test-summary-1',
                summary: 'This is a test conversation summary',
                keyInfo: {
                    codeSnippets: [],
                    files: ['test.js'],
                    configs: {}
                },
                tokenCount: 15,
                lastMessagePreview: 'Hello',
                timestamp: Date.now()
            };

            l3Cache.storeSummary('session-1', summary);
            const result = l3Cache.getCompressedContext('session-1');

            assert.ok(result);
            assert.strictEqual(result!.level, 'summary');
        });

        it('should generate smart summaries', () => {
            const messages = [
                { role: 'user', content: 'Hello, can you help me?' },
                { role: 'assistant', content: 'Sure, what do you need help with?' },
                { role: 'user', content: 'I need to fix this code.' }
            ];

            const summary = l3Cache.generateSmartSummary(messages);

            assert.ok(summary.summary.includes('3 user messages'));
            assert.ok(summary.summary.includes('1 assistant responses'));
            assert.ok(summary.lastMessagePreview.includes('fix this code'));
        });
    });

    describe('AdaptiveCacheManager', () => {
        let cacheManager: AdaptiveCacheManager;

        beforeEach(() => {
            cacheManager = new AdaptiveCacheManager({
                l1Size: 5,
                l2Size: 50, // 50MB
                l3Size: 10,
                l1TTL: 30000, // 30 seconds
                l2TTL: 120000, // 2 minutes
                l3TTL: 300000, // 5 minutes
            });
        });

        afterEach(async () => {
            await cacheManager.clearAll();
        });

        it('should cascade through cache tiers', async () => {
            // Set in L1
            await cacheManager.set('cascade-test', { data: 'value' }, 'L1');

            // Get should find in L1 and promote from lower tiers if needed
            const result = await cacheManager.get<any>('cascade-test');
            assert.deepStrictEqual(result, { data: 'value' });
        });

        it('should calculate importance correctly', () => {
            const importance1 = (cacheManager as any).calculateImportance('session-123-context', { data: 'test' });
            const importance2 = (cacheManager as any).calculateImportance('other-key', 'simple value');

            // Session-related keys should have higher importance
            assert.ok(importance1 >= importance2);
        });

        it('should provide comprehensive stats', () => {
            const stats = cacheManager.getStats();

            assert.ok(typeof stats.l1.size === 'number');
            assert.ok(typeof stats.l2.size === 'number');
            assert.ok(typeof stats.l3.size === 'number');
            assert.ok(typeof stats.systemMemoryUsage === 'number');
        });
    });

    describe('Integration Tests', () => {
        it('should coordinate session management with caching', async () => {
            const sessionManager = new SessionStateManager();
            const syncMiddleware = new SessionSyncMiddleware(sessionManager);
            const cacheManager = new AdaptiveCacheManager({ l1Size: 5, l2Size: 10, l3Size: 5 });

            // Register a session
            sessionManager.registerSession('integration-test', 'process-1');

            // Store some context in cache
            await cacheManager.set('integration-test-context', {
                messages: ['Hello', 'World'],
                tokens: 10
            }, 'L2', 0.8); // High importance

            // Retrieve from cache
            const cachedData = await cacheManager.get<any>('integration-test-context');
            assert.deepStrictEqual(cachedData, { messages: ['Hello', 'World'], tokens: 10 });

            // Update session state with cached info
            sessionManager.updateSessionState('integration-test', {
                contextTokens: 10,
                metadata: { cached: true }
            });

            const updatedState = sessionManager.getSessionState('integration-test');
            assert.ok(updatedState);
            assert.strictEqual(updatedState!.contextTokens, 10);
            assert.ok(updatedState!.metadata.cached);
        });
    });
});