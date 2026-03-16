#!/usr/bin/env node

/**
 * Test runner for Claude Code GUI Enhanced Session Management and Caching System
 *
 * This script runs all tests in the test_claude directory to validate the implementation
 * of session state synchronization and advanced caching strategies.
 */

const fs = require('fs');
const path = require('path');
const { execSync } = require('child_process');

// Configuration
const TEST_DIR = './test_claude';
const TEST_FILES_PATTERN = /\.test\.ts$/;
const VITEST_CMD = 'npx vitest --run';

console.log('🧪 Running Claude Code GUI Enhanced Session Management Tests...\n');

function findTestFiles(dir: string): string[] {
    const testFiles: string[] = [];

    function walkDirectory(currentDir: string) {
        const files = fs.readdirSync(currentDir);

        for (const file of files) {
            const fullPath = path.join(currentDir, file);
            const stat = fs.statSync(fullPath);

            if (stat.isDirectory()) {
                walkDirectory(fullPath);
            } else if (TEST_FILES_PATTERN.test(file)) {
                testFiles.push(fullPath);
            }
        }
    }

    walkDirectory(dir);
    return testFiles;
}

function runTestFile(filePath: string): { success: boolean; output: string; error?: string } {
    try {
        console.log(`📋 Running test: ${path.basename(filePath)}`);

        // Try to run the specific test file
        const output = execSync(`${VITEST_CMD} ${filePath}`, {
            encoding: 'utf-8',
            cwd: path.dirname(require.main?.filename || '.'),
            stdio: ['pipe', 'pipe', 'pipe'] // Suppress output during run
        });

        console.log(`✅ Passed: ${path.basename(filePath)}\n`);
        return { success: true, output };
    } catch (error: any) {
        console.log(`❌ Failed: ${path.basename(filePath)}`);
        console.error(`   Error: ${error.stdout || error.message}\n`);
        return {
            success: false,
            output: error.stdout || '',
            error: error.message
        };
    }
}

function runAllTests() {
    console.log('🔍 Discovering test files...\n');

    const testFiles = findTestFiles(TEST_DIR);

    if (testFiles.length === 0) {
        console.log('⚠️  No test files found matching pattern:', TEST_FILES_PATTERN);
        return;
    }

    console.log(`📂 Found ${testFiles.length} test files:\n`);
    testFiles.forEach(file => console.log(`   • ${path.relative('.', file)}`));
    console.log('');

    let passedCount = 0;
    let failedCount = 0;
    const startTime = Date.now();

    for (const testFile of testFiles) {
        const result = runTestFile(testFile);
        if (result.success) {
            passedCount++;
        } else {
            failedCount++;
        }
    }

    const duration = Date.now() - startTime;

    console.log('📊 Test Results Summary:');
    console.log(`   Total: ${testFiles.length}`);
    console.log(`   Passed: ${passedCount}`);
    console.log(`   Failed: ${failedCount}`);
    console.log(`   Duration: ${duration}ms`);

    if (failedCount === 0) {
        console.log('\n🎉 All tests passed!');
        process.exit(0);
    } else {
        console.log(`\n💥 ${failedCount} test(s) failed.`);
        process.exit(1);
    }
}

// Additional helper to run tests with coverage if needed
function runTestsWithCoverage() {
    try {
        console.log('🔬 Running tests with coverage...');
        execSync('npx vitest run --coverage', {
            stdio: 'inherit',
            cwd: path.dirname(require.main?.filename || '.')
        });
        console.log('📊 Coverage report generated');
    } catch (error) {
        console.error('❌ Error running tests with coverage:', error);
    }
}

// Parse command line arguments
const args = process.argv.slice(2);

if (args.includes('--coverage')) {
    runTestsWithCoverage();
} else if (args.includes('--help') || args.includes('-h')) {
    console.log(`
Claude Code GUI Test Runner

Usage:
  node test_runner.js                 Run all tests
  node test_runner.js --coverage     Run tests with coverage
  node test_runner.js --help         Show this help

This script runs all tests in the test_claude directory to validate the implementation
of session state synchronization and advanced caching strategies.
    `);
} else {
    runAllTests();
}