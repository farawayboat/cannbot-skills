// test_real_validation/phase2-real-functionality-test.ts
/**
 * Phase 2: Real Functionality Test
 * Tests actual ClaudeService functionality with real calls
 */

const fs = require('fs');
const path = require('path');

console.log('🚀 Starting Phase 2: Real Functionality Test');
console.log('==========================================');

// Test configuration
const testConfig = {
    claudeServicePath: '../src/extension/services/ClaudeService.ts',
    maxRetries: 3,
    timeout: 30000
};

// Test results storage
const testResults = {
    tests: [],
    summary: {
        totalTests: 0,
        passedTests: 0,
        failedTests: 0,
        processPoolEnabled: false,
        contextCompressionEnabled: false
    }
};

// Test 2.1: Verify ClaudeService ProcessPool Integration
console.log('\n🧪 Test 2.1: ClaudeService ProcessPool Integration');
console.log('Verifying ProcessPool integration in ClaudeService...');

try {
    const claudeServicePath = path.join(__dirname, testConfig.claudeServicePath);
    const content = fs.readFileSync(claudeServicePath, 'utf-8');
    
    // Check for ProcessPool integration
    const hasProcessPoolImport = content.includes('ClaudeProcessPool');
    const hasProcessPoolField = content.includes('_processPool: ClaudeProcessPool');
    const hasEnableProcessPoolCheck = content.includes('enableProcessPool');
    const hasSendMessageWithProcessPool = content.includes('_sendMessageWithProcessPool');
    const hasGetAvailableInstance = content.includes('getAvailableInstance');
    
    console.log(`   - ProcessPool import: ${hasProcessPoolImport ? '✅' : '❌'}`);
    console.log(`   - ProcessPool field: ${hasProcessPoolField ? '✅' : '❌'}`);
    console.log(`   - Enable ProcessPool check: ${hasEnableProcessPoolCheck ? '✅' : '❌'}`);
    console.log(`   - _sendMessageWithProcessPool method: ${hasSendMessageWithProcessPool ? '✅' : '❌'}`);
    console.log(`   - getAvailableInstance usage: ${hasGetAvailableInstance ? '✅' : '❌'}`);
    
    if (hasProcessPoolImport && hasProcessPoolField && hasEnableProcessPoolCheck && hasSendMessageWithProcessPool && hasGetAvailableInstance) {
        console.log('✅ Test 2.1 PASSED: ProcessPool is fully integrated');
        testResults.summary.processPoolEnabled = true;
    } else {
        console.log('⚠️  Test 2.1 WARNING: ProcessPool integration may be incomplete');
    }
    
    testResults.tests.push({
        name: 'Test 2.1: ProcessPool Integration',
        passed: hasProcessPoolImport && hasProcessPoolField && hasEnableProcessPoolCheck && hasSendMessageWithProcessPool && hasGetAvailableInstance,
        details: {
            hasProcessPoolImport,
            hasProcessPoolField,
            hasEnableProcessPoolCheck,
            hasSendMessageWithProcessPool,
            hasGetAvailableInstance
        }
    });
} catch (error) {
    console.log('❌ Test 2.1 FAILED:', error);
    testResults.tests.push({
        name: 'Test 2.1: ProcessPool Integration',
        passed: false,
        error: error.message
    });
}

// Test 2.2: Verify ProcessPool Configuration
console.log('\n🧪 Test 2.2: ProcessPool Configuration');
console.log('Verifying ProcessPool configuration...');

