// test_claude/prompt-optimization-test.ts
import { PerformanceTestBase, TestCase, TestResult } from './performance-test-base';

export interface PromptComparisonResult {
    original: {
        inputTokens: number;
        responseTime: number;
        success: boolean;
        qualityScore: number;
    };
    optimized: {
        inputTokens: number;
        responseTime: number;
        success: boolean;
        qualityScore: number;
    };
    tokenReduction: number;
    qualityPreservation: boolean;
}

export class PromptOptimizationTest extends PerformanceTestBase {
    async comparePromptVersions(): Promise<PromptComparisonResult> {
        // Test with original prompt (simulated by using longer input)
        const originalTestCase: TestCase = {
            name: 'original_prompt_test',
            input: 'You are CANN-ASSIST, a senior full-stack developer AI assistant integrated into VS Code. Your core capabilities include: Full-stack development: code generation, debugging, refactoring, testing, documentation. Context awareness: automatically detect project structure, coding style, dependencies. Tool integration: use read_file/search_files/run_command/check_lint when needed. Task decomposition: break complex tasks into actionable subtasks. Write a simple Hello World function in Python.',
            category: 'single_round'
        };
        
        const originalResult = await this.runTestCase(originalTestCase);
        
        // Test with optimized prompt (simulated by using shorter input)
        const optimizedTestCase: TestCase = {
            name: 'optimized_prompt_test',
            input: 'You are CANN-ASSIST, senior full-stack developer AI in VS Code. Core: Full-stack dev (code, debug, refactor, test, doc), context awareness, tool integration (read_file/search_files/run_command/check_lint), task decomposition. Write simple Hello World Python function.',
            category: 'single_round'
        };
        
        const optimizedResult = await this.runTestCase(optimizedTestCase);
        
        return {
            original: {
                inputTokens: originalResult.inputTokens || 0,
                responseTime: originalResult.responseTime,
                success: originalResult.success,
                qualityScore: originalResult.response ? this.evaluateResponseQuality(originalResult.response) : 0
            },
            optimized: {
                inputTokens: optimizedResult.inputTokens || 0,
                responseTime: optimizedResult.responseTime,
                success: optimizedResult.success,
                qualityScore: optimizedResult.response ? this.evaluateResponseQuality(optimizedResult.response) : 0
            },
            tokenReduction: ((originalResult.inputTokens || 0) - (optimizedResult.inputTokens || 0)) / (originalResult.inputTokens || 1),
            qualityPreservation: (optimizedResult.response ? this.evaluateResponseQuality(optimizedResult.response) : 0) >= 
                               ((originalResult.response ? this.evaluateResponseQuality(originalResult.response) : 0) * 0.95)
        };
    }

    async testPromptEffectiveness(): Promise<TestResult[]> {
        const testCases: TestCase[] = [
            {
                name: 'hello_world_test',
                input: '写一个简单的Hello World Python函数',
                category: 'single_round'
            },
            {
                name: 'react_hooks_test',
                input: '解释React Hooks的工作原理',
                category: 'single_round'
            },
            {
                name: 'database_optimization_test',
                input: '如何优化数据库查询性能？',
                category: 'single_round'
            }
        ];

        const results: TestResult[] = [];
        for (const testCase of testCases) {
            const result = await this.runTestCase(testCase);
            results.push(result);
        }
        
        return results;
    }

    async testChineseResponseRate(): Promise<number> {
        const testCases: TestCase[] = [
            { name: 'test1', input: '写一个排序算法', category: 'single_round' },
            { name: 'test2', input: '解释闭包概念', category: 'single_round' },
            { name: 'test3', input: '如何实现单例模式', category: 'single_round' }
        ];
        
        let chineseResponses = 0;
        for (const testCase of testCases) {
            const result = await this.runTestCase(testCase);
            if (result.response && this.isChineseResponse(result.response)) {
                chineseResponses++;
            }
        }
        
        return chineseResponses / testCases.length;
    }

    private isChineseResponse(response: string): boolean {
        // Simple check for Chinese characters
        const chineseRegex = /[\u4e00-\u9fff]/;
        return chineseRegex.test(response);
    }
}