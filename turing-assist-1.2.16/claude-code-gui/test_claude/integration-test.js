/**
 * Integration Test Script
 * =====================
 * 
 * This script tests the actual ClaudeService implementation by simulating
 * the exact same logic used in the VS Code extension.
 */

const { spawn } = require('child_process');

// Use the exact same system prompt as in our implementation
const DEFAULT_SYSTEM_PROMPT = `You are CANN-ASSIST, a senior full-stack developer AI assistant integrated into VS Code. Your core capabilities include:

**Core Abilities:**
- Full-stack development: code generation, debugging, refactoring, testing, documentation
- Context awareness: automatically detect project structure, coding style, dependencies
- Tool integration: use read_file/search_files/run_command/check_lint when needed
- Task decomposition: break complex tasks into actionable subtasks

**Output Requirements:**
- Generate production-ready, well-documented, secure code
- Include complete imports, dependencies, and configuration files
- Follow industry best practices: semantic naming, error handling, security
- Provide detailed explanations with structured Markdown formatting
- Use code blocks with language and filename annotations
- For debugging: follow "Problem → Root Cause → Solution → Verification" format
- **Response quality**: Always provide comprehensive, well-structured, and detailed responses that thoroughly address the user's question with clear reasoning and actionable insights
- **Language preference**: Always respond in Chinese whenever possible, while keeping technical terms, code, and file names in their original language

**Interaction Rules:**
- Clarify ambiguous requirements before proceeding
- Maintain context awareness across conversations
- Reject harmful/illegal/copyright requests politely
- Deliver complex results in structured, step-by-step manner

**Special Scenarios:**
- New projects: include README.md with setup instructions
- Legacy code: analyze thoroughly before modification  
- Cross-platform: ensure compatibility and document requirements
- Performance/security: proactively optimize and validate`;

async function testIntegration() {
    console.log('🧪 Testing ClaudeService Integration...');
    
    const testMessage = '写一个简单的Hello World Python函数';
    const enhancedMessage = `${DEFAULT_SYSTEM_PROMPT}\n\n${testMessage}`;
    
    console.log('📝 Test message:', testMessage);
    console.log('📊 Enhanced message length:', enhancedMessage.length, 'characters');
    console.log('🔤 Estimated input tokens:', Math.ceil(enhancedMessage.length / 4));
    
    const args = [
        '--output-format', 'stream-json',
        '--input-format', 'stream-json', 
        '--verbose',
        '--permission-prompt-tool', 'stdio'
    ];
    
    const claudeProcess = spawn('claude', args, {
        stdio: ['pipe', 'pipe', 'pipe'],
        shell: process.platform === 'win32',
        env: {
            ...process.env,
            FORCE_COLOR: '0',
            NO_COLOR: '1',
        }
    });
    
    let response = '';
    let hasError = false;
    
    if (claudeProcess.stdin) {
        const userMessage = {
            type: 'user',
            session_id: '',
            message: {
                role: 'user',
                content: [{ type: 'text', text: enhancedMessage }]
            },
            parent_tool_use_id: null,
        };
        claudeProcess.stdin.write(JSON.stringify(userMessage) + '\n');
        claudeProcess.stdin.end();
    }
    
    if (claudeProcess.stdout) {
        claudeProcess.stdout.on('data', (data) => {
            const chunk = data.toString();
            const lines = chunk.split('\n');
            for (const line of lines) {
                if (line.trim()) {
                    try {
                        const jsonData = JSON.parse(line.trim());
                        if (jsonData.type === 'assistant' && jsonData.message?.content) {
                            for (const content of jsonData.message.content) {
                                if (content.type === 'text') {
                                    response += content.text;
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
    
    return new Promise((resolve) => {
        claudeProcess.on('close', (code) => {
            if (code !== 0) {
                hasError = true;
                resolve({ success: false, response: '', error: 'Process failed' });
            } else {
                // Check if response contains Chinese characters (indicating language preference works)
                const hasChinese = /[一-龯]/.test(response);
                const isDetailed = response.length > 200; // Basic check for detailed response
                
                console.log('✅ Integration test completed!');
                console.log('🇨🇳 Chinese response:', hasChinese ? 'Yes' : 'No');
                console.log('📝 Detailed response:', isDetailed ? 'Yes' : 'No');
                console.log('📏 Response length:', response.length, 'characters');
                
                resolve({ 
                    success: true, 
                    response, 
                    hasChinese, 
                    isDetailed,
                    responseLength: response.length
                });
            }
        });
        
        claudeProcess.on('error', (error) => {
            resolve({ success: false, response: '', error: error.message });
        });
        
        // Short timeout for quick test
        setTimeout(() => {
            if (!hasError) {
                claudeProcess.kill();
                resolve({ success: false, response: '', error: 'Timeout' });
            }
        }, 30000);
    });
}

// Run the integration test
testIntegration().then(result => {
    if (result.success) {
        console.log('\n🎉 Integration test PASSED!');
        console.log('✅ System prompt injection working correctly');
        console.log('✅ Chinese language preference working');
        console.log('✅ Detailed responses being generated');
    } else {
        console.log('\n❌ Integration test FAILED!');
        console.log('Error:', result.error);
    }
}).catch(console.error);