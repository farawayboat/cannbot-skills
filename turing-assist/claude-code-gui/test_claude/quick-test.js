/**
 * Quick Claude CLI Test
 * ====================
 * 
 * A simple test script to quickly verify Claude CLI is working
 * and compare output with different parameters
 */

const { spawn } = require('child_process');

async function quickTest(message, options = {}) {
    const {
        useVerbose = true,
        usePermissions = true,
        resumeSession = null
    } = options;

    console.log('╔══════════════════════════════════════════════════════════════╗');
    console.log('║                    Quick Claude CLI Test                          ║');
    console.log('╚══════════════════════════════════════════════════════════════╝');
    console.log('');
    console.log('Test Configuration:');
    console.log(`   Message: ${message}`);
    console.log(`   Verbose: ${useVerbose}`);
    console.log(`   Permissions: ${usePermissions}`);
    console.log(`   Resume Session: ${resumeSession || 'None'}`);
    console.log('');

    const args = [
        '--output-format', 'stream-json',
        '--input-format', 'stream-json'
    ];

    if (useVerbose) {
        args.push('--verbose');
    }

    if (usePermissions) {
        args.push('--permission-prompt-tool', 'stdio');
    }

    if (resumeSession) {
        args.push('--resume', resumeSession);
    }

    console.log('Command:');
    console.log(`   claude ${args.join(' ')}`);
    console.log('');

    return new Promise((resolve, reject) => {
        const claudeProcess = spawn('claude', args, {
            stdio: ['pipe', 'pipe', 'pipe'],
            shell: process.platform === 'win32',
            env: {
                ...process.env,
                FORCE_COLOR: '0',
                NO_COLOR: '1'
            }
        });

        let rawOutput = '';
        let assistantContent = '';
        let sessionId = null;
        let responseReceived = false;
        const startTime = Date.now();

        const userMessage = {
            type: 'user',
            session_id: resumeSession || '',
            message: {
                role: 'user',
                content: [{ type: 'text', text: message }]
            },
            parent_tool_use_id: null
        };

        console.log('Sending message...');
        console.log(JSON.stringify(userMessage, null, 2));
        console.log('');

        claudeProcess.stdin.write(JSON.stringify(userMessage) + '\n');

        claudeProcess.stdout.on('data', (data) => {
            if (!responseReceived) {
                responseReceived = true;
                const responseTime = Date.now() - startTime;
                console.log(`✅ First response: ${responseTime}ms`);
                console.log('');
            }

            rawOutput += data.toString();
            const lines = rawOutput.split(/\r?\n/);
            rawOutput = lines.pop() || '';

            for (const line of lines) {
                if (line.trim()) {
                    try {
                        const jsonData = JSON.parse(line.trim());
                        
                        if (jsonData.type === 'system' && jsonData.subtype === 'init') {
                            sessionId = jsonData.session_id;
                            console.log(`📄 Session ID: ${sessionId}`);
                            console.log(`📄 Model: ${jsonData.model}`);
                        }
                        
                        if (jsonData.type === 'content_block_delta' && jsonData.delta?.type === 'text_delta') {
                            const text = jsonData.delta.text;
                            assistantContent += text;
                            process.stdout.write(text);
                        }
                        
                        if (jsonData.type === 'message_stop') {
                            console.log('');
                            console.log('✅ Complete');
                            console.log(`   Content length: ${assistantContent.length} chars`);
                        }
                    } catch (error) {
                        console.log(`❌ Parse error: ${error.message}`);
                    }
                }
            }
        });

        claudeProcess.stderr.on('data', (data) => {
            console.log(`⚠️  Stderr: ${data}`);
        });

        claudeProcess.on('close', (code) => {
            console.log('');
            console.log('╔══════════════════════════════════════════════════════════════╗');
            console.log('║                       Results                                   ║');
            console.log('╚══════════════════════════════════════════════════════════════╝');
            console.log('');
            console.log(`Exit code: ${code}`);
            console.log(`Session ID: ${sessionId || 'None'}`);
            console.log(`Response time: ${Date.now() - startTime}ms`);
            console.log(`Content length: ${assistantContent.length} chars`);
            console.log('');
            
            resolve({
                sessionId,
                content: assistantContent,
                exitCode: code
            });
        });

        claudeProcess.on('error', (error) => {
            console.log(`❌ Process error: ${error.message}`);
            reject(error);
        });

        setTimeout(() => {
            if (!claudeProcess.killed) {
                console.log('⏱️  Timeout, killing process...');
                claudeProcess.kill();
                resolve({ sessionId, content: assistantContent, exitCode: -1 });
            }
        }, 60000);
    });
}

async function runTests() {
    const testMessage = 'What is 2+2?';
    
    console.log('Running multiple test configurations...\n');
    
    let previousSessionId = null;
    
    for (let i = 1; i <= 3; i++) {
        console.log(`\n\n═══════════════════════════════════════════════════════════════`);
        console.log(`TEST ${i}: ${testMessage}`);
        console.log(`═══════════════════════════════════════════════════════════════\n`);
        
        const result = await quickTest(testMessage, {
            useVerbose: i === 1,
            usePermissions: i === 2,
            resumeSession: i === 3 ? previousSessionId : null
        });
        
        if (result.sessionId) {
            previousSessionId = result.sessionId;
        }
        
        await new Promise(resolve => setTimeout(resolve, 2000));
    }
    
    console.log('\n\n═══════════════════════════════════════════════════════════════');
    console.log('All tests completed!');
    console.log('═══════════════════════════════════════════════════════════════\n');
}

if (require.main === module) {
    runTests().catch(error => {
        console.error('Fatal error:', error);
        process.exit(1);
    });
}

module.exports = { quickTest };
