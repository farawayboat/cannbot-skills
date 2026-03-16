const vscode = require('vscode');

// Test script to verify configuration values
async function testConfiguration() {
    console.log('=== Testing Configuration Values ===');
    
    try {
        // Get the configuration
        const config = vscode.workspace.getConfiguration('claudeCodeGui');
        console.log('Configuration object:', config);
        
        // Test 1: Direct configuration access
        console.log('\n--- Test 1: Direct configuration access ---');
        const enableProcessPoolDirect = config.get('performance.enableProcessPool', false);
        console.log('performance.enableProcessPool:', enableProcessPoolDirect);
        
        // Test 2: Full path configuration access
        console.log('\n--- Test 2: Full path configuration access ---');
        const enableProcessPoolFull = config.get('claudeCodeGui.performance.enableProcessPool', false);
        console.log('claudeCodeGui.performance.enableProcessPool:', enableProcessPoolFull);
        
        // Test 3: Other performance configurations
        console.log('\n--- Test 3: Other performance configurations ---');
        const processPoolSize = config.get('performance.processPoolSize', 3);
        console.log('performance.processPoolSize:', processPoolSize);
        
        const enableContextCompression = config.get('performance.enableContextCompression', false);
        console.log('performance.enableContextCompression:', enableContextCompression);
        
        const sessionSyncEnabled = config.get('performance.sessionSyncEnabled', false);
        console.log('performance.sessionSyncEnabled:', sessionSyncEnabled);
        
        // Test 4: Check if section exists
        console.log('\n--- Test 4: Check sections ---');
        const hasPerformanceSection = config.has('performance');
        console.log('Has performance section:', hasPerformanceSection);
        
        // Test 5: Get all performance config
        console.log('\n--- Test 5: All performance config ---');
        const performanceConfig = config.get('performance', {});
        console.log('All performance config:', JSON.stringify(performanceConfig, null, 2));
        
        console.log('\n=== Test Complete ===');
        
    } catch (error) {
        console.error('Error during configuration test:', error);
    }
}

// Export for use in extension
if (typeof module !== 'undefined' && module.exports) {
    module.exports = { testConfiguration };
}

// Run if executed directly
if (require.main === module) {
    testConfiguration();
}
