// test_claude/stress-test.ts
import { PerformanceTestBase, TestCase, TestResult } from './performance-test-base';

export interface StressTestResult {
    concurrentUsers: number;
    duration: number;
    successRate: number;
    avgResponseTime: number;
    p95ResponseTime: number;
    throughput: number;
    resourceUsage: {
        avgCpu: number;
        peakMemory: number;
        totalDiskIo: number;
    };
    errorRate: number;
}

export class StressTest extends PerformanceTestBase {
    async testHighConcurrency(concurrentUsers: number, duration: number): Promise<StressTestResult> {
        const startTime = Date.now();
        const startResources = this.resourceMonitor.capture();
        
        // Generate test cases for concurrent users
        const testCases: TestCase[] = [];
        for (let i = 0; i < concurrentUsers; i++) {
            testCases.push({
                name: `stress_test_user_${i}`,
                input: `用户${i}的并发请求：实现一个高效的缓存系统`,
                category: 'stress'
            });
        }
        
        // Execute concurrent requests
        const promises = testCases.map(testCase => this.runTestCase(testCase));
        const results = await Promise.all(promises);
        
        const endTime = Date.now();
        const endResources = this.resourceMonitor.capture();
        
        // Calculate metrics
        const successCount = results.filter(r => r.success).length;
        const successRate = successCount / results.length;
        const responseTimes = results.map(r => r.responseTime);
        const avgResponseTime = responseTimes.reduce((sum, time) => sum + time, 0) / responseTimes.length;
        const sortedResponseTimes = [...responseTimes].sort((a, b) => a - b);
        const p95Index = Math.floor(sortedResponseTimes.length * 0.95);
        const p95ResponseTime = sortedResponseTimes[p95Index] || avgResponseTime;
        const totalTime = endTime - startTime;
        const throughput = results.length / (totalTime / 1000); // requests per second
        const errorRate = 1 - successRate;
        
        return {
            concurrentUsers,
            duration: totalTime,
            successRate,
            avgResponseTime,
            p95ResponseTime,
            throughput,
            resourceUsage: {
                avgCpu: (endResources.cpu + startResources.cpu) / 2,
                peakMemory: Math.max(endResources.memory, startResources.memory),
                totalDiskIo: endResources.diskIo - startResources.diskIo
            },
            errorRate
        };
    }

    async testLongRunning(duration: number): Promise<StressTestResult> {
        const startTime = Date.now();
        let currentMemory = this.resourceMonitor.capture().memory;
        let peakMemory = currentMemory;
        const results: TestResult[] = [];
        
        // Run for specified duration
        while (Date.now() - startTime < duration) {
            const testCase: TestCase = {
                name: `long_running_test_${Date.now()}`,
                input: '执行长时间运行测试',
                category: 'stress'
            };
            
            const result = await this.runTestCase(testCase);
            results.push(result);
            
            // Update memory usage
            currentMemory = this.resourceMonitor.capture().memory;
            peakMemory = Math.max(peakMemory, currentMemory);
            
            // Small delay to avoid overwhelming the system
            await new Promise(resolve => setTimeout(resolve, 100));
        }
        
        const endTime = Date.now();
        const totalTime = endTime - startTime;
        const successCount = results.filter(r => r.success).length;
        const successRate = successCount / results.length;
        const responseTimes = results.map(r => r.responseTime);
        const avgResponseTime = responseTimes.reduce((sum, time) => sum + time, 0) / responseTimes.length;
        const throughput = results.length / (totalTime / 1000);
        const errorRate = 1 - successRate;
        
        return {
            concurrentUsers: 1,
            duration: totalTime,
            successRate,
            avgResponseTime,
            p95ResponseTime: Math.max(...responseTimes),
            throughput,
            resourceUsage: {
                avgCpu: 50, // Mock value
                peakMemory,
                totalDiskIo: 1000 // Mock value
            },
            errorRate
        };
    }

    async testMemoryLeak(): Promise<boolean> {
        const initialMemory = this.resourceMonitor.capture().memory;
        
        // Perform multiple operations
        for (let i = 0; i < 100; i++) {
            const testCase: TestCase = {
                name: `memory_leak_test_${i}`,
                input: '内存泄漏测试',
                category: 'stress'
            };
            
            await this.runTestCase(testCase);
        }
        
        const finalMemory = this.resourceMonitor.capture().memory;
        const memoryGrowth = finalMemory - initialMemory;
        
        // If memory growth is more than 50MB, consider it a potential leak
        return memoryGrowth < 50;
    }
}