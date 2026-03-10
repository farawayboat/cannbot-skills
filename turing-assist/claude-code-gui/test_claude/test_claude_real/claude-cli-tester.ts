// test_claude_real/claude-cli-tester.ts
import * as cp from 'child_process';
import * as fs from 'fs';
import * as path from 'path';

export interface ClaudeTestResult {
    testName: string;
    success: boolean;
    executionTime: number;
    requestParams: any;
    response: string;
    error?: string;
    processInfo: {
        pid: number;
        exitCode: number | null;
        signal: NodeJS.Signals | null;
    };
    stdoutData: string[];
    stderrData: string[];
}

export class ClaudeCLITester {
    private testResults: ClaudeTestResult[] = [];
    private testOutputDir: string;

    constructor() {
        this.testOutputDir = path.join(__dirname, 'test_output');
        if (!fs.existsSync(this.testOutputDir)) {
            fs.mkdirSync(this.testOutputDir, { recursive: true });
        }
    }

    /**
     * Execute a real Claude CLI call with comprehensive logging
     */
    async executeClaudeTest(
        testName: string,
        inputMessage: string,
        options: {
            model?: string;
            cwd?: string;
            timeout?: number;
            additionalArgs?: string[];
        } = {}
    ): Promise<ClaudeTestResult> {
        const startTime = Date.now();
        const stdoutData: string[] = [];
        const stderrData: string[] = [];
        
        console.log(`\n🚀 Starting test: ${testName}`);
        console.log(`📝 Input message: ${inputMessage}`);
        console.log(`⚙️  Options:`, options);

        try {
            // Build Claude CLI arguments
            const args = [
                '--output-format', 'stream-json',
                '--input-format', 'stream-json',
                '--verbose',
                '--permission-prompt-tool', 'stdio'
            ];

            if (options.model) {
                args.push('--model', options.model);
            }

            if (options.additionalArgs) {
                args.push(...options.additionalArgs);
            }

            const cwd = options.cwd || process.cwd();
            
            console.log(`🔧 Executing: claude ${args.join(' ')}`);
            console.log(`📂 Working directory: ${cwd}`);

            // Create the child process
            const claudeProcess = cp.spawn('claude', args, {
                cwd: cwd,
                stdio: ['pipe', 'pipe', 'pipe'],
                shell: process.platform === 'win32',
                env: {
                    ...process.env,
                    FORCE_COLOR: '0',
                    NO_COLOR: '1',
                }
            });

            const requestParams = {
                command: 'claude',
                args: args,
                cwd: cwd,
                inputMessage: inputMessage,
                timestamp: new Date().toISOString()
            };

            // Log process info
            console.log(`📊 Process started - PID: ${claudeProcess.pid}`);

            // Handle stdin
            if (claudeProcess.stdin) {
                const inputJson = JSON.stringify({
                    type: 'user_input',
                    data: inputMessage
                }) + '\n';
                
                console.log(`📤 Sending input to stdin: ${inputJson.trim()}`);
                claudeProcess.stdin.write(inputJson);
                
                // End the input after a short delay
                setTimeout(() => {
                    if (claudeProcess.stdin && !claudeProcess.stdin.destroyed) {
                        console.log('⏹️  Ending stdin');
                        claudeProcess.stdin.end();
                    }
                }, 1000);
            }

            // Handle stdout
            if (claudeProcess.stdout) {
                claudeProcess.stdout.on('data', (data) => {
                    const chunk = data.toString();
                    stdoutData.push(chunk);
                    console.log(`📥 STDOUT: ${chunk.trim()}`);
                });
            }

            // Handle stderr
            if (claudeProcess.stderr) {
                claudeProcess.stderr.on('data', (data) => {
                    const chunk = data.toString();
                    stderrData.push(chunk);
                    console.log(`⚠️  STDERR: ${chunk.trim()}`);
                });
            }

            // Wait for process completion
            const timeout = options.timeout || 60000; // 60 seconds default
            const result = await Promise.race([
                new Promise<ClaudeTestResult>((resolve) => {
                    claudeProcess.on('close', (code, signal) => {
                        const endTime = Date.now();
                        const executionTime = endTime - startTime;
                        
                        console.log(`✅ Process completed - Exit code: ${code}, Signal: ${signal}`);
                        console.log(`⏱️  Execution time: ${executionTime}ms`);
                        
                        const fullResponse = stdoutData.join('');
                        const fullError = stderrData.join('');
                        
                        const testResult: ClaudeTestResult = {
                            testName,
                            success: code === 0,
                            executionTime,
                            requestParams,
                            response: fullResponse,
                            error: fullError || undefined,
                            processInfo: {
                                pid: claudeProcess.pid,
                                exitCode: code,
                                signal: signal
                            },
                            stdoutData,
                            stderrData
                        };
                        
                        this.testResults.push(testResult);
                        resolve(testResult);
                    });
                }),
                new Promise<ClaudeTestResult>((_, reject) => {
                    setTimeout(() => {
                        console.log(`⏰ Test timeout after ${timeout}ms`);
                        if (!claudeProcess.killed) {
                            claudeProcess.kill();
                        }
                        reject(new Error(`Test timeout after ${timeout}ms`));
                    }, timeout);
                })
            ]);

            return result;
        } catch (error) {
            const endTime = Date.now();
            const executionTime = endTime - startTime;
            
            console.log(`❌ Test failed: ${(error as Error).message}`);
            
            const testResult: ClaudeTestResult = {
                testName,
                success: false,
                executionTime,
                requestParams: {
                    inputMessage,
                    options,
                    timestamp: new Date().toISOString()
                },
                response: '',
                error: (error as Error).message,
                processInfo: {
                    pid: -1,
                    exitCode: null,
                    signal: null
                },
                stdoutData: [],
                stderrData: []
            };
            
            this.testResults.push(testResult);
            return testResult;
        }
    }