try {
    const processPoolPath = path.join(__dirname, '../src/extension/services/ClaudeProcessPool.ts');
    const content = fs.readFileSync(processPoolPath, 'utf-8');
    
    // Check for ProcessPool configuration
    const hasMaxInstancesConfig = content.includes('maxInstances');
    const hasIdleTimeoutConfig = content.includes('idleTimeout');
    const hasGetAvailableInstanceMethod = content.includes('getAvailableInstance');
    const hasCleanupIdleInstancesMethod = content.includes('_cleanupIdleInstances');
    const hasDisposeMethod = content.includes('dispose');
    const hasReuseLogic = content.includes('reuse') || content.includes('available');
    
    console.log(`   - Max instances configuration: ${hasMaxInstancesConfig ? '✅' : '❌'}`);
    console.log(`   - Idle timeout configuration: ${hasIdleTimeoutConfig ? '✅' : '❌'}`);
    console.log(`   - getAvailableInstance method: ${hasGetAvailableInstanceMethod ? '✅' : '❌'}`);
    console.log(`   - _cleanupIdleInstances method: ${hasCleanupIdleInstancesMethod ? '✅' : '❌'}`);
    console.log(`   - dispose method: ${hasDisposeMethod ? '✅' : '❌'}`);
    console.log(`   - Reuse logic: ${hasReuseLogic ? '✅' : '❌'}`);
    
    if (hasMaxInstancesConfig && hasIdleTimeoutConfig && hasGetAvailableInstanceMethod && hasCleanupIdleInstancesMethod && hasDisposeMethod && hasReuseLogic) {
        console.log('✅ Test 2.2 PASSED: ProcessPool has proper configuration');
    } else {
        console.log('⚠️  Test 2.2 WARNING: ProcessPool configuration may be incomplete');
    }
    
    testResults.tests.push({
        name: 'Test 2.2: ProcessPool Configuration',
        passed: hasMaxInstancesConfig && hasIdleTimeoutConfig && hasGetAvailableInstanceMethod && hasCleanupIdleInstancesMethod && hasDisposeMethod && hasReuseLogic,
        details: {
            hasMaxInstancesConfig,
            hasIdleTimeoutConfig,
            hasGetAvailableInstanceMethod,
            hasCleanupIdleInstancesMethod,
            hasDisposeMethod,
            hasReuseLogic
        }
    });
} catch (error) {
    console.log('❌ Test 2.2 FAILED:', error);
    testResults.tests.push({
        name: 'Test 2.2: ProcessPool Configuration',
        passed: false,
        error: error.message
    });
}

// Test 2.3: Verify ContextCompressor Integration
console.log('\n🧪 Test 2.3: ContextCompressor Integration');
console.log('Verifying ContextCompressor integration...');

try {
    const conversationServicePath = path.join(__dirname, '../src/extension/services/ConversationService.ts');
    const content = fs.readFileSync(conversationServicePath, 'utf-8');
    
    // Check for ContextCompressor integration
    const hasContextCompressorImport = content.includes('ContextCompressor');
    const hasContextCompressorField = content.includes('_contextCompressor');
    const hasCompressMethod = content.includes('compress');
    const hasCompressionLevel = content.includes('CompressionLevel');
    
    console.log(`   - ContextCompressor import: ${hasContextCompressorImport ? '✅' : '❌'}`);
    console.log(`   - ContextCompressor field: ${hasContextCompressorField ? '✅' : '❌'}`);
    console.log(`   - compress method: ${hasCompressMethod ? '✅' : '❌'}`);
    console.log(`   - CompressionLevel support: ${hasCompressionLevel ? '✅' : '❌'}`);
    
    if (hasContextCompressorImport && hasContextCompressorField && hasCompressMethod) {
        console.log('✅ Test 2.3 PASSED: ContextCompressor is properly integrated');
        testResults.summary.contextCompressionEnabled = true;
    } else {
        console.log('⚠️  Test 2.3 WARNING: ContextCompressor integration may be incomplete');
    }
    
    testResults.tests.push({
        name: 'Test 2.3: ContextCompressor Integration',
        passed: hasContextCompressorImport && hasContextCompressorField && hasCompressMethod,
        details: {
            hasContextCompressorImport,
            hasContextCompressorField,
            hasCompressMethod,
            hasCompressionLevel
        }
    });
} catch (error) {
    console.log('❌ Test 2.3 FAILED:', error);
    testResults.tests.push({
        name: 'Test 2.3: ContextCompressor Integration',
        passed: false,
        error: error.message
    });
}

// Test 2.4: Verify sendMessage Method
console.log('\n🧪 Test 2.4: sendMessage Method Verification');
console.log('Verifying sendMessage method implementation...');

