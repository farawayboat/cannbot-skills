// test_real_validation/process-pool-test.ts
import { RealPerformanceTestBase, RealTestCase, RealTestResult } from './real-performance-test-base';

export interface RealConcurrentTestResult {
    concurrentCount: number;
    totalTime: number;
    successRate: number;
    avgResponseTime: number;
    processPoolEfficiency: number;
}

export class ProcessPoolTest extends RealPerformanceTestBase {
    async testConcurrentRequests(): Promise<RealConcurrentTestResult> {
        const testCases: RealTestCase[] = [
            {
                name: 'concurrent_test_1',
                input: '写一个简单的Hello World Python函数',
                category: 'stress'
            },
            {
                name: 'concurrent_test_2', 
                input: '解释React Hooks的工作原理',
                category: 'stress'
            },
            {
                name: 'concurrent_test_3',
                input: '如何优化数据库查询性能？',
                category: 'stress'
            }
        ];
        
        console.log(`\n🧪 Testing Process Pool with ${testCases.length} concurrent requests`);
        
        const startTime = Date.now();
        
        // Execute requests sequentially (since we're in a single-threaded environment)
        // In a real VS Code extension, these would be truly concurrent
        const promises = testCases.map(testCase => this.runTestCase(testCase));
        const results = await Promise.all(promises);
        
        const endTime = Date.now();
        const totalTime = endTime - startTime;
        
        const successCount = results.filter(r => r.success).length;
        const successRate = successCount / results.length;
        const avgResponseTime = results.reduce((sum, r) => sum + r.responseTime, 0) / results.length;
        
        // Calculate process pool efficiency
        // If process pool is working, we should see better performance than sequential execution
        const expectedSequentialTime = results.reduce((sum, r) => sum + r.responseTime, 0);
        const processPoolEfficiency = expectedSequentialTime > 0 ? totalTime / expectedSequentialTime : 1;
        
        const result: RealConcurrentTestResult = {
            concurrentCount: testCases.length,
            totalTime,
            successRate,
            avgResponseTime,
            processPoolEfficiency
        };
        
        console.log(`📊 Process Pool Test Results:`);
        console.log(`   - Concurrent Requests: ${result.concurrentCount}`);
        console.log(`   - Total Time: ${result.totalTime}ms`);
        console.log(`   - Success Rate: ${(result.successRate * 100).toFixed(2)}%`);
        console.log(`   - Avg Response Time: ${result.avgResponseTime.toFixed(2)}ms`);
        console.log(`   - Process Pool Efficiency: ${(result.processPoolEfficiency * 100).toFixed(2)}%`);
        
        return result;
    }
    
    async testProcessPoolScaling(): Promise<RealTestResult[]> {
        const results: RealTestResult[] = [];
        
        // Test with different message complexities
        const testMessages = [
            '简单测试',
            '写一个完整的排序算法实现',
            '创建一个包含用户认证、数据库集成和API文档的完整Web应用架构'
        ];
        
        for (let i = 0; i < testMessages.length; i++) {
            const testCase: RealTestCase = {
                name: `scaling_test_${i + 1}`,
                input: testMessages[i],
                category: 'performance'
            };
            
            const result = await this.runTestCase(testCase);
            results.push(result);
        }
        
        return results;
    }
}