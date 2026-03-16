/**
 * Claude Service Test Script
 * ========================
 * 
 * This script tests the Claude CLI integration using the same logic as ClaudeService.ts
 * It allows you to input text messages and see the actual output from Claude CLI
 * 
 * Usage:
 *   node test-claude-service.js
 * 
 * Features:
 * - Real Claude CLI calls (no mocking)
 * - Interactive text input
 * - Detailed output logging
 * - Same message format as ClaudeService.ts
 * - Session management
 * - Permission handling
 */

const { spawn } = require('child_process');
const readline = require('readline');

class ClaudeServiceTester {
    constructor() {
        this._process = null;
        this._sessionId = null;
        this._messageCount = 0;
        this._assistantContent = '';
        this._rawOutput = '';
        this._pendingPermissionRequests = new Map();
        
        this._rl = readline.createInterface({
            input: process.stdin,
            output: process.stdout
        });
    }

    async start() {
        console.log('╔════════════════════════════════════════════════════════════════╗');
        console.log('║         Claude Service Test Script - Real CLI Integration          ║');
        console.log('╚════════════════════════════════════════════════════════════════╝');
        console.log('');
        console.log('This script uses the same logic as ClaudeService.ts to call Claude CLI');
        console.log('Enter your messages below (type "exit" to quit, "clear" to clear session)');
        console.log('');
        
        this._startNewSession();
    }

    async _startNewSession() {
        this._sessionId = null;
        this._assistantContent = '';
        this._rawOutput = '';
        this._messageCount = 0;
        console.log('🆕 Starting new session...');
        console.log('');
    }

    async sendMessage(message) {
        if (!message || message.trim() === '') {
            return;
        }

        this._messageCount++;
        console.log('╔════════════════════════════════════════════════════════════════╗');
        console.log(`║ Message #${this._messageCount}                                                    ║`);
        console.log('╚════════════════════════════════════════════════════════════════╝');
        console.log('');
        console.log('📤 Sending message to Claude...');
        console.log(`   Message: ${message}`);
        console.log('');

        const args = [
            '--output-format', 'stream-json',
            '--input-format', 'stream-json',
            '--verbose',
            '--permission-prompt-tool', 'stdio'
        ];

        if (this._sessionId) {
            args.push('--resume', this._sessionId);
            console.log(`📋 Resuming session: ${this._sessionId}`);
        } else {
            console.log('🆕 Creating new session');
        }

        console.log('');
        console.log('🔧 Command arguments:');
        console.log(`   ${args.join(' ')}`);
        console.log('');

        const claudePath = 'claude';
        
        console.log('🚀 Spawning Claude CLI process...');
        
        this._process = spawn(claudePath, args, {
            stdio: ['pipe', 'pipe', 'pipe'],
            shell: process.platform === 'win32',
            env: {
                ...process.env,
                FORCE_COLOR: '0',
                NO_COLOR: '1'
            }
        });

        this._rawOutput = '';
        this._assistantContent = '';

        const userMessage = {
            type: 'user',
            session_id: this._sessionId || '',
            message: {
                role: 'user',
                content: [{ type: 'text', text: message }]
            },
            parent_tool_use_id: null
        };

        console.log('');
        console.log('📨 Message JSON being sent:');
        console.log('   ' + JSON.stringify(userMessage, null, 2));
        console.log('');

        this._process.stdin.write(JSON.stringify(userMessage) + '\n');

        await this._waitForResponse();
    }

