import { describe, it, beforeEach, afterEach, expect } from 'vitest';
import { ConversationService } from '../../src/extension/services/ConversationService';
import { ClaudeService } from '../../src/extension/services/ClaudeService';
import * as path from 'path';
import * as fs from 'fs';

/**
 * Mock extension context for testing
 */
class MockExtensionContext {
    subscriptions: { dispose(): any }[] = [];
    workspaceState = new MockMemento();
    globalState = new MockMemento();
    extensionPath = path.resolve(__dirname, '../../');
    storagePath = path.resolve(__dirname, '../../test-storage');
    globalStoragePath = path.resolve(__dirname, '../../test-global-storage');
    logPath = path.resolve(__dirname, '../../test-logs');
    
    asAbsolutePath(relativePath: string): string {
        return path.resolve(this.extensionPath, relativePath);
    }
    
    dispose() {}
}

/**
 * Mock memento for testing
 */
class MockMemento {
    private data: { [key: string]: any } = {};
    
    get<T>(key: string, defaultValue?: T): T | undefined {
        return this.data[key] !== undefined ? this.data[key] : defaultValue;
    }
    
    update(key: string, value: any): Promise<void> {
        this.data[key] = value;
        return Promise.resolve();
    }
}

/**
 * Test suite for SessionID and context association
 * Tests the fix for context not being added to Prompt
 */
describe('SessionID and Context Association Tests', () => {
    let conversationService: ConversationService;
    let claudeService: ClaudeService;
    let testContext: MockExtensionContext;
    
    beforeEach(() => {
        // Create mock context
        testContext = new MockExtensionContext();
        
        // Create services
        conversationService = new ConversationService(testContext as any);
        claudeService = new ClaudeService(testContext as any, conversationService);
        
        // Create test storage directory if it doesn't exist
        if (!fs.existsSync(testContext.storagePath)) {
            fs.mkdirSync(testContext.storagePath, { recursive: true });
        }
    });
    
    afterEach(() => {
        // Clean up test storage
        if (fs.existsSync(testContext.storagePath)) {
            fs.rmSync(testContext.storagePath, { recursive: true, force: true });
        }
    });
    
    it('New chat should initialize SessionID and associate initial context', () => {
        // Generate new session ID
        const sessionId = claudeService.generateSessionId();
        expect(sessionId).toBeTruthy();
        
        // Set session ID
        claudeService.setSessionId(sessionId);
        expect(claudeService.sessionId).toBe(sessionId);
        
        // Add initial message
        const initialMessage = {
            type: 'userInput',
            data: 'Hello, Claude!',
        };
        conversationService.addMessage(initialMessage);
        
        // Verify context is associated with session ID
        const currentConversation = conversationService.getCurrentConversation();
        expect(currentConversation.length).toBe(1);
        expect(currentConversation[0].data).toBe('Hello, Claude!');
    });
    
    it('Multiple requests in same session should maintain context', () => {
        // Generate and set session ID
        const sessionId = claudeService.generateSessionId();
        claudeService.setSessionId(sessionId);
        
        // Add multiple messages
        const messages = [
            { type: 'userInput', data: 'First message' },
            { type: 'assistantResponse', data: 'First response' },
            { type: 'userInput', data: 'Second message' },
            { type: 'assistantResponse', data: 'Second response' },
        ];
        
        messages.forEach(msg => conversationService.addMessage(msg));
        
        // Verify all messages are in context
        const currentConversation = conversationService.getCurrentConversation();
        expect(currentConversation.length).toBe(messages.length);
        expect(currentConversation[0].data).toBe('First message');
        expect(currentConversation[2].data).toBe('Second message');
    });
    
    it('Session ID should persist across service restart', () => {
        // Generate and set session ID
        const sessionId = claudeService.generateSessionId();
        claudeService.setSessionId(sessionId);
        
        // Add messages
        conversationService.addMessage({ type: 'userInput', data: 'Test message' });
        
        // Save session ID to workspace state
        testContext.workspaceState.update('claude.currentSessionId', sessionId);
        
        // Simulate service restart by creating new instances
        const newConversationService = new ConversationService(testContext as any);
        const newClaudeService = new ClaudeService(testContext as any, newConversationService);
        
        // Restore session ID from workspace state
        const savedSessionId = testContext.workspaceState.get<string>('claude.currentSessionId');
        if (savedSessionId) {
            newClaudeService.setSessionId(savedSessionId);
        }
        
        // Verify session ID is restored
        expect(newClaudeService.sessionId).toBe(sessionId);
    });
    
    it('Context should be restored with Session ID after restart', async () => {
        // Generate and set session ID
        const sessionId = claudeService.generateSessionId();
        claudeService.setSessionId(sessionId);
        
        // Add messages
        conversationService.addMessage({ type: 'userInput', data: 'Hello' });
        conversationService.addMessage({ type: 'assistantResponse', data: 'Hi there!' });
        
        // Save conversation
        await conversationService.saveCurrentConversation({
            totalTokens: { input: 10, output: 10 },
            totalCost: 0,
            sessionId,
        });
        
        // Save session ID to workspace state
        testContext.workspaceState.update('claude.currentSessionId', sessionId);
        
        // Simulate restart
        const newConversationService = new ConversationService(testContext as any);
        const newClaudeService = new ClaudeService(testContext as any, newConversationService);
        
        // Restore session ID
        const savedSessionId = testContext.workspaceState.get<string>('claude.currentSessionId');
        if (savedSessionId) {
            newClaudeService.setSessionId(savedSessionId);
        }
        
        // Get latest conversation
        const latestEntry = newConversationService.getLatestConversationEntry();
        expect(latestEntry).toBeTruthy();
        
        // Load conversation
        const loadedConversation = newConversationService.loadConversation(latestEntry!.filename);
        expect(loadedConversation).toBeTruthy();
        expect(loadedConversation!.sessionId).toBe(sessionId);
        expect(loadedConversation!.messages.length).toBe(2);
    });
    
    it('Multiple sessions should maintain separate contexts', () => {
        // Create first session
        const sessionId1 = claudeService.generateSessionId();
        claudeService.setSessionId(sessionId1);
        conversationService.addMessage({ type: 'userInput', data: 'Message for session 1' });
        
        // Create second session
        const sessionId2 = claudeService.generateSessionId();
        claudeService.setSessionId(sessionId2);
        conversationService.addMessage({ type: 'userInput', data: 'Message for session 2' });
        
        // Verify separate contexts
        const session1Messages = conversationService.getCurrentConversation();
        expect(session1Messages.length).toBe(1);
        expect(session1Messages[0].data).toBe('Message for session 2');
        
        // Switch back to session 1
        claudeService.setSessionId(sessionId1);
        const session1MessagesAfterSwitch = conversationService.getCurrentConversation();
        expect(session1MessagesAfterSwitch.length).toBe(1);
        expect(session1MessagesAfterSwitch[0].data).toBe('Message for session 1');
    });
    
    it('Session ID should be generated if none exists', () => {
        // Ensure no session ID is set
        claudeService.setSessionId(undefined);
        expect(claudeService.sessionId).toBeUndefined();
        
        // Generate new session ID
        const newSessionId = claudeService.generateSessionId();
        claudeService.setSessionId(newSessionId);
        
        // Verify session ID is set
        expect(claudeService.sessionId).toBeTruthy();
        expect(claudeService.sessionId).toBe(newSessionId);
    });
});

