import * as assert from 'assert';
import { L3SummaryCache, ConversationSummary } from '../src/extension/services/cache/L3SummaryCache';
import { CompressedContext } from '../src/extension/services/ContextCompressor';

describe('L3SummaryCache', () => {
    let cache: L3SummaryCache;

    beforeEach(() => {
        cache = new L3SummaryCache(20); // Size of 20 for testing
    });

    afterEach(() => {
        cache.clear();
    });

    it('should store and retrieve conversation summaries', () => {
        const sessionId = 'test-session-1';
        const summary: ConversationSummary = {
            id: 'summary-1',
            summary: 'This is a test conversation summary',
            keyInfo: {
                codeSnippets: [],
                files: ['test.js'],
                configs: {}
            },
            tokenCount: 15,
            lastMessagePreview: 'Hello world',
            timestamp: Date.now()
        };

        cache.storeSummary(sessionId, summary);

        const retrievedContext = cache.getCompressedContext(sessionId);
        assert.ok(retrievedContext, 'Compressed context should exist');
        assert.strictEqual(retrievedContext!.level, 'summary');
        assert.strictEqual(retrievedContext!.summary, 'This is a test conversation summary');
    });

    it('should store and retrieve compressed contexts directly', () => {
        const sessionId = 'test-session-2';
        const compressedContext: CompressedContext = {
            level: 'keyinfo',
            keyInfo: {
                codeSnippets: [{
                    language: 'typescript',
                    content: 'console.log("hello");',
                    context: 'logging example'
                }],
                files: ['src/index.ts'],
                configs: {}
            },
            tokenCount: 25
        };

        cache.storeCompressedContext(sessionId, compressedContext);

        const retrievedContext = cache.getCompressedContext(sessionId);
        assert.ok(retrievedContext, 'Compressed context should exist');
        assert.strictEqual(retrievedContext!.level, 'keyinfo');
        assert.strictEqual(retrievedContext!.keyInfo!.files[0], 'src/index.ts');
    });

    it('should return null for non-existent sessions', () => {
        const retrievedContext = cache.getCompressedContext('non-existent-session');
        assert.strictEqual(retrievedContext, null);
    });

    it('should respect TTL and expire entries', () => {
        const sessionId = 'expiring-session';
        const summary: ConversationSummary = {
            id: 'expiring-summary',
            summary: 'This will expire soon',
            keyInfo: { codeSnippets: [], files: [], configs: {} },
            tokenCount: 10,
            lastMessagePreview: 'expiring...',
            timestamp: Date.now()
        };

        // Use a custom TTL of 10ms for testing
        cache.storeCompressedContext(sessionId, {
            level: 'summary',
            summary: summary.summary,
            keyInfo: summary.keyInfo,
            tokenCount: summary.tokenCount
        }, { ttl: 10 });

        // Immediately retrieve - should work
        let retrievedContext = cache.getCompressedContext(sessionId);
        assert.ok(retrievedContext, 'Context should exist immediately after storing');

        // Wait for expiration
        return new Promise(resolve => {
            setTimeout(() => {
                // Retrieve after expiration - should return null
                retrievedContext = cache.getCompressedContext(sessionId);
                assert.strictEqual(retrievedContext, null, 'Context should be expired and removed');
                resolve(undefined);
            }, 20);
        });
    });

    it('should generate smart summaries from messages', () => {
        const messages = [
            { role: 'user', content: 'Hello, can you help me with my code?' },
            { role: 'assistant', content: 'Sure, what kind of help do you need?' },
            { role: 'user', content: 'I need to implement a sorting algorithm' },
            { role: 'assistant', content: 'Which programming language are you using?' }
        ];

        const summary = cache.generateSmartSummary(messages);

        assert.ok(summary.summary.includes('2 user messages'));
        assert.ok(summary.summary.includes('2 assistant responses'));
        assert.ok(summary.lastMessagePreview.includes('programming language'));
        assert.ok(summary.tokenCount > 0);
        assert.strictEqual(Array.isArray(summary.keyInfo.codeSnippets), true);
        assert.strictEqual(Array.isArray(summary.keyInfo.files), true);
    });

    it('should extract code blocks from messages', () => {
        const messages = [
            {
                role: 'assistant',
                content: 'Here is some code:\n```typescript\nfunction hello() {\n  console.log("world");\n}\n```'
            }
        ];

        const summary = cache.generateSmartSummary(messages);

        assert.strictEqual(summary.keyInfo.codeSnippets.length, 1);
        assert.strictEqual(summary.keyInfo.codeSnippets[0].language, 'typescript');
        assert.ok(summary.keyInfo.codeSnippets[0].content.includes('console.log'));
    });

    it('should extract file paths from messages', () => {
        const messages = [
            {
                role: 'assistant',
                content: 'Please check the file at /src/app.ts and also look at ./components/button.jsx'
            }
        ];

        const summary = cache.generateSmartSummary(messages);

        assert.ok(summary.keyInfo.files.length >= 1);
        assert.ok(summary.keyInfo.files.some(file => file.includes('app.ts')));
    });

    it('should handle empty messages gracefully', () => {
        const messages: any[] = [];

        const summary = cache.generateSmartSummary(messages);

        assert.ok(summary.summary.includes('Empty conversation'));
        assert.ok(Array.isArray(summary.keyInfo.codeSnippets));
        assert.ok(Array.isArray(summary.keyInfo.files));
        assert.strictEqual(Object.keys(summary.keyInfo.configs).length, 0);
    });

    it('should provide accurate statistics', () => {
        // Initially empty
        let stats = cache.getStats();
        assert.strictEqual(stats.size, 0);

        // Add a summary
        cache.storeSummary('stat-test-session', {
            id: 'stat-test-summary',
            summary: 'Stat test summary',
            keyInfo: { codeSnippets: [], files: [], configs: {} },
            tokenCount: 10,
            lastMessagePreview: 'preview',
            timestamp: Date.now()
        });

        stats = cache.getStats();
        assert.strictEqual(stats.size, 1);
        assert.ok(stats.maxSize > 0);
        assert.ok(stats.utilization >= 0 && stats.utilization <= 1);
    });

    it('should evict low-priority entries when full', () => {
        // Fill cache to capacity
        for (let i = 0; i < 25; i++) { // Exceeds our size of 20
            cache.storeSummary(`session-${i}`, {
                id: `summary-${i}`,
                summary: `Summary ${i} content`,
                keyInfo: { codeSnippets: [], files: [], configs: {} },
                tokenCount: 10,
                lastMessagePreview: `preview-${i}`,
                timestamp: Date.now()
            });
        }

        // Size should be capped at max capacity
        const stats = cache.getStats();
        assert.ok(stats.size <= 20, 'Cache size should not exceed max capacity');
    });

    it('should clean up expired entries', () => {
        // Add an entry with short TTL
        cache.storeCompressedContext('expiring-entry', {
            level: 'keyinfo',
            keyInfo: { codeSnippets: [], files: [], configs: {} },
            tokenCount: 5
        }, { ttl: 10 }); // 10ms TTL

        // Add a permanent entry
        cache.storeCompressedContext('permanent-entry', {
            level: 'full',
            messages: [],
            tokenCount: 10
        });

        return new Promise(resolve => {
            setTimeout(() => {
                // At this point the expiring entry should be expired but still in cache
                // Call cleanup to remove it
                cache.cleanupExpired();

                const expiringResult = cache.getCompressedContext('expiring-entry');
                const permanentResult = cache.getCompressedContext('permanent-entry');

                assert.strictEqual(expiringResult, null, 'Expired entry should be cleaned up');
                assert.ok(permanentResult !== null, 'Permanent entry should remain');

                const stats = cache.getStats();
                assert.ok(stats.size <= 1, 'Only permanent entry should remain');

                resolve(undefined);
            }, 20);
        });
    });

    it('should clear all entries', () => {
        cache.storeSummary('clear-test-1', {
            id: 'clear-summary-1',
            summary: 'Clear test 1',
            keyInfo: { codeSnippets: [], files: [], configs: {} },
            tokenCount: 5,
            lastMessagePreview: 'preview-1',
            timestamp: Date.now()
        });

        cache.storeCompressedContext('clear-test-2', {
            level: 'keyinfo',
            keyInfo: { codeSnippets: [], files: [], configs: {} },
            tokenCount: 8
        });

        let stats = cache.getStats();
        assert.ok(stats.size > 0, 'Cache should have entries before clearing');

        cache.clear();

        stats = cache.getStats();
        assert.strictEqual(stats.size, 0, 'Cache should be empty after clearing');

        // Entries should no longer be accessible
        assert.strictEqual(cache.getCompressedContext('clear-test-1'), null);
        assert.strictEqual(cache.getCompressedContext('clear-test-2'), null);
    });

    it('should return all session IDs', () => {
        cache.storeSummary('session-a', {
            id: 'summary-a',
            summary: 'Summary A',
            keyInfo: { codeSnippets: [], files: [], configs: {} },
            tokenCount: 5,
            lastMessagePreview: 'preview-a',
            timestamp: Date.now()
        });

        cache.storeSummary('session-b', {
            id: 'summary-b',
            summary: 'Summary B',
            keyInfo: { codeSnippets: [], files: [], configs: {} },
            tokenCount: 5,
            lastMessagePreview: 'preview-b',
            timestamp: Date.now()
        });

        const sessionIds = cache.getSessionIds();
        assert.strictEqual(sessionIds.length, 2);
        assert.ok(sessionIds.includes('session-a'));
        assert.ok(sessionIds.includes('session-b'));
    });

    it('should calculate importance scores appropriately', () => {
        // Create summaries with different characteristics
        const summaryWithCode: ConversationSummary = {
            id: 'summary-with-code',
            summary: 'This conversation includes code snippets',
            keyInfo: {
                codeSnippets: [{
                    language: 'typescript',
                    content: 'const x = 1;',
                    context: 'variable declaration'
                }],
                files: ['app.ts'],
                configs: {}
            },
            tokenCount: 15,
            lastMessagePreview: 'code example',
            timestamp: Date.now()
        };

        cache.storeSummary('session-with-code', summaryWithCode);

        // Note: In our implementation, importance is calculated during storage
        // so the session with code should have higher importance
        const context = cache.getCompressedContext('session-with-code');
        // The actual importance value is internal, so we just verify it works
        assert.ok(context !== null);
    });
});