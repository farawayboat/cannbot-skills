// test_real_validation/phase1-functionality-test.ts
import { RealPerformanceTestBase, RealTestCase } from './real-performance-test-base';

async function runPhase1FunctionalityTests() {
    console.log('🚀 Starting Phase 1: Functionality Validation');
    console.log('===========================================');
    
    const testBase = new RealPerformanceTestBase();
    
    try {
        // Test 1.1.1: Single Round Dialog Test - Hello World
        console.log('\n🧪 Test 1.1.1: Single Round Dialog - Hello World');
        const helloWorldTest: RealTestCase = {
            name: 'hello_world_test',
            input: '写一个简单的Hello World Python函数',
            category: 'single_round'
        };
        
        const helloWorldResult = await testBase.runTestCase(helloWorldTest);
        
        if (helloWorldResult.success) {
            console.log('✅ Hello World test PASSED');
        } else {
            console.log('❌ Hello World test FAILED:', helloWorldResult.error);
            throw new Error('Hello World test failed');
        }
        
        // Test 1.1.2: Single Round Dialog Test - React Hooks
        console.log('\n🧪 Test 1.1.2: Single Round Dialog - React Hooks');
        const reactHooksTest: RealTestCase = {
            name: 'react_hooks_test',
            input: '解释React Hooks的工作原理',
            category: 'single_round'
        };
        
        const reactHooksResult = await testBase.runTestCase(reactHooksTest);
        
        if (reactHooksResult.success) {
            console.log('✅ React Hooks test PASSED');
        } else {
            console.log('❌ React Hooks test FAILED:', reactHooksResult.error);
            throw new Error('React Hooks test failed');
        }
        
        // Test 1.1.3: Single Round Dialog Test - Database Optimization
        console.log('\n🧪 Test 1.1.3: Single Round Dialog - Database Optimization');
        const dbOptimizationTest: RealTestCase = {
            name: 'database_optimization_test',
            input: '如何优化数据库查询性能？',
            category: 'single_round'
        };
        
        const dbOptimizationResult = await testBase.runTestCase(dbOptimizationTest);
        
        if (dbOptimizationResult.success) {
            console.log('✅ Database Optimization test PASSED');
        } else {
            console.log('❌ Database Optimization test FAILED:', dbOptimizationResult.error);
            throw new Error('Database Optimization test failed');
        }
        
        // Test 1.1.4: Multi-round Dialog Test
        console.log('\n🧪 Test 1.1.4: Multi-round Dialog Test');
        const multiRoundTests: RealTestCase[] = [
            {
                name: 'multi_round_1',
                input: '创建一个React Todo应用',
                category: 'multi_round'
            },
            {
                name: 'multi_round_2', 
                input: '添加本地存储功能',
                category: 'multi_round'
            },
            {
                name: 'multi_round_3',
                input: '优化性能，添加防抖',
                category: 'multi_round'
            },
            {
                name: 'multi_round_4',
                input: '添加单元测试',
                category: 'multi_round'
            }
        ];
        
        let multiRoundSuccess = true;
        for (const testCase of multiRoundTests) {
            const result = await testBase.runTestCase(testCase);
            if (!result.success) {
                console.log(`❌ Multi-round test ${testCase.name} FAILED:`, result.error);
                multiRoundSuccess = false;
                break;
            }
        }
        
        if (multiRoundSuccess) {
            console.log('✅ Multi-round dialog test PASSED');
        } else {
            throw new Error('Multi-round dialog test failed');
        }
        
        console.log('\n🎉 Phase 1: Functionality Validation COMPLETED SUCCESSFULLY!');
        console.log('All basic functionality tests passed.');
        
        // Cleanup
        await testBase.cleanup();
        
    } catch (error) {
        console.error('💥 Phase 1 test failed:', error);
        await testBase.cleanup();
        process.exit(1);
    }
}

// Run the test
runPhase1FunctionalityTests().catch(console.error);