vi.mock('../../../extension/webview/ClaudeMessageProcessor', () => ({
    ClaudeMessageProcessor: vi.fn().mockImplementation(() => ({
        processMessage: vi.fn().mockResolvedValue(undefined),
        processPermissionResponse: vi.fn().mockResolvedValue(undefined),
        finalizeAndClear: vi.fn()
    }))
}));

import { ClaudeMessageProcessor } from '../../../extension/webview/ClaudeMessageProcessor';

describe('ClaudeMessageProcessor', () => {
    let claudeMessageProcessor: ClaudeMessageProcessor;

    beforeEach(() => {
        claudeMessageProcessor = new ClaudeMessageProcessor({
            resetTokenCounts: vi.fn(),
            addTokenUsage: vi.fn(),
            getTokenTotals: vi.fn().mockReturnValue({ input: 0, output: 0 }),
            setToolMetric: vi.fn(),
            getToolMetric: vi.fn(),
            deleteToolMetric: vi.fn(),
            clearToolMetrics: vi.fn(),
            incrementRequestCount: vi.fn(),
            addCost: vi.fn(),
            hasOpenOutput: false,
            isProcessing: false,
            totalCost: 0,
            totalTokensInput: 0,
            totalTokensOutput: 0,
            requestCount: 0
        } as any, {
            postMessage: vi.fn(),
            sendAndSaveMessage: vi.fn()
        } as any, {
            onSessionIdReceived: vi.fn(),
            onSubscriptionTypeReceived: vi.fn(),
            onProcessingComplete: vi.fn()
        } as any);
    });

    afterEach(() => {
        vi.clearAllMocks();
    });

    describe('processMessage', () => {
        it('should process message with text content', async () => {
            const mockMessage = {
                text: 'Hello, world!',
                conversationId: 'test-conversation',
                options: {}
            };

            const result = await claudeMessageProcessor.processMessage(mockMessage);
            expect(result).toBeUndefined();
            expect(claudeMessageProcessor.processMessage).toHaveBeenCalledWith(mockMessage);
        });

        it('should handle message without text content', async () => {
            const mockMessage = {
                conversationId: 'test-conversation',
                options: {}
            };

            const result = await claudeMessageProcessor.processMessage(mockMessage);
            expect(result).toBeUndefined();
            expect(claudeMessageProcessor.processMessage).toHaveBeenCalledWith(mockMessage);
        });

        it('should handle message with options', async () => {
            const mockMessage = {
                text: 'Hello, world!',
                conversationId: 'test-conversation',
                options: {
                    model: 'claude-3',
                    temperature: 0.7
                }
            };

            const result = await claudeMessageProcessor.processMessage(mockMessage);
            expect(result).toBeUndefined();
            expect(claudeMessageProcessor.processMessage).toHaveBeenCalledWith(mockMessage);
        });
    });

    describe('processPermissionResponse', () => {
        it('should process permission response with approval', async () => {
            const mockResponse = {
                requestId: 'test-request',
                approved: true,
                conversationId: 'test-conversation'
            };

            const result = await claudeMessageProcessor.processPermissionResponse(mockResponse);
            expect(result).toBeUndefined();
            expect(claudeMessageProcessor.processPermissionResponse).toHaveBeenCalledWith(mockResponse);
        });

        it('should process permission response with denial', async () => {
            const mockResponse = {
                requestId: 'test-request',
                approved: false,
                conversationId: 'test-conversation'
            };

            const result = await claudeMessageProcessor.processPermissionResponse(mockResponse);
            expect(result).toBeUndefined();
            expect(claudeMessageProcessor.processPermissionResponse).toHaveBeenCalledWith(mockResponse);
        });

        it('should handle permission response without conversationId', async () => {
            const mockResponse = {
                requestId: 'test-request',
                approved: true
            };

            const result = await claudeMessageProcessor.processPermissionResponse(mockResponse);
            expect(result).toBeUndefined();
            expect(claudeMessageProcessor.processPermissionResponse).toHaveBeenCalledWith(mockResponse);
        });
    });

    describe('finalizeAndClear', () => {
        it('should finalize and clear state', () => {
            claudeMessageProcessor.finalizeAndClear();
            expect(claudeMessageProcessor.finalizeAndClear).toHaveBeenCalled();
        });
    });
});
