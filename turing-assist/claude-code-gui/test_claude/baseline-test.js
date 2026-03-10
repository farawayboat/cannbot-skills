/**
 * Baseline Test Script - No System Prompt
 * =====================================
 * 
 * This script tests Claude CLI without any system prompt injection.
 * It serves as the baseline for performance and quality comparison.
 * 
 * Usage:
 *   node baseline-test.js
 * 
 * Features:
 * - Real Claude CLI calls (no mocking)
 * - Automated test execution
 * - Performance metrics collection
 * - Response quality analysis
 */

const { spawn } = require('child_process');
const fs = require('fs');
const path = require('path');

class BaselineTester {
    constructor() {
        this.testResults = [];
        this.startTime = Date.now();
    }

    async runTest(testCase) {
        console.log(`\n🧪 Running test: ${testCase.name}`);
        console.log(`📝 Input: "${testCase.input}"`);
        
        const startTime = Date.now();
        const result = await this.sendMessage(testCase.input);
        const endTime = Date.now();
        
        const metrics = {
            responseTimeMs: endTime - startTime,
            inputTokens: this.estimateTokenCount(testCase.input),
            outputTokens: this.estimateTokenCount(result.response),
            response: result.response,
            error: result.error
        };
        
        const testResult = {
            testCase: testCase,
            metrics: metrics
        };
        
        this.testResults.push(testResult);
        
        console.log(`✅ Completed in ${metrics.responseTimeMs}ms`);
        console.log(`📊 Tokens: input=${metrics.inputTokens}, output=${metrics.outputTokens}`);
        
        if (result.error) {
            console.log(`❌ Error: ${result.error}`);
        }
        
        return testResult;
    }

    async sendMessage(message) {
        return new Promise((resolve) => {
            const args = [
                '--output-format', 'stream-json',
                '--input-format', 'stream-json',
                '--verbose',
                '--permission-prompt-tool', 'stdio'
            ];

            console.log('🔧 Spawning Claude CLI process...');
            
            const claudeProcess = spawn('claude', args, {
                stdio: ['pipe', 'pipe', 'pipe'],
                shell: process.platform === 'win32',
                env: {
                    ...process.env,
                    FORCE_COLOR: '0',
                    NO_COLOR: '1',
                }
            });

            let rawOutput = '';
            let errorOutput = '';
            let assistantContent = '';
            let hasError = false;

            // Send message
            if (claudeProcess.stdin) {
                const userMessage = {
                    type: 'user',
                    session_id: '',
                    message: {
                        role: 'user',
                        content: [{ type: 'text', text: message }]
                    },
                    parent_tool_use_id: null,
                };
                claudeProcess.stdin.write(JSON.stringify(userMessage) + '\n');
                claudeProcess.stdin.end();
            }

            if (claudeProcess.stdout) {
                claudeProcess.stdout.on('data', (data) => {
                    const chunk = data.toString();
                    rawOutput += chunk;

                    const lines = rawOutput.split('\n');
                    rawOutput = lines.pop() || '';

                    for (const line of lines) {
                        if (line.trim()) {
                            try {
                                const jsonData = JSON.parse(line.trim());
                                if (jsonData.type === 'assistant' && jsonData.message?.content) {
                                    for (const content of jsonData.message.content) {
                                        if (content.type === 'text') {
                                            assistantContent += content.text;
                                        }
                                    }
                                }
                            } catch (error) {
                                // Ignore parsing errors
                            }
                        }
                    }
                });
            }

            if (claudeProcess.stderr) {
                claudeProcess.stderr.on('data', (data) => {
                    errorOutput += data.toString();
                });
            }

            claudeProcess.on('close', (code) => {
                if (code !== 0 && errorOutput.trim()) {
                    hasError = true;
                    resolve({ response: assistantContent, error: errorOutput.trim() });
                } else {
                    resolve({ response: assistantContent, error: null });
                }
            });

            claudeProcess.on('error', (error) => {
                resolve({ response: '', error: `Error running Claude: ${error.message}` });
            });

            // Timeout after 120 seconds
            setTimeout(() => {
                if (!hasError) {
                    claudeProcess.kill();
                    resolve({ response: assistantContent, error: 'Timeout after 120 seconds' });
                }
            }, 120000);
        });
    }

    estimateTokenCount(text) {
        // Simple token estimation (rough approximation)
        if (!text) return 0;
        return Math.ceil(text.length / 4);
    }

    async runAllTests() {
        const testCases = [
            {
                name: 'factorial_function',
                input: '写一个Python函数计算阶乘',
                category: 'code_generation'
            },
            {
                name: 'bug_debugging',
                input: '这个Python代码有什么问题：def add(a, b): return a + c',
                category: 'debugging'
            },
            {
                name: 'fibonacci_documentation',
                input: '为Python斐波那契函数生成文档',
                category: 'documentation'
            },
            {
                name: 'react_todo_app',
                input: '创建一个React Todo应用',
                category: 'complex_task'
            }
        ];

        console.log('╔════════════════════════════════════════════════════════════════╗');
        console.log('║                    Baseline Test - No System Prompt               ║');
        console.log('╚════════════════════════════════════════════════════════════════╝');

        for (const testCase of testCases) {
            await this.runTest(testCase);
            // Add small delay between tests to avoid rate limiting
            await new Promise(resolve => setTimeout(resolve, 1000));
        }

        this.generateReport();
    }

    generateReport() {
        const endTime = Date.now();
        const totalTime = endTime - this.startTime;
        
        console.log('\n╔════════════════════════════════════════════════════════════════╗');
        console.log('║                        TEST RESULTS - BASELINE                   ║');
        console.log('╚════════════════════════════════════════════════════════════════╝');
        
        console.log(`\n📊 Total Tests: ${this.testResults.length}`);
        console.log(`⏱️  Total Time: ${totalTime}ms`);
        
        let totalResponseTime = 0;
        let totalInputTokens = 0;
        let totalOutputTokens = 0;
        let successCount = 0;
        
        for (const result of this.testResults) {
            if (!result.metrics.error) {
                successCount++;
                totalResponseTime += result.metrics.responseTimeMs;
                totalInputTokens += result.metrics.inputTokens;
                totalOutputTokens += result.metrics.outputTokens;
            }
        }
        
        console.log(`✅ Success Rate: ${successCount}/${this.testResults.length} (${(successCount/this.testResults.length*100).toFixed(1)}%)`);
        console.log(`📈 Avg Response Time: ${successCount > 0 ? (totalResponseTime/successCount).toFixed(0) : 'N/A'}ms`);
        console.log(`🔤 Avg Input Tokens: ${successCount > 0 ? (totalInputTokens/successCount).toFixed(0) : 'N/A'}`);
        console.log(`🔤 Avg Output Tokens: ${successCount > 0 ? (totalOutputTokens/successCount).toFixed(0) : 'N/A'}`);
        
        // Save results to file
        const reportData = {
            testType: 'baseline',
            timestamp: new Date().toISOString(),
            totalTimeMs: totalTime,
            results: this.testResults
        };
        
        fs.writeFileSync(
            path.join(__dirname, 'baseline-test-results.json'),
            JSON.stringify(reportData, null, 2)
        );
        
        console.log(`\n💾 Results saved to: baseline-test-results.json`);
    }
}

// Run the test
const tester = new BaselineTester();
tester.runAllTests().catch(console.error);