// test_claude_real/main-test-runner.ts
import { ClaudeCLITester } from './claude-cli-tester';

async function main() {
    console.log('🚀 Starting Real Claude CLI Performance Tests');
    console.log('===============================================');
    
    const tester = new ClaudeCLITester();
    
    try {
        // Test 1: Basic functionality test
        console.log('\n🧪 Test 1: Basic Functionality');
        const basicTest = await tester.executeClaudeTest(
            'Basic Hello World Test',
            '写一个简单的Hello World Python函数',
            {
                timeout: 30000,
                model: 'qwen3-max'
            }
        );
        
        // Test 2: Multi-round conversation simulation
        console.log('\n🧪 Test 2: Multi-round Conversation');
        const multiRoundTest = await tester.executeClaudeTest(
            'Multi-round React Todo App',
            '创建一个React Todo应用，包含添加、删除和编辑功能',
            {
                timeout: 45000,
                model: 'qwen3-max'
            }
        );
        
        // Test 3: Performance test with context compression
        console.log('\n🧪 Test 3: Context Compression Test');
        const longContext = `用户: 创建一个完整的Web应用
助手: 好的，我会创建一个完整的Web应用。
用户: 添加用户认证功能
助手: 我会添加JWT认证和用户管理。
用户: 实现数据库集成
助手: 我会使用PostgreSQL和ORM。
用户: 添加API文档
助手: 我会集成Swagger文档。
用户: 优化性能
助手: 我会添加缓存和查询优化。
用户: 添加单元测试
助手: 我会添加Jest和测试覆盖率。
用户: 部署到云平台
助手: 我会配置Docker和CI/CD。
用户: 现在请总结整个应用架构`;
        
        const contextTest = await tester.executeClaudeTest(
            'Long Context Compression Test',
            longContext,
            {
                timeout: 60000,
                model: 'qwen3-max'
            }
        );
        
        // Test 4: Error handling test
        console.log('\n🧪 Test 4: Error Handling Test');
        const errorTest = await tester.executeClaudeTest(
            'Error Handling Test',
            '这是一个测试错误处理的请求',
            {
                timeout: 15000,
                model: 'qwen3-max',
                additionalArgs: ['--max-tokens', '10'] // Very short response
            }
        );
        
        // Test 5: High concurrency simulation (sequential for now)
        console.log('\n🧪 Test 5: Concurrency Simulation');
        const concurrencyTests = [];
        for (let i = 0; i < 3; i++) {
            const test = await tester.executeClaudeTest(
                `Concurrent Test ${i + 1}`,
                `并发测试请求 ${i + 1}: 实现一个高效的缓存系统`,
                {
                    timeout: 30000,
                    model: 'qwen3-max'
                }
            );
            concurrencyTests.push(test);
        }
        
        // Save results
        tester.saveResultsToFile();
        tester.generateHTMLReport();
        
        // Print summary
        const results = tester.getResults();
        const passed = results.filter(r => r.success).length;
        const failed = results.filter(r => !r.success).length;
        const avgTime = results.reduce((sum, r) => sum + r.executionTime, 0) / results.length;
        
        console.log('\n📊 Test Summary:');
        console.log(`✅ Passed: ${passed}`);
        console.log(`❌ Failed: ${failed}`);
        console.log(`⏱️  Average execution time: ${avgTime.toFixed(2)}ms`);
        console.log(`📈 Total tests executed: ${results.length}`);
        
        if (failed === 0) {
            console.log('\n🎉 All tests passed! Real Claude CLI integration is working correctly.');
        } else {
            console.log('\n⚠️  Some tests failed. Please check the detailed report for more information.');
        }
        
        console.log('\n📁 Test output saved to: test_claude_real/test_output/');
        
    } catch (error) {
        console.error('💥 Test execution failed:', error);
        process.exit(1);
    }
}

// Run the tests
main().catch(console.error);