    /**
     * Save test results to file
     */
    saveResultsToFile(filename: string = 'claude_test_results.json'): void {
        const outputPath = path.join(this.testOutputDir, filename);
        fs.writeFileSync(outputPath, JSON.stringify(this.testResults, null, 2));
        console.log(`💾 Test results saved to: ${outputPath}`);
    }

    /**
     * Generate a detailed HTML report
     */
    generateHTMLReport(): void {
        const htmlContent = `
<!DOCTYPE html>
<html lang="en">
<head>
    <meta charset="UTF-8">
    <meta name="viewport" content="width=device-width, initial-scale=1.0">
    <title>Claude CLI Real Test Results</title>
    <style>
        body { font-family: Arial, sans-serif; margin: 20px; background: #f5f5f5; }
        .test-result { background: white; margin: 10px 0; padding: 15px; border-radius: 5px; box-shadow: 0 2px 4px rgba(0,0,0,0.1); }
        .success { border-left: 4px solid #4CAF50; }
        .failure { border-left: 4px solid #f44336; }
        .test-name { font-size: 18px; font-weight: bold; margin-bottom: 10px; }
        .execution-time { color: #666; font-size: 14px; }
        .request-params, .response, .error { 
            background: #f9f9f9; padding: 10px; margin: 10px 0; 
            border-radius: 3px; overflow-x: auto; 
        }
        pre { margin: 0; white-space: pre-wrap; word-wrap: break-word; }
        .summary { background: white; padding: 20px; border-radius: 5px; margin-bottom: 20px; }
        .summary h2 { margin-top: 0; }
        .stats { display: flex; gap: 20px; }
        .stat { text-align: center; }
        .stat-value { font-size: 24px; font-weight: bold; }
        .stat-label { color: #666; }
    </style>
</head>
<body>
    <h1>Claude CLI Real Test Results</h1>
    
    <div class="summary">
        <h2>Test Summary</h2>
        <div class="stats">
            <div class="stat">
                <div class="stat-value">${this.testResults.length}</div>
                <div class="stat-label">Total Tests</div>
            </div>
            <div class="stat">
                <div class="stat-value">${this.testResults.filter(r => r.success).length}</div>
                <div class="stat-label">Passed</div>
            </div>
            <div class="stat">
                <div class="stat-value">${this.testResults.filter(r => !r.success).length}</div>
                <div class="stat-label">Failed</div>
            </div>
            <div class="stat">
                <div class="stat-value">${this.testResults.reduce((sum, r) => sum + r.executionTime, 0) / this.testResults.length || 0}</div>
                <div class="stat-label">Avg Time (ms)</div>
            </div>
        </div>
    </div>

    ${this.testResults.map(result => `
    <div class="test-result ${result.success ? 'success' : 'failure'}">
        <div class="test-name">${result.testName} ${result.success ? '✅' : '❌'}</div>
        <div class="execution-time">Execution time: ${result.executionTime}ms</div>
        
        <div class="request-params">
            <strong>Request Parameters:</strong>
            <pre>${JSON.stringify(result.requestParams, null, 2)}</pre>
        </div>
        
        ${result.response ? `
        <div class="response">
            <strong>Response:</strong>
            <pre>${result.response}</pre>
        </div>
        ` : ''}
        
        ${result.error ? `
        <div class="error">
            <strong>Error:</strong>
            <pre>${result.error}</pre>
        </div>
        ` : ''}
        
        <div class="process-info">
            <strong>Process Info:</strong> PID=${result.processInfo.pid}, 
            Exit Code=${result.processInfo.exitCode}, 
            Signal=${result.processInfo.signal}
        </div>
    </div>
    `).join('')}
</body>
</html>
        `;
        
        const htmlPath = path.join(this.testOutputDir, 'claude_test_report.html');
        fs.writeFileSync(htmlPath, htmlContent);
        console.log(`📄 HTML report generated: ${htmlPath}`);
    }

    /**
     * Get test results
     */
    getResults(): ClaudeTestResult[] {
        return this.testResults;
    }

    /**
     * Clear test results
     */
    clearResults(): void {
        this.testResults = [];
    }
}