// test-single-process.js
const { spawn } = require('child_process');
const os = require('os');

class ClaudeLoadTester {
    constructor() {
        this.metrics = {
            startTime: Date.now(),
            endTime: null,
            requests: 0,
            errors: 0,
            totalTokens: 0,
            outputMessages: []
        };
        this.messageCount = 0;
        this.assistantContent = '';
        this.chunkCount = 0;
        this.rawOutput = '';
    }

    async testSingleProcess(message = 'Hello, Claude! What is 2+2?') {
        console.log('🚀 Starting single process test...');
        console.log('📊 System Info:');
        console.log(`   CPUs: ${os.cpus().length}`);
        console.log(`   Total Memory: ${(os.totalmem() / 1024 / 1024 / 1024).toFixed(2)} GB`);
        console.log(`   Free Memory: ${(os.freemem() / 1024 / 1024 / 1024).toFixed(2)} GB`);
        console.log(`   Platform: ${os.platform()}`);
        console.log(`   Arch: ${os.arch()}`);
        console.log('');

        const claudePath = 'D:\\nodejs\\global\\claude.cmd';
        const args = [
            '--output-format', 'stream-json',
            '--input-format', 'stream-json',
            '--verbose'
        ];

        console.log('🔍 Spawning Claude CLI process...');
        console.log(`   Command: ${claudePath}`);
        console.log(`   Args: ${args.join(' ')}`);
        console.log(`   Note: Using Claude CLI default model configuration`);
        console.log('');

        // 使用 let 而不是 const，以便在闭包中访问
        let claudeProcess = spawn(claudePath, args, {
            stdio: ['pipe', 'pipe', 'pipe'],
            shell: true,
            env: {
                ...process.env,
                PATH: process.env.PATH
            }
        });

        let errorOutput = '';
        let responseReceived = false;
        let responseTime = 0;
        this.rawOutput = '';
        this.chunkCount = 0;

        const startTime = Date.now();

        const userMessage = {
            type: 'user',
            session_id: '',
            message: {
                role: 'user',
                content: [{ type: 'text', text: message }]
            },
            parent_tool_use_id: null
        };

        console.log('📤 Sending message to Claude...');
        console.log(`   Message: ${message}`);
        console.log(`   Message JSON: ${JSON.stringify(userMessage)}`);
        console.log('');

        claudeProcess.stdin.write(JSON.stringify(userMessage) + '\n');
        // 不调用 stdin.end()，保持 stdin 打开

        claudeProcess.stdout.on('data', (data) => {
            this.chunkCount++;
            const chunk = data.toString();
            console.log(`[Test] ══════════════════════════════════════════`);
            console.log(`[Test] Chunk #${this.chunkCount} received`);
            console.log(`[Test] Chunk size: ${chunk.length} bytes`);
            console.log(`[Test] Chunk preview: ${chunk.substring(0, 150)}`);
            console.log(`[Test] rawOutput BEFORE: ${this.rawOutput.length} bytes`);
            
            this.rawOutput += chunk;
            
            console.log(`[Test] rawOutput AFTER: ${this.rawOutput.length} bytes`);

            if (!responseReceived) {
                responseReceived = true;
                responseTime = Date.now() - startTime;
                console.log(`✅ First response received in ${responseTime}ms`);
                console.log('');
            }

            // Process JSON stream line by line - 使用正则表达式处理 Windows 和 Unix 行结束符
            const lines = this.rawOutput.split(/\r?\n/);
            console.log(`[Test] Split into ${lines.length} lines`);
            
            // 保留最后一个不完整的行
            const lastLine = lines.pop() || '';
            console.log(`[Test] Last line (incomplete): ${lastLine.substring(0, 100)}${lastLine.length > 100 ? '...' : ''}`);
            console.log(`[Test] Last line length: ${lastLine.length}`);
            
            this.rawOutput = lastLine;
            console.log(`[Test] rawOutput after pop: ${this.rawOutput.length} bytes`);
            console.log(`[Test] Processing ${lines.length} complete lines from this chunk`);

            for (let i = 0; i < lines.length; i++) {
                const line = lines[i];
                if (!line.trim()) {
                    console.log(`[Test]   Line ${i}: (empty)`);
                    continue;
                }
                
                console.log(`[Test]   Line ${i}: ${line.substring(0, 100)}${line.length > 100 ? '...' : ''}`);
                
                try {
                    const jsonData = JSON.parse(line.trim());
                    console.log(`[Test]   ✓ Parsed JSON type: ${jsonData.type}`);
                    this.processJsonData(jsonData, claudeProcess);
                } catch (error) {
                    console.log(`[Test]   ✗ Failed to parse JSON: ${error.message}`);
                    console.log(`[Test]   Line content: ${line.substring(0, 200)}`);
                }
            }
        });

        claudeProcess.stderr.on('data', (data) => {
            errorOutput += data.toString();
            console.log(`[Test] Stderr: ${data}`);
            this.metrics.errors++;
        });

        claudeProcess.on('close', (code) => {
            this.metrics.endTime = Date.now();
            this.metrics.requests++;
            
            const totalTime = this.metrics.endTime - this.metrics.startTime;
            
            console.log('');
            console.log('[Test] ════════════════════════════════════════════');
            console.log('[Test] Process Statistics:');
            console.log(`[Test]   Exit code: ${code}`);
            console.log(`[Test]   Total time: ${totalTime}ms`);
            console.log(`[Test]   Response time: ${responseTime}ms`);
            console.log(`[Test]   Total chunks received: ${this.chunkCount}`);
            console.log(`[Test]   Final rawOutput length: ${this.rawOutput.length} bytes`);
            console.log(`[Test]   Stderr length: ${errorOutput.length} bytes`);
            console.log(`[Test]   Messages received: ${this.messageCount}`);
            console.log(`[Test]   Total tokens: ${this.metrics.totalTokens}`);
            
            if (this.rawOutput.length > 0) {
                console.log('');
                console.log('[Test] Full stdout output:');
                console.log('─────────────────────────────────────────────────────');
                console.log(this.rawOutput);
                console.log('─────────────────────────────────────────────────────');
            }
            
            if (errorOutput.length > 0) {
                console.log('');
                console.log('[Test] Stderr output:');
                console.log('─────────────────────────────────────────────────────');
                console.log(errorOutput);
                console.log('─────────────────────────────────────────────────────');
            }
            
            console.log('═════════════════════════════════════════════');
            
            this.printMetrics();
        });

        claudeProcess.on('error', (error) => {
            console.log('[Test] Process error:', error.message);
            console.log('[Test] Error details:', error);
            this.metrics.errors++;
        });

        // Timeout after 120 seconds
        setTimeout(() => {
            if (!claudeProcess.killed) {
                console.log('');
                console.log('[Test] ⏱️  Process timeout (120s), killing...');
                console.log(`[Test]   Messages received: ${this.messageCount}`);
                console.log(`[Test]   Raw output length: ${this.rawOutput.length}`);
                console.log(`[Test]   Chunks received: ${this.chunkCount}`);
                console.log(`[Test]   Assistant content length: ${this.assistantContent.length}`);
                claudeProcess.kill();
                this.metrics.endTime = Date.now();
                this.printMetrics();
            }
        }, 120000);
    }

