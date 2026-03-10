// test_claude/performance-test-base.ts
import { MockClaudeService } from './mock-claude-service';
import * as vscode from 'vscode';

export interface TestCase {
    name: string;
    input: string;
    expectedOutput?: string;
    category: 'single_round' | 'multi_round' | 'performance' | 'stress';
}

export interface TestResult {
    testCase: TestCase;
    success: boolean;
    responseTime: number;
    inputTokens?: number;
    outputTokens?: number;
    resourceUsage?: ResourceUsage;
    response?: string;
    error?: string;
}

export interface ResourceUsage {
    cpu: number;
    memory: number;
    diskIo: number;
}

export interface ResourceSnapshot {
    timestamp: number;
    cpu: number;
    memory: number;
    diskIo: number;
    network: number;
}

export class PerformanceTestBase {
    protected claudeService: MockClaudeService;
    protected resourceMonitor: ResourceMonitor;
    
    constructor(useOptimized: boolean = true) {
        // Create mock ClaudeService instance for testing
        this.claudeService = new MockClaudeService({
            workspaceState: {
                get: () => undefined,
                update: async () => {}
            },
            subscriptions: []
        });
        this.resourceMonitor = new ResourceMonitor();
    }
    
    async runTestCase(testCase: TestCase): Promise<TestResult> {
        const startTime = Date.now();
        const startResources = this.resourceMonitor.capture();
        
        try {
            // For testing purposes, we'll simulate the response
            // In a real test, this would call the actual Claude service
            const response = await this.simulateSendMessage(testCase.input);
            const endTime = Date.now();
            const endResources = this.resourceMonitor.capture();
            
            return {
                testCase,
                success: true,
                responseTime: endTime - startTime,
                inputTokens: this.estimateTokens(testCase.input),
                outputTokens: this.estimateTokens(response),
                resourceUsage: {
                    cpu: endResources.cpu - startResources.cpu,
                    memory: endResources.memory - startResources.memory,
                    diskIo: endResources.diskIo - startResources.diskIo
                },
                response
            };
        } catch (error) {
            const endTime = Date.now();
            return {
                testCase,
                success: false,
                responseTime: endTime - startTime,
                error: error instanceof Error ? error.message : String(error)
            };
        }
    }

    private async simulateSendMessage(input: string): Promise<string> {
        // Simulate Claude response based on input
        if (input.includes('Hello World')) {
            return '```python\ndef hello_world():\n    print("Hello, World!")\n\nhello_world()\n```';
        } else if (input.includes('React Hooks')) {
            return 'React Hooks是React 16.8引入的特性，允许你在不编写class的情况下使用state和其他React特性。主要Hooks包括：\n\n1. **useState**: 添加state到函数组件\n2. **useEffect**: 执行副作用操作\n3. **useContext**: 订阅React Context\n4. **useReducer**: 复杂state逻辑\n5. **useCallback**: 记忆化回调函数\n6. **useMemo**: 记忆化计算结果\n7. **useRef**: 访问DOM元素或保持可变值';
        } else if (input.includes('数据库查询性能')) {
            return '优化数据库查询性能的主要方法：\n\n1. **索引优化**: 为常用查询字段创建合适的索引\n2. **查询重写**: 避免SELECT *, 使用具体字段\n3. **分页处理**: 使用LIMIT/OFFSET避免大数据集\n4. **连接优化**: 减少不必要的JOIN操作\n5. **缓存策略**: 实现查询结果缓存\n6. **分区表**: 对大表进行水平分区\n7. **执行计划分析**: 使用EXPLAIN分析查询计划';
        } else {
            return `这是一个对"${input}"的详细回答。该回答包含了相关的技术细节、最佳实践和代码示例。`;
        }
    }

    protected estimateTokens(text: string): number {
        // Simple token estimation: 1 token per 4 characters
        return Math.ceil(text.length / 4);
    }

    protected evaluateResponseQuality(response: string): number {
        // Simple quality evaluation based on response length and content
        if (!response || response.length < 10) {
            return 1;
        } else if (response.length < 50) {
            return 2;
        } else if (response.length < 100) {
            return 3;
        } else if (response.length < 200) {
            return 4;
        } else {
            return 5;
        }
    }
}

export class ResourceMonitor {
    capture(): ResourceSnapshot {
        return {
            timestamp: Date.now(),
            cpu: this.getCpuUsage(),
            memory: this.getMemoryUsage(),
            diskIo: this.getDiskIo(),
            network: this.getNetworkUsage()
        };
    }
    
    private getCpuUsage(): number {
        // Mock CPU usage
        return Math.random() * 100;
    }
    
    private getMemoryUsage(): number {
        // Get current process memory usage in MB
        const memory = process.memoryUsage();
        return memory.rss / 1024 / 1024;
    }
    
    private getDiskIo(): number {
        // Mock disk I/O
        return Math.random() * 1000;
    }
    
    private getNetworkUsage(): number {
        // Mock network usage
        return Math.random() * 1000;
    }
}