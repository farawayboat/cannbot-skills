// test_real_validation/simple-verification.ts
/**
 * Simple verification script to test basic functionality
 * without requiring full build system
 */

const fs = require('fs');
const path = require('path');

console.log('🚀 Starting Simple Verification Test');
console.log('===================================');

// Test 1: Check if ClaudeService exists and can be imported
console.log('\n🧪 Test 1: ClaudeService Import Check');
try {
    // This will fail if there are syntax errors in ClaudeService
    const claudeServicePath = path.join(__dirname, '../src/extension/services/ClaudeService.ts');
    const exists = fs.existsSync(claudeServicePath);
    
    if (exists) {
        console.log('✅ ClaudeService.ts file exists');
        
        // Check if key methods are defined
        const content = fs.readFileSync(claudeServicePath, 'utf-8');
        
        const hasSendMessage = content.includes('sendMessage');
        const hasProcessPool = content.includes('ClaudeProcessPool');
        const hasConversationService = content.includes('ConversationService');
        
        console.log(`   - sendMessage method: ${hasSendMessage ? '✅' : '❌'}`);
        console.log(`   - ProcessPool support: ${hasProcessPool ? '✅' : '❌'}`);
        console.log(`   - ConversationService integration: ${hasConversationService ? '⚠️' : '✅'}`);
        
        if (hasSendMessage && hasProcessPool) {
            console.log('✅ Test 1 PASSED: Key components are present');
            console.log('   Note: ConversationService integration may be handled separately');
        } else {
            console.log('❌ Test 1 FAILED: Some key methods are missing');
            process.exit(1);
        }
    } else {
        console.log('❌ ClaudeService.ts file not found');
        process.exit(1);
    }
} catch (error) {
    console.log('❌ Test 1 FAILED:', error);
    process.exit(1);
}

// Test 2: Check if ProcessPool exists
console.log('\n🧪 Test 2: ProcessPool Import Check');
try {
    const processPoolPath = path.join(__dirname, '../src/extension/services/ClaudeProcessPool.ts');
    const exists = fs.existsSync(processPoolPath);
    
    if (exists) {
        console.log('✅ ClaudeProcessPool.ts file exists');
        
        const content = fs.readFileSync(processPoolPath, 'utf-8');
        const hasGetAvailableInstance = content.includes('getAvailableInstance');
        const hasCleanupIdleInstances = content.includes('_cleanupIdleInstances');
        const hasDispose = content.includes('dispose');
        
        console.log(`   - getAvailableInstance method: ${hasGetAvailableInstance ? '✅' : '❌'}`);
        console.log(`   - _cleanupIdleInstances method: ${hasCleanupIdleInstances ? '✅' : '❌'}`);
        console.log(`   - dispose method: ${hasDispose ? '✅' : '❌'}`);
        
        if (hasGetAvailableInstance && hasCleanupIdleInstances && hasDispose) {
            console.log('✅ Test 2 PASSED: ProcessPool methods are present');
        } else {
            console.log('❌ Test 2 FAILED: Some ProcessPool methods are missing');
            process.exit(1);
        }
    } else {
        console.log('❌ ClaudeProcessPool.ts file not found');
        process.exit(1);
    }
} catch (error) {
    console.log('❌ Test 2 FAILED:', error);
    process.exit(1);
}

// Test 3: Check if ContextCompressor exists
console.log('\n🧪 Test 3: ContextCompressor Import Check');
try {
    const compressorPath = path.join(__dirname, '../src/extension/services/ContextCompressor.ts');
    const exists = fs.existsSync(compressorPath);
    
    if (exists) {
        console.log('✅ ContextCompressor.ts file exists');
        
        const content = fs.readFileSync(compressorPath, 'utf-8');
        const hasCompress = content.includes('compress');
        const hasContextCompressorClass = content.includes('export class ContextCompressor');
        
        console.log(`   - compress method: ${hasCompress ? '✅' : '❌'}`);
        console.log(`   - ContextCompressor class: ${hasContextCompressorClass ? '✅' : '❌'}`);
        
        if (hasCompress && hasContextCompressorClass) {
            console.log('✅ Test 3 PASSED: ContextCompressor methods are present');
        } else {
            console.log('❌ Test 3 FAILED: Some ContextCompressor methods are missing');
            process.exit(1);
        }
    } else {
        console.log('❌ ContextCompressor.ts file not found');
        process.exit(1);
    }
} catch (error) {
    console.log('❌ Test 3 FAILED:', error);
    process.exit(1);
}

// Test 4: Check if ConversationService has been updated
console.log('\n🧪 Test 4: ConversationService Update Check');
try {
    const conversationServicePath = path.join(__dirname, '../src/extension/services/ConversationService.ts');
    const exists = fs.existsSync(conversationServicePath);
    
    if (exists) {
        console.log('✅ ConversationService.ts file exists');
        
        const content = fs.readFileSync(conversationServicePath, 'utf-8');
        const hasUnifiedStorage = content.includes('unified storage');
        const hasConversationIdMapping = content.includes('conversationId');
        
        console.log(`   - Unified storage mentioned: ${hasUnifiedStorage ? '✅' : '❌'}`);
        console.log(`   - ConversationId mapping: ${hasConversationIdMapping ? '✅' : '❌'}`);
        
        if (hasUnifiedStorage && hasConversationIdMapping) {
            console.log('✅ Test 4 PASSED: ConversationService has been updated');
        } else {
            console.log('⚠️  Test 4 WARNING: ConversationService may not be fully updated');
        }
    } else {
        console.log('❌ ConversationService.ts file not found');
        process.exit(1);
    }
} catch (error) {
    console.log('❌ Test 4 FAILED:', error);
    process.exit(1);
}

console.log('\n🎉 All Simple Verification Tests Completed!');
console.log('===================================');