    processJsonData(jsonData, claudeProcess) {
        console.log(`[Test] ════════════════════════════════════════════`);
        console.log(`[Test] Processing message type: ${jsonData.type}`);
        if (jsonData.subtype) {
            console.log(`[Test]   Subtype: ${jsonData.subtype}`);
        }

        switch (jsonData.type) {
            case 'system':
                console.log('[Test] 📄 System message');
                if (jsonData.subtype === 'init') {
                    console.log(`[Test]   Session ID: ${jsonData.session_id}`);
                    console.log(`[Test]   Model: ${jsonData.model}`);
                    console.log(`[Test]   Tools: ${jsonData.tools ? jsonData.tools.length : 0}`);
                    
                    // 检查是否是 qwen 模型
                    if (jsonData.model && jsonData.model.includes('qwen')) {
                        console.log('[Test]   ℹ️  Using Qwen model format');
                    }
                }
                break;

            case 'message_start':
                console.log('[Test] 📨 Message Start');
                if (jsonData.message) {
                    console.log(`[Test]   Model: ${jsonData.message.model || 'default'}`);
                    console.log(`[Test]   ID: ${jsonData.message.id}`);
                }
                break;

            case 'content_block_start':
                console.log(`[Test] 📦 Content Block Start: ${jsonData.content_block.type}`);
                break;

            case 'content_block_delta':
                if (jsonData.delta && jsonData.delta.type === 'text_delta') {
                    const text = jsonData.delta.text;
                    this.assistantContent += text;
                    console.log(`[Test]   Text delta: "${text.replace(/\n/g, '\\n')}"`);
                    console.log(`[Test]   Assistant content length: ${this.assistantContent.length}`);
                    process.stdout.write(text);
                }
                break;

            case 'content_block_stop':
                console.log('[Test] 📦 Content Block Stop');
                break;

            case 'message_delta':
                console.log('[Test] 📨 Message Delta');
                if (jsonData.delta && jsonData.delta.stop_reason) {
                    console.log(`[Test]   Stop Reason: ${jsonData.delta.stop_reason}`);
                }
                if (jsonData.usage) {
                    console.log(`[Test]   Input Tokens: ${jsonData.usage.input_tokens}`);
                    console.log(`[Test]   Output Tokens: ${jsonData.usage.output_tokens}`);
                    
                    if (jsonData.usage.input_tokens) {
                        this.metrics.totalTokens += jsonData.usage.input_tokens;
                    }
                    if (jsonData.usage.output_tokens) {
                        this.metrics.totalTokens += jsonData.usage.output_tokens;
                    }
                }
                break;

            case 'message_stop':
                console.log('[Test] ✅ Message Stop');
                console.log(`[Test]   Total assistant content: ${this.assistantContent.length} chars`);
                break;

            case 'assistant':
                console.log('[Test] 🤖 Assistant message (Qwen format)');
                if (jsonData.message) {
                    console.log(`[Test]   Message ID: ${jsonData.message.id}`);
                    console.log(`[Test]   Role: ${jsonData.message.role}`);
                    console.log(`[Test]   Stop reason: ${jsonData.message.stop_reason}`);
                    
                    // Qwen 的 assistant 消息包含完整的 content
                    if (jsonData.message.content && Array.isArray(jsonData.message.content)) {
                        for (const item of jsonData.message.content) {
                            if (item.type === 'text') {
                                const text = item.text;
                                this.assistantContent += text;
                                console.log(`[Test]   Assistant text: ${text.substring(0, 100)}${text.length > 100 ? '...' : ''}`);
                                console.log(`[Test]   Assistant content length: ${this.assistantContent.length}`);
                                process.stdout.write(text);
                            }
                        }
                    }
                }
                break;

            case 'error':
                console.log('[Test] ❌ Error:');
                console.log(`[Test]   Type: ${jsonData.error.type}`);
                console.log(`[Test]   Message: ${jsonData.error.message}`);
                break;

            case 'ping':
                console.log('[Test] 🏓 Ping');
                break;

            case 'control_request':
                console.log('[Test] 🔐 Control Request:');
                console.log(`[Test]   Type: ${jsonData.request?.subtype}`);
                break;

            case 'control_response':
                console.log('[Test] 🔓 Control Response:');
                console.log(`[Test]   Subtype: ${jsonData.response?.subtype}`);
                break;

            case 'result':
                console.log('[Test] ✅ Result');
                if (jsonData.is_error) {
                    console.log(`[Test]   ⚠️  Error: ${jsonData.result}`);
                    console.log(`[Test]   Duration: ${jsonData.duration_ms}ms`);
                }
                // 当收到 result 时，结束 stdin
                if (claudeProcess && claudeProcess.stdin && !claudeProcess.stdin.destroyed) {
                    console.log('[Test]   Closing stdin...');
                    claudeProcess.stdin.end();
                }
                break;

            default:
                console.log(`[Test] 📄 Unknown type: ${jsonData.type}`);
                if (Object.keys(jsonData).length > 1) {
                    const keys = Object.keys(jsonData).filter(k => k !== 'type').join(', ');
                    console.log(`[Test]   Keys: ${keys}`);
                }
        }

        this.metrics.outputMessages.push(jsonData);
        this.messageCount++;
    }

    printMetrics() {
        console.log('');
        console.log('[Test] 📊 Final Metrics:');
        console.log('═════════════════════════════════════════════');
        console.log(`[Test]   Requests: ${this.metrics.requests}`);
        console.log(`[Test]   Errors: ${this.metrics.errors}`);
        console.log(`[Test]   Success Rate: ${this.metrics.requests > 0 ? '100%' : '0%'}`);
        console.log(`[Test]   Total Tokens: ${this.metrics.totalTokens}`);
        console.log(`[Test]   Messages: ${this.metrics.outputMessages.length}`);

        if (this.metrics.startTime && this.metrics.endTime) {
            const totalTime = this.metrics.endTime - this.metrics.startTime;
            console.log(`[Test]   Total Time: ${totalTime}ms`);
            if (totalTime > 0) {
                console.log(`[Test]   Requests/Second: ${(1000 / totalTime).toFixed(2)}`);
                console.log(`[Test]   Tokens/Second: ${(this.metrics.totalTokens / (totalTime / 1000)).toFixed(2)}`);
            }
        }

        console.log('═════════════════════════════════════════════');
    }
}

const tester = new ClaudeLoadTester();
tester.testSingleProcess();