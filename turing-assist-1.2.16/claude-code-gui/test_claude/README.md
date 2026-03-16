# Claude Service Test Scripts

This directory contains test scripts for testing Claude CLI integration.

## Test Scripts

### 1. test-claude-service.js

A comprehensive test script that mimics the behavior of `ClaudeService.ts` from the VSCode extension.

**Features:**
- ✅ Real Claude CLI calls (no mocking)
- ✅ Interactive text input
- ✅ Detailed output logging
- ✅ Same message format as ClaudeService.ts
- ✅ Session management (resume sessions)
- ✅ Permission request handling
- ✅ JSON stream parsing
- ✅ Error handling and timeout

**Usage:**

```bash
# Navigate to test directory
cd test_claude

# Run the test script
node test-claude-service.js
```

**Commands:**
- Type your message and press Enter to send it to Claude
- Type `clear` to start a new session
- Type `exit` to quit the test script

**What it does:**

1. **Starts a Claude CLI process** with the same arguments as the VSCode extension:
   - `--output-format stream-json`
   - `--input-format stream-json`
   - `--verbose`
   - `--permission-prompt-tool stdio`

2. **Sends messages** in the same JSON format as ClaudeService.ts:
   ```json
   {
     "type": "user",
     "session_id": "",
     "message": {
       "role": "user",
       "content": [{"type": "text", "text": "your message"}]
     },
     "parent_tool_use_id": null
   }
   ```

3. **Processes responses** from Claude CLI:
   - Parses JSON stream line by line
   - Handles different message types (system, message_start, content_block_delta, etc.)
   - Displays assistant responses in real-time
   - Manages session IDs for resuming conversations

4. **Handles permission requests**:
   - Detects when Claude requests permission to use tools
   - Automatically denies permissions (for testing purposes)
   - Logs permission request details

**Output includes:**
- 📤 Message being sent
- 🔧 Command arguments used
- 📨 Message JSON format
- ✅ Response time metrics
- 📦 Content chunks received
- 📝 Assistant text deltas
- 🔐 Permission requests
- 📊 Session information (model, tools, tokens)
- ⚠️  Errors and warnings

### 2. test-single-process.js

A simple single-process test script for basic Claude CLI testing.

**Usage:**

```bash
cd test_claude
node test-single-process.js
```

**Features:**
- Single message test
- System information display
- Performance metrics
- Token usage tracking

## Comparison with Direct CLI Usage

### Why results might differ:

1. **Message Format:**
   - **Test script:** Uses JSON format with `--input-format stream-json`
   - **Direct CLI:** Uses interactive text input
   - **Impact:** JSON format includes metadata (`session_id`, `parent_tool_use_id`) that may affect context

2. **Command Arguments:**
   - **Test script:** Uses `--verbose`, `--permission-prompt-tool stdio`
   - **Direct CLI:** May not have these flags
   - **Impact:** Verbose logging and permission handling may affect behavior

3. **Environment Variables:**
   - **Test script:** Sets `FORCE_COLOR=0`, `NO_COLOR=1`
   - **Direct CLI:** Uses default environment
   - **Impact:** Color settings may affect CLI output format

4. **Session Management:**
   - **Test script:** Can resume sessions with `--resume <session_id>`
   - **Direct CLI:** Each session is independent
   - **Impact:** Different session contexts lead to different responses

5. **Working Directory:**
   - **Test script:** Uses current working directory
   - **Direct CLI:** May use different directory
   - **Impact:** Different file system context

## Debugging Tips

### Enable Detailed Logging:

The test script already includes extensive logging. Look for:
- `[Test]` or `ClaudeService]` prefixes for detailed info
- Message types and subtypes
- JSON parsing errors
- Response times and metrics

### Compare Commands:

To see exactly what command the test script runs:

```bash
# The test script logs the command before running
# Look for lines starting with:
# 🔧 Command arguments:
```

### Test with Same Parameters:

To match direct CLI behavior, you can modify the test script:

```javascript
// Remove --verbose flag
const args = [
    '--output-format', 'stream-json',
    '--input-format', 'stream-json'
    // Remove: '--verbose'
];

// Remove permission handling
// Remove: '--permission-prompt-tool', 'stdio'
```

### Capture Full Output:

The test script displays:
- Full stdout output at the end
- Full stderr output if errors occur
- All JSON messages received
- Complete metrics

## Troubleshooting

### Claude CLI not found:

```bash
# Check if Claude CLI is installed
claude --version

# If not found, install it
npm install -g @anthropic-ai/claude
```

### Permission errors:

If you see permission request errors:
- The test script automatically denies permissions
- To allow permissions, modify the `_sendPermissionResponse` method
- Set `approved: true` instead of `false`

### Timeout issues:

The test script has a 120-second timeout. If you need more time:
```javascript
// Modify the timeout in _waitForResponse method
setTimeout(() => {
    // ...
}, 120000); // Change to desired timeout in ms
```

## Example Output

```
╔════════════════════════════════════════════════════════════════╗
║         Claude Service Test Script - Real CLI Integration          ║
╚════════════════════════════════════════════════════════════════╝

This script uses the same logic as ClaudeService.ts to call Claude CLI
Enter your messages below (type "exit" to quit, "clear" to clear session)

🆕 Starting new session...

💬 Enter your message (or "exit"/"clear"): What is 2+2?

╔════════════════════════════════════════════════════════════════╗
║ Message #1                                                    ║
╚════════════════════════════════════════════════════════════════╝

📤 Sending message to Claude...
   Message: What is 2+2?

🔧 Command arguments:
   --output-format stream-json --input-format stream-json --verbose --permission-prompt-tool stdio

🚀 Spawning Claude CLI process...

📨 Message JSON being sent:
   {
     "type": "user",
     "session_id": "",
     "message": {
       "role": "user",
       "content": [
         {
           "type": "text",
           "text": "What is 2+2?"
         }
       ]
     },
     "parent_tool_use_id": null
   }

✅ First response received in 1234ms

📦 Chunk #1 received (256 bytes)
   Processing 3 lines from this chunk

📨 Message type: system
   Subtype: init
📄 System message
   Session ID: abc123
   Model: claude-sonnet-4-5-20250929
   Tools: 12

📨 Message type: message_start
📨 Message Start
   Model: claude-sonnet-4-5-20250929
   ID: msg456

📨 Message type: content_block_delta
📝 Text delta: "2+2 equals 4."
   Total content length: 13 chars

📨 Message type: message_delta
📨 Message Delta
   Input Tokens: 15
   Output Tokens: 8
   Total Tokens: 23

📨 Message type: message_stop
✅ Message Stop
   Final content length: 13 chars

╔════════════════════════════════════════════════════════════════╗
║                    Process Closed                                  ║
╚════════════════════════════════════════════════════════════════╝

Exit code: 0
Total chunks: 1
Messages received: 5
Assistant content length: 13 chars

═════════════════════════════════════════════════════════════════
```

## Notes

- These test scripts use the **exact same logic** as the VSCode extension's `ClaudeService.ts`
- They are designed for **debugging and comparison** purposes
- No mocking - all calls are **real Claude CLI interactions**
- Perfect for understanding why VSCode extension results differ from direct CLI usage