    async _waitForResponse() {
        return new Promise((resolve, reject) => {
            let errorOutput = '';
            let responseReceived = false;
            const startTime = Date.now();
            let chunkCount = 0;

            this._process.stdout.on('data', (data) => {
                chunkCount++;
                const chunk = data.toString();
                
                if (!responseReceived) {
                    responseReceived = true;
                    const responseTime = Date.now() - startTime;
                    console.log(`✅ First response received in ${responseTime}ms`);
                    console.log('');
                }

                this._rawOutput += chunk;

                const lines = this._rawOutput.split(/\r?\n/);
                this._rawOutput = lines.pop() || '';

                console.log(`📦 Chunk #${chunkCount} received (${chunk.length} bytes)`);
                console.log(`   Processing ${lines.length} lines from this chunk`);
                console.log('');

                for (const line of lines) {
                    if (line.trim()) {
                        try {
                            const jsonData = JSON.parse(line.trim());
                            this._processJsonData(jsonData);
                        } catch (error) {
                            console.log(`❌ Failed to parse JSON: ${error.message}`);
                            console.log(`   Line: ${line.substring(0, 100)}...`);
                        }
                    }
                }
            });

            this._process.stderr.on('data', (data) => {
                errorOutput += data.toString();
                console.log(`⚠️  Stderr: ${data}`);
            });

            this._process.on('close', (code) => {
                console.log('');
                console.log('╔════════════════════════════════════════════════════════════════╗');
                console.log('║                    Process Closed                                  ║');
                console.log('╚════════════════════════════════════════════════════════════════╝');
                console.log('');
                console.log(`Exit code: ${code}`);
                console.log(`Total chunks: ${chunkCount}`);
                console.log(`Messages received: ${this._messageCount}`);
                console.log(`Assistant content length: ${this._assistantContent.length} chars`);
                
                if (errorOutput.trim()) {
                    console.log('');
                    console.log('Stderr output:');
                    console.log(errorOutput);
                }

                console.log('');
                console.log('═════════════════════════════════════════════════════════════════');
                console.log('');
                
                resolve();
            });

            this._process.on('error', (error) => {
                console.log('');
                console.log('❌ Process error:', error.message);
                console.log('');
                reject(error);
            });

            setTimeout(() => {
                if (this._process && !this._process.killed) {
                    console.log('');
                    console.log('⏱️  Process timeout (120s), killing...');
                    this._process.kill();
                    resolve();
                }
            }, 120000);
        });
    }

    _processJsonData(jsonData) {
        console.log(`📨 Message type: ${jsonData.type}`);
        if (jsonData.subtype) {
            console.log(`   Subtype: ${jsonData.subtype}`);
        }

        switch (jsonData.type) {
            case 'system':
                console.log('📄 System message');
                if (jsonData.subtype === 'init') {
                    this._sessionId = jsonData.session_id;
                    console.log(`   Session ID: ${this._sessionId}`);
                    console.log(`   Model: ${jsonData.model}`);
                    console.log(`   Tools: ${jsonData.tools ? jsonData.tools.length : 0}`);
                }
                break;

            case 'message_start':
                console.log('📨 Message Start');
                if (jsonData.message) {
                    console.log(`   Model: ${jsonData.message.model || 'default'}`);
                    console.log(`   ID: ${jsonData.message.id}`);
                }
                break;

            case 'content_block_start':
                console.log(`📦 Content Block Start: ${jsonData.content_block.type}`);
                break;

            case 'content_block_delta':
                if (jsonData.delta && jsonData.delta.type === 'text_delta') {
                    const text = jsonData.delta.text;
                    this._assistantContent += text;
                    console.log(`📝 Text delta: "${text.replace(/\n/g, '\\n')}"`);
                    console.log(`   Total content length: ${this._assistantContent.length} chars`);
                    process.stdout.write(text);
                }
                break;

            case 'content_block_stop':
                console.log('📦 Content Block Stop');
                break;

            case 'message_delta':
                console.log('📨 Message Delta');
                if (jsonData.delta && jsonData.delta.stop_reason) {
                    console.log(`   Stop Reason: ${jsonData.delta.stop_reason}`);
                }
                if (jsonData.usage) {
                    console.log(`   Input Tokens: ${jsonData.usage.input_tokens}`);
                    console.log(`   Output Tokens: ${jsonData.usage.output_tokens}`);
                    console.log(`   Total Tokens: ${jsonData.usage.input_tokens + jsonData.usage.output_tokens}`);
                }
                break;

            case 'message_stop':
                console.log('✅ Message Stop');
                console.log(`   Final content length: ${this._assistantContent.length} chars`);
                break;

            case 'assistant':
                console.log('🤖 Assistant message');
                if (jsonData.message) {
                    console.log(`   Message ID: ${jsonData.message.id}`);
                    console.log(`   Role: ${jsonData.message.role}`);
                    console.log(`   Stop reason: ${jsonData.message.stop_reason}`);
                    
                    if (jsonData.message.content && Array.isArray(jsonData.message.content)) {
                        for (const item of jsonData.message.content) {
                            if (item.type === 'text') {
                                const text = item.text;
                                this._assistantContent += text;
                                console.log(`   Assistant text: ${text.substring(0, 100)}${text.length > 100 ? '...' : ''}`);
                                console.log(`   Total content length: ${this._assistantContent.length} chars`);
                                process.stdout.write(text);
                            }
                        }
                    }
                }
                break;

            case 'error':
                console.log('❌ Error');
                console.log(`   Type: ${jsonData.error.type}`);
                console.log(`   Message: ${jsonData.error.message}`);
                break;

            case 'control_request':
                console.log('🔐 Control Request');
                console.log(`   Type: ${jsonData.request?.subtype}`);
                
                if (jsonData.request?.subtype === 'can_use_tool') {
                    const requestId = jsonData.request_id;
                    const toolName = jsonData.request.tool_name || 'Unknown Tool';
                    const input = jsonData.request.input || {};
                    
                    console.log(`   Tool: ${toolName}`);
                    console.log(`   Request ID: ${requestId}`);
                    console.log(`   Input: ${JSON.stringify(input)}`);
                    
                    this._pendingPermissionRequests.set(requestId, {
                        requestId,
                        toolName,
                        input
                    });
                    
                    console.log('');
                    console.log('⚠️  Permission request detected!');
                    console.log('   Auto-denying for test purposes');
                    console.log('');
                    
                    this._sendPermissionResponse(requestId, false);
                }
                break;

            case 'control_response':
                console.log('🔓 Control Response');
                console.log(`   Subtype: ${jsonData.response?.subtype}`);
                break;

            case 'result':
                console.log('✅ Result');
                if (jsonData.is_error) {
                    console.log(`   ⚠️  Error: ${jsonData.result}`);
                }
                if (this._process && this._process.stdin && !this._process.stdin.destroyed) {
                    console.log('   Closing stdin...');
                    this._process.stdin.end();
                }
                break;

            default:
                console.log(`❓ Unknown type: ${jsonData.type}`);
        }

        console.log('');
    }

