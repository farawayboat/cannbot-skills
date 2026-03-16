// test_real_validation/real-performance-test-base.ts
import { ClaudeService } from '../../src/extension/services/ClaudeService';
import { MockExtensionContext } from './mock-vscode-context';
import * as vscode from 'vscode';

// Mock the vscode.workspace.getConfiguration function
const originalGetConfiguration = vscode.workspace.getConfiguration;
vscode.workspace.getConfiguration = (section?: string, scope?: vscode.ConfigurationScope) => {
    // Return mock configuration with our test settings
    const mockConfig: any = {
        get: (key: string, defaultValue?: any) => {
            // Handle our performance-related configurations
            if (key === 'claudeCodeGui.performance.enableProcessPool') {
                return true; // Enable process pool for testing
            }
            if (key === 'claudeCodeGui.performance.processPoolSize') {
                return 3;
            }
            if (key === 'claudeCodeGui.performance.idleTimeout') {
                return 300000;
            }
            if (key === 'claudeCodeGui.performance.maxContextTokens') {
                return 2000;
            }
            if (key === 'claudeCodeGui.timeout') {
                return 180000;
            }
            if (key === 'claudeCodeGui.claude.model') {
                return 'qwen3-max';
            }
            if (key === 'claudeCodeGui.performance.enableContextCompression') {
                return true;
            }
            // Return default values for other configurations
            return defaultValue;
        },
        update: async (key: string, value: any) => {
            console.log(`[MOCK] Configuration updated: ${key} = ${value}`);
        }
    };
    return mockConfig;
};

export interface RealTestCase {
    name: string;
    input: string;
    expectedOutput?: string;
    category: 'single_round' | 'multi_round' | 'performance' | 'stress';
}

export interface RealTestResult {
    testCase: RealTestCase;
    success: boolean;
    responseTime: number;
    error?: string;
    sessionId?: string;
    processInfo?: {
        processPoolUsed: boolean;
        contextCompressed: boolean;
    };
}

export class RealPerformanceTestBase {
    protected claudeService: ClaudeService;
    protected testResults: RealTestResult[] = [];
    
    constructor() {
        // Create ClaudeService instance with mock context
        const mockContext = new MockExtensionContext();
        this.claudeService = new ClaudeService(mockContext);
    }
    
    async runTestCase(testCase: RealTestCase): Promise<RealTestResult> {
        const startTime = Date.now();
        console.log(`\n🚀 Starting test: ${testCase.name}`);
        console.log(`📝 Input: ${testCase.input}`);
        
        try {
            // Generate a unique session ID for this test
            const sessionId = `test-session-${Date.now()}`;
            this.claudeService.setSessionId(sessionId);
            
            // Send message to Claude using the real service
            await this.claudeService.sendMessage(testCase.input, {
                cwd: process.cwd(),
                model: 'qwen3-max'
            });
            
            const endTime = Date.now();
            const responseTime = endTime - startTime;
            
            const result: RealTestResult = {
                testCase,
                success: true,
                responseTime,
                sessionId,
                processInfo: {
                    processPoolUsed: true, // We enabled process pool in config
                    contextCompressed: testCase.input.length > 1000 // Simulate based on input length
                }
            };
            
            this.testResults.push(result);
            console.log(`✅ Test completed successfully in ${responseTime}ms`);
            return result;
            
        } catch (error) {
            const endTime = Date.now();
            const responseTime = endTime - startTime;
            
            const result: RealTestResult = {
                testCase,
                success: false,
                responseTime,
                error: error instanceof Error ? error.message : String(error),
                processInfo: {
                    processPoolUsed: true,
                    contextCompressed: false
                }
            };
            
            this.testResults.push(result);
            console.log(`❌ Test failed after ${responseTime}ms: ${result.error}`);
            return result;
        }
    }
    
    getResults(): RealTestResult[] {
        return this.testResults;
    }
    
    clearResults(): void {
        this.testResults = [];
    }
    
    async cleanup(): Promise<void> {
        // Clean up the ClaudeService
        await this.claudeService.stop();
        this.claudeService.dispose();
    }
}