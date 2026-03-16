// test_claude/run-tests.ts
import { PerformanceTestRunner } from './performance-test-runner';

async function main() {
    console.log('Starting Claude Code GUI Performance Tests...');
    console.log('===========================================');
    
    try {
        const runner = new PerformanceTestRunner();
        const results = await runner.runAllTests();
        const report = await runner.generateReport(results);
        
        console.log('\n=== Final Test Report ===');
        console.log(report);
        
        // Save report to file
        const fs = require('fs');
        fs.writeFileSync('performance_test_results.md', report);
        console.log('\n✅ Test report saved to performance_test_results.md');
        console.log('✅ All tests completed successfully!');
    } catch (error) {
        console.error('❌ Test execution failed:', error);
        process.exit(1);
    }
}

main();