    _sendPermissionResponse(requestId, approved) {
        const pendingRequest = this._pendingPermissionRequests.get(requestId);
        if (!pendingRequest) {
            console.log(`❌ No pending permission request found for id: ${requestId}`);
            return;
        }

        this._pendingPermissionRequests.delete(requestId);

        if (!this._process?.stdin || this._process.stdin.destroyed) {
            console.log('❌ Cannot send permission response: stdin not available');
            return;
        }

        let response;
        if (approved) {
            response = {
                type: 'control_response',
                response: {
                    subtype: 'success',
                    request_id: requestId,
                    response: {
                        behavior: 'allow',
                        updatedInput: pendingRequest.input,
                        toolUseID: pendingRequest.toolUseId,
                    }
                }
            };
        } else {
            response = {
                type: 'control_response',
                response: {
                    subtype: 'success',
                    request_id: requestId,
                    response: {
                        behavior: 'deny',
                        message: 'User denied permission',
                        interrupt: true,
                        toolUseID: pendingRequest.toolUseId,
                    }
                }
            };
        }

        const responseJson = JSON.stringify(response) + '\n';
        console.log('📤 Sending permission response:');
        console.log('   ' + JSON.stringify(response, null, 2));
        console.log('');
        
        this._process.stdin.write(responseJson);
    }

    async run() {
        await this.start();

        const askForInput = () => {
            this._rl.question('💬 Enter your message (or "exit"/"clear"): ', async (input) => {
                const trimmedInput = input.trim();

                if (trimmedInput.toLowerCase() === 'exit') {
                    console.log('');
                    console.log('👋 Goodbye!');
                    this._rl.close();
                    process.exit(0);
                } else if (trimmedInput.toLowerCase() === 'clear') {
                    console.log('');
                    await this._startNewSession();
                    askForInput();
                } else if (trimmedInput) {
                    try {
                        await this.sendMessage(trimmedInput);
                        askForInput();
                    } catch (error) {
                        console.log('');
                        console.log('❌ Error:', error.message);
                        console.log('');
                        askForInput();
                    }
                } else {
                    askForInput();
                }
            });
        };

        askForInput();
    }
}

const tester = new ClaudeServiceTester();
tester.run().catch(error => {
    console.error('Fatal error:', error);
    process.exit(1);
});
