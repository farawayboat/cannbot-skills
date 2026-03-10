// test_claude/mock-claude-service.ts
export class MockClaudeService {
    constructor(context: any) {
        // Mock implementation for testing
    }
    
    // Add mock methods as needed
    sendMessage(message: string): Promise<string> {
        return Promise.resolve(`Mock response for: ${message}`);
    }
}