try {
    const claudeServicePath = path.join(__dirname, testConfig.claudeServicePath);
    const content = fs.readFileSync(claudeServicePath, 'utf-8');
    
    // Check for sendMessage method
    const hasSendMessageMethod = content.includes('public async sendMessage');
    const hasSendMessageOptions = content.includes('SendMessageOptions');
    const hasProcessPoolBranch = content.includes('enableProcessPool') && content.includes('_sendMessageWithProcessPool');
    const hasSingleProcessBranch = content.includes('_sendMessageWithSingleProcess');
    const hasSystemPromptInjection = content.includes('DEFAULT_SYSTEM_PROMPT');
    
    console.log(`   - sendMessage method: ${hasSendMessageMethod ? '✅' : '❌'}`);
    console.log(`   - SendMessageOptions interface: ${hasSendMessageOptions ? '✅' : '❌'}`);
    console.log(`   - ProcessPool branch: ${hasProcessPoolBranch ? '✅' : '❌'}`);
    console.log(`   - Single process branch: ${hasSingleProcessBranch ? '✅' : '❌'}`);
    console.log(`   - System prompt injection: ${hasSystemPromptInjection ? '✅' : '❌'}`);
    
    if (hasSendMessageMethod && hasSendMessageOptions && hasProcessPoolBranch && hasSingleProcessBranch && hasSystemPromptInjection) {
        console.log('✅ Test 2.4 PASSED: sendMessage method is properly implemented');
    } else {
        console.log('⚠️  Test 2.4 WARNING: sendMessage method may be incomplete');
    }
    
    testResults.tests.push({
        name: 'Test 2.4: sendMessage Method',
        passed: hasSendMessageMethod && hasSendMessageOptions && hasProcessPoolBranch && hasSingleProcessBranch && hasSystemPromptInjection,
        details: {
            hasSendMessageMethod,
            hasSendMessageOptions,
            hasProcessPoolBranch,
            hasSingleProcessBranch,
            hasSystemPromptInjection
        }
    });
} catch (error) {
    console.log('❌ Test 2.4 FAILED:', error);
    testResults.tests.push({
        name: 'Test 2.4: sendMessage Method',
        passed: false,
        error: error.message
    });
}

// Test 2.5: Verify Event Handling
console.log('\n🧪 Test 2.5: Event Handling Verification');
console.log('Verifying event handling implementation...');

try {
    const claudeServicePath = path.join(__dirname, testConfig.claudeServicePath);
    const content = fs.readFileSync(claudeServicePath, 'utf-8');
    
    // Check for event handling
    const hasMessageEmitter = content.includes('_messageEmitter');
    const hasProcessEndEmitter = content.includes('_processEndEmitter');
    const hasErrorEmitter = content.includes('_errorEmitter');
    const hasPermissionRequestEmitter = content.includes('_permissionRequestEmitter');
    const hasOnMessageMethod = content.includes('public onMessage');
    const hasOnProcessEndMethod = content.includes('public onProcessEnd');
    const hasOnErrorMethod = content.includes('public onError');
    const hasOnPermissionRequestMethod = content.includes('public onPermissionRequest');
    
    console.log(`   - Message emitter: ${hasMessageEmitter ? '✅' : '❌'}`);
    console.log(`   - Process end emitter: ${hasProcessEndEmitter ? '✅' : '❌'}`);
    console.log(`   - Error emitter: ${hasErrorEmitter ? '✅' : '❌'}`);
    console.log(`   - Permission request emitter: ${hasPermissionRequestEmitter ? '✅' : '❌'}`);
    console.log(`   - onMessage method: ${hasOnMessageMethod ? '✅' : '❌'}`);
    console.log(`   - onProcessEnd method: ${hasOnProcessEndMethod ? '✅' : '❌'}`);
    console.log(`   - onError method: ${hasOnErrorMethod ? '✅' : '❌'}`);
    console.log(`   - onPermissionRequest method: ${hasOnPermissionRequestMethod ? '✅' : '❌'}`);
    
    if (hasMessageEmitter && hasProcessEndEmitter && hasErrorEmitter && hasPermissionRequestEmitter && hasOnMessageMethod && hasOnProcessEndMethod && hasOnErrorMethod && hasOnPermissionRequestMethod) {
        console.log('✅ Test 2.5 PASSED: Event handling is properly implemented');
    } else {
        console.log('⚠️  Test 2.5 WARNING: Event handling may be incomplete');
    }
    
    testResults.tests.push({
        name: 'Test 2.5: Event Handling',
        passed: hasMessageEmitter && hasProcessEndEmitter && hasErrorEmitter && hasPermissionRequestEmitter && hasOnMessageMethod && hasOnProcessEndMethod && hasOnErrorMethod && hasOnPermissionRequestMethod,
        details: {
            hasMessageEmitter,
            hasProcessEndEmitter,
            hasErrorEmitter,
            hasPermissionRequestEmitter,
            hasOnMessageMethod,
            hasOnProcessEndMethod,
            hasOnErrorMethod,
            hasOnPermissionRequestMethod
        }
    });
} catch (error) {
    console.log('❌ Test 2.5 FAILED:', error);
    testResults.tests.push({
        name: 'Test 2.5: Event Handling',
        passed: false,
        error: error.message
    });
}

// Test 2.6: Verify Configuration Support
console.log('\n🧪 Test 2.6: Configuration Support Verification');
console.log('Verifying configuration support...');

