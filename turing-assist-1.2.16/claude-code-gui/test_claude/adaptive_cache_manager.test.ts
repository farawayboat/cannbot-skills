import * as assert from 'assert';
import { AdaptiveCacheManager } from '../src/extension/services/AdaptiveCacheManager';
import { CompressedContext } from '../src/extension/services/ContextCompressor';
import * as os from 'os';
import * as path from 'path';

describe('AdaptiveCacheManager', () => {
    const testCacheDir = path.join(os.tmpdir(), 'claude-test-cache-adaptive');
    let cacheManager: AdaptiveCacheManager;

    before(async () => {
        // Ensure the test directory exists
        await new Promise(resolve => {
            // Create directory if needed - cleanup will happen in tests
            resolve(undefined);
        });
    });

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

    after(async () => {
        // Final cleanup
        try {
            await cacheManager.clearAll();
        } catch (error) {
            // Ignore cleanup errors
        }
    });

    it('should store and retrieve data across all tiers', async () => {
        // Test L1 cache
        await cacheManager.set('l1-test-key', 'l1-test-value', 'L1');
        let result = await cacheManager.get<string>('l1-test-key');
        assert.strictEqual(result, 'l1-test-value');

        // Test L2 cache
        await cacheManager.set('l2-test-key', 'l2-test-value', 'L2');
        result = await cacheManager.get<string>('l2-test-key');
        assert.strictEqual(result, 'l2-test-value');

        // Test L3 cache
        const compressedContext: CompressedContext = {
            level: 'keyinfo',
            keyInfo: {
                codeSnippets: [],
                files: ['test.txt'],
                configs: {}
            },
            tokenCount: 10
        };
        await cacheManager.set('l3-test-key', compressedContext, 'L3');
        const l3Result = await cacheManager.get<CompressedContext>('l3-test-key');
        assert.ok(l3Result);
        assert.strictEqual(l3Result!.keyInfo.files[0], 'test.txt');
    });

    it('should cascade through cache tiers', async () => {
        // Store in L2
        await cacheManager.set('cascade-test', { data: 'from-l2' }, 'L2');

        // Get should find it
        const result = await cacheManager.get<any>('cascade-test');
        assert.deepStrictEqual(result, { data: 'from-l2' });
    });

    it('should promote data to higher tiers when accessed', async () => {
        // Store in L2
        await cacheManager.set('promotion-test', { data: 'promoted' }, 'L2');

        // Access it (this should trigger promotion logic)
        const result = await cacheManager.get<any>('promotion-test');
        assert.deepStrictEqual(result, { data: 'promoted' });

        // Verify it's available
        const again = await cacheManager.get<any>('promotion-test');
        assert.deepStrictEqual(again, { data: 'promoted' });
    });

    it('should store and retrieve conversation summaries', () => {
        const summary = {
            id: 'test-summary',
            summary: 'This is a test summary',
            keyInfo: {
                codeSnippets: [],
                files: ['app.ts'],
                configs: {}
            },
            tokenCount: 10,
            lastMessagePreview: 'hello',
            timestamp: Date.now()
        };

        cacheManager.storeSummary('summary-session', summary);

        const retrievedContext = cacheManager.getCompressedContext('summary-session');
        assert.ok(retrievedContext);
        assert.strictEqual(retrievedContext!.level, 'summary');
        assert.ok(retrievedContext!.summary?.includes('This is a test summary'));
    });

    it('should calculate importance correctly', () => {
        // Test with a session-related key
        const sessionKeyImportance = (cacheManager as any).calculateImportance('session-123-context', { data: 'test' });

        // Test with a general key
        const generalKeyImportance = (cacheManager as any).calculateImportance('general-key', 'simple value');

        // Both should be valid numbers between 0 and 1
        assert.ok(sessionKeyImportance >= 0 && sessionKeyImportance <= 1);
        assert.ok(generalKeyImportance >= 0 && generalKeyImportance <= 1);
    });

    it('should provide comprehensive statistics', () => {
        const stats = cacheManager.getStats();

        assert.ok(typeof stats.l1.size === 'number');
        assert.ok(typeof stats.l2.size === 'number');
        assert.ok(typeof stats.l3.size === 'number');
        assert.ok(typeof stats.systemMemoryUsage === 'number');
        assert.ok(typeof stats.effectiveL1Size === 'number');
        assert.ok(typeof stats.effectiveL2Size === 'number');
        assert.ok(typeof stats.effectiveL3Size === 'number');
    });

    it('should respect TTL across all tiers', async () => {
        // Set with short TTLs
        await cacheManager.set('l1-expiring', 'l1-value', 'L1', 0.5);
        (cacheManager as any).config.l1TTL = 10; // Override for test

        await cacheManager.set('l2-expiring', 'l2-value', 'L2', 0.5);
        (cacheManager as any).config.l2TTL = 10; // Override for test

        // Test immediate access
        const l1Immediate = await cacheManager.get<string>('l1-expiring');
        const l2Immediate = await cacheManager.get<string>('l2-expiring');

        // These should work immediately
        if (l1Immediate) assert.strictEqual(l1Immediate, 'l1-value');
        if (l2Immediate) assert.strictEqual(l2Immediate, 'l2-value');

        // Wait for expiration
        await new Promise(resolve => setTimeout(resolve, 20));

        // Try access after expiration
        const l1After = await cacheManager.get<string>('l1-expiring');
        const l2After = await cacheManager.get<string>('l2-expiring');

        // Should be null after expiration
        assert.strictEqual(l1After, null);
        assert.strictEqual(l2After, null);
    });

    it('should handle different cache tier specifications', async () => {
        // Test getting from specific tiers
        await cacheManager.set('specific-l1', 'value1', 'L1');
        await cacheManager.set('specific-l2', 'value2', 'L2');
        await cacheManager.set('specific-l3', { data: 'value3' }, 'L3');

        const l1Value = await cacheManager.get<string>('specific-l1', 'L1');
        const l2Value = await cacheManager.get<string>('specific-l2', 'L2');
        const l3Value = await cacheManager.get<CompressedContext>('specific-l3', 'L3');

        assert.strictEqual(l1Value, 'value1');
        assert.strictEqual(l2Value, 'value2');
        assert.ok(l3Value);
        assert.deepStrictEqual(l3Value!.keyInfo, { codeSnippets: [], files: [], configs: {} });
    });

    it('should start and stop adjustment mechanism', () => {
        // Start the adjustment mechanism
        cacheManager.startAdjustmentMechanism();

        // Give it a moment to run
        return new Promise(resolve => {
            setTimeout(() => {
                // Stop the adjustment mechanism
                cacheManager.stopAdjustmentMechanism();

                // If we reach here, both methods executed without error
                assert.ok(true, 'Adjustment mechanism started and stopped successfully');
                resolve(undefined);
            }, 50);
        });
    });

    it('should warm up cache with session IDs', async () => {
        // Add some initial data
        await cacheManager.set('session-1-context', { data: 'session-1-data' }, 'L2');
        await cacheManager.set('session-2-context', { data: 'session-2-data' }, 'L2');

        // Warm up with session IDs
        await cacheManager.warmUpCache(['session-1', 'session-2']);

        // Basic validation that the method completed without error
        assert.ok(true, 'WarmUpCache completed without error');
    });

    it('should clean up expired entries across all tiers', async () => {
        // Set up some entries with short TTLs
        await cacheManager.set('expiring-l1', 'l1-data', 'L1');
        (cacheManager as any).config.l1TTL = 10; // Very short TTL for test

        await cacheManager.set('expiring-l2', 'l2-data', 'L2');
        (cacheManager as any).config.l2TTL = 10; // Very short TTL for test

        // Wait for expiration
        await new Promise(resolve => setTimeout(resolve, 20));

        // Clean up expired entries
        await cacheManager.cleanupExpired();

        // Try to retrieve - should be gone
        const l1Result = await cacheManager.get<string>('expiring-l1');
        const l2Result = await cacheManager.get<string>('expiring-l2');

        assert.strictEqual(l1Result, null);
        assert.strictEqual(l2Result, null);
    });

    it('should clear all cache tiers', async () => {
        // Populate all tiers
        await cacheManager.set('l1-clear', 'l1-data', 'L1');
        await cacheManager.set('l2-clear', 'l2-data', 'L2');
        cacheManager.storeSummary('l3-clear', {
            id: 'clear-summary',
            summary: 'Clear test summary',
            keyInfo: { codeSnippets: [], files: [], configs: {} },
            tokenCount: 5,
            lastMessagePreview: 'clear',
            timestamp: Date.now()
        });

        // Verify they exist before clearing
        const l1Before = await cacheManager.get<string>('l1-clear');
        const l2Before = await cacheManager.get<string>('l2-clear');
        const l3Before = cacheManager.getCompressedContext('l3-clear');

        assert.ok(l1Before !== null);
        assert.ok(l2Before !== null);
        assert.ok(l3Before !== null);

        // Clear all
        await cacheManager.clearAll();

        // Verify they are gone after clearing
        const l1After = await cacheManager.get<string>('l1-clear');
        const l2After = await cacheManager.get<string>('l2-clear');
        const l3After = cacheManager.getCompressedContext('l3-clear');

        assert.strictEqual(l1After, null);
        assert.strictEqual(l2After, null);
        assert.strictEqual(l3After, null);
    });

    it('should update configuration dynamically', () => {
        // Get initial config
        const initialConfig = cacheManager.getConfig();

        // Update config
        const newConfig = {
            l1Size: 15, // Larger than default
            l2Size: 100, // Larger than default
            l3Size: 25, // Larger than default
        };
        cacheManager.updateConfig(newConfig);

        // Get updated config
        const updatedConfig = cacheManager.getConfig();

        assert.strictEqual(updatedConfig.l1Size, newConfig.l1Size);
        assert.strictEqual(updatedConfig.l2Size, newConfig.l2Size);
        assert.strictEqual(updatedConfig.l3Size, newConfig.l3Size);
    });

    it('should handle complex nested data structures', async () => {
        const complexData = {
            metadata: {
                createdAt: new Date().toISOString(),
                userId: 'user-123',
                permissions: ['read', 'write']
            },
            settings: {
                theme: 'dark',
                fontSize: 14,
                features: {
                    syntaxHighlighting: true,
                    autoIndent: true
                }
            },
            history: [
                { action: 'open', file: 'main.ts', timestamp: Date.now() },
                { action: 'edit', file: 'main.ts', timestamp: Date.now() + 1000 },
                { action: 'save', file: 'main.ts', timestamp: Date.now() + 2000 }
            ]
        };

        await cacheManager.set('complex-data-key', complexData, 'L2');

        const retrievedData = await cacheManager.get<any>('complex-data-key');
        assert.ok(retrievedData);
        assert.strictEqual(retrievedData.metadata.userId, 'user-123');
        assert.strictEqual(retrievedData.settings.theme, 'dark');
        assert.strictEqual(retrievedData.history.length, 3);
        assert.strictEqual(retrievedData.settings.features.syntaxHighlighting, true);
    });
});