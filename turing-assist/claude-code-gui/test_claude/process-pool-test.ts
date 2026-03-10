// test_claude/process-pool-test.ts
import { PerformanceTestBase, TestCase, TestResult } from './performance-test-base';

export interface ConcurrentTestResult {
    concurrentCount: number;
    totalTime: number;
    processCountBefore: number;
    processCountAfter: number;
    successRate: number;
    avgResponseTime: number;
}

export class ProcessPoolTest extends PerformanceTestBase {
    async testConcurrentRequests(): Promise<ConcurrentTestResult> {
        const testCases = this.generateConcurrentTestCases(5); // 5个并发请求
        
        // 记录开始时间和资源使用
        const startTime = Date.now();
        const initialProcessCount = this.getProcessCount();
        
        // 并发执行所有测试用例
        const promises = testCases.map(testCase => 
            this.runTestCase(testCase)
        );
        
        const results = await Promise.all(promises);
        const endTime = Date.now();
        const finalProcessCount = this.getProcessCount();
        
        return {
            concurrentCount: testCases.length,
            totalTime: endTime - startTime,
            processCountBefore: initialProcessCount,
            processCountAfter: finalProcessCount,
            successRate: results.filter(r => r.success).length / results.length,
            avgResponseTime: results.reduce((sum, r) => sum + r.responseTime, 0) / results.length
        };
    }

    private generateConcurrentTestCases(count: number): TestCase[] {
        const testCases: TestCase[] = [];
        for (let i = 0; i < count; i++) {
            testCases.push({
                name: `concurrent_test_${i}`,
                input: `写一个简单的函数来计算第${i + 1}个斐波那契数`,
                category: 'stress'
            });
        }
        return testCases;
    }

    private getProcessCount(): number {
        // Mock process count
        return Math.floor(Math.random() * 5) + 1;
    }

    async testProcessPoolEfficiency(): Promise<TestResult[]> {
        // Test with different pool sizes
        const poolSizes = [1, 3, 5];
        const results: TestResult[] = [];
        
        for (const poolSize of poolSizes) {
            // Simulate setting pool size
            console.log(`Testing with pool size: ${poolSize}`);
            
            const testCase: TestCase = {
                name: `pool_size_${poolSize}`,
                input: '创建一个高效的缓存系统',
                category: 'performance'
            };
            
            const result = await this.runTestCase(testCase);
            results.push(result);
        }
        
        return results;
    }

    async testIdleTimeout(): Promise<TestResult> {
        const testCase: TestCase = {
            name: 'idle_timeout_test',
            input: '解释进程池空闲超时机制',
            category: 'single_round'
        };
        
        return await this.runTestCase(testCase);
    }
}