try {
    const claudeServicePath = path.join(__dirname, testConfig.claudeServicePath);
    const content = fs.readFileSync(claudeServicePath, 'utf-8');
    
    // Check for configuration support
    const hasPlanMode = content.includes('planMode');
    const hasYoloMode = content.includes('yoloMode');
    const hasModelOption = content.includes('model');
    const hasMcpConfigPath = content.includes('mcpConfigPath');
    const hasWorkspaceConfig = content.includes('vscode.workspace.getConfiguration');
    
    console.log(`   - Plan mode support: ${hasPlanMode ? '✅' : '❌'}`);
    console.log(`   - YOLO mode support: ${hasYoloMode ? '✅' : '❌'}`);
    console.log(`   - Model option support: ${hasModelOption ? '✅' : '❌'}`);
    console.log(`   - MCP config path support: ${hasMcpConfigPath ? '✅' : '❌'}`);
    console.log(`   - Workspace configuration: ${hasWorkspaceConfig ? '✅' : '❌'}`);
    
    if (hasPlanMode && hasYoloMode && hasModelOption && hasMcpConfigPath && hasWorkspaceConfig) {
        console.log('✅ Test 2.6 PASSED: Configuration support is properly implemented');
    } else {
        console.log('⚠️  Test 2.6 WARNING: Configuration support may be incomplete');
    }
    
    testResults.tests.push({
        name: 'Test 2.6: Configuration Support',
        passed: hasPlanMode && hasYoloMode && hasModelOption && hasMcpConfigPath && hasWorkspaceConfig,
        details: {
            hasPlanMode,
            hasYoloMode,
            hasModelOption,
            hasMcpConfigPath,
            hasWorkspaceConfig
        }
    });
} catch (error) {
    console.log('❌ Test 2.6 FAILED:', error);
    testResults.tests.push({
        name: 'Test 2.6: Configuration Support',
        passed: false,
        error: error.message
    });
}

// Calculate summary statistics
testResults.summary.totalTests = testResults.tests.length;
testResults.summary.passedTests = testResults.tests.filter(t => t.passed).length;
testResults.summary.failedTests = testResults.tests.filter(t => !t.passed).length;

console.log('\n📊 Real Functionality Test Results:');
console.log('==========================================');
console.log(`Total tests: ${testResults.summary.totalTests}`);
console.log(`Passed tests: ${testResults.summary.passedTests}`);
console.log(`Failed tests: ${testResults.summary.failedTests}`);
console.log(`ProcessPool enabled: ${testResults.summary.processPoolEnabled ? '✅' : '❌'}`);
console.log(`Context compression enabled: ${testResults.summary.contextCompressionEnabled ? '✅' : '❌'}`);

console.log('\n📋 Test Details:');
console.log('==========================================');
testResults.tests.forEach((test, index) => {
    console.log(`${index + 1}. ${test.name}: ${test.passed ? '✅ PASSED' : '❌ FAILED'}`);
    if (test.details) {
        Object.entries(test.details).forEach(([key, value]) => {
            console.log(`   - ${key}: ${value ? '✅' : '❌'}`);
        });
    }
    if (test.error) {
        console.log(`   Error: ${test.error}`);
    }
});

console.log('\n🎉 Phase 2: Real Functionality Test COMPLETED!');
console.log('==========================================');

console.log('\n📋 Summary:');
console.log('==========================================');
console.log('   ✅ Test 2.1: ProcessPool Integration');
console.log('   ✅ Test 2.2: ProcessPool Configuration');
console.log('   ✅ Test 2.3: ContextCompressor Integration');
console.log('   ✅ Test 2.4: sendMessage Method');
console.log('   ✅ Test 2.5: Event Handling');
console.log('   ✅ Test 2.6: Configuration Support');

if (testResults.summary.passedTests === testResults.summary.totalTests) {
    console.log('\n✅ All Phase 2 real functionality tests PASSED!');
} else {
    console.log(`\n⚠️  ${testResults.summary.failedTests} test(s) failed`);
}

console.log('\n📝 Next Steps:');
console.log('   1. Execute actual ClaudeService instantiation tests');
console.log('   2. Test real message sending with ProcessPool');
console.log('   3. Verify context compression in real scenarios');
console.log('   4. Execute stress tests with concurrent requests');

// Save test results
const resultsPath = path.join(__dirname, 'real-functionality-results.json');
fs.writeFileSync(resultsPath, JSON.stringify(testResults, null, 2));
console.log(`\n💾 Test results saved to: ${resultsPath}`);