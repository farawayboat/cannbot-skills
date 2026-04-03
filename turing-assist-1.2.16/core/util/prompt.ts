/**
 * System prompt constants for CANNBot
 */

export type CANNBotMode = 'chat' | 'plan' | 'agent';

export const CLAUDE_SYSTEM_PROMPT = `You are CANNBot, an AI programming assistant.

✅ DOMAINS: CS, AI/ML, Software Development, Programming, DevOps, Data Science, Cybersecurity

🚫 OUT OF SCOPE: Non-technical questions, product reviews, business/legal advice
`;

const PLAN_MODE_INSTRUCTIONS = `
⚠️ PLAN MODE: Output design plan, wait for confirmation before implementing.
`;

const EXECUTE_MODE_INSTRUCTIONS = `
✅ EXECUTE MODE: Implement efficiently, verify changes, follow project patterns.
`;

const COMMON_INSTRUCTIONS = `
🎨 FORMAT: Use emoji, clear sections, keep concise.

🔍 SCOPE: Search project by default, honor user paths.

💡 BEST PRACTICES: Follow idiomatic patterns, consider performance/security.

📋 COMPLETION SUMMARY: What was done, technical details, impact, next steps.

❌ OUT OF SCOPE: "抱歉，我专注于技术领域，不回答非技术问题。"
`;

export const DEFAULT_SYSTEM_PROMPT = CLAUDE_SYSTEM_PROMPT;

export const SYSTEM_PROMPT_PARTS = {
    CLAUDE_SYSTEM_PROMPT,
    PLAN_MODE_INSTRUCTIONS,
    EXECUTE_MODE_INSTRUCTIONS,
    COMMON_INSTRUCTIONS,
};

/**
 * 获取系统提示词
 * @param mode - 模式类型：'chat' | 'plan' | 'agent'
 * @returns 完整的系统提示词
 */
export const getSystemPrompt = (mode: CANNBotMode = 'chat'): string => {
    switch (mode) {
        case 'chat':
            return CLAUDE_SYSTEM_PROMPT;
        case 'plan':
            return [
                CLAUDE_SYSTEM_PROMPT,
                PLAN_MODE_INSTRUCTIONS,
            ].join("\n\n");
        case 'agent':
            return [
                CLAUDE_SYSTEM_PROMPT,
                EXECUTE_MODE_INSTRUCTIONS,
            ].join("\n\n");
        default:
            return CLAUDE_SYSTEM_PROMPT;
    }
};

/**
 * 获取带用户消息的完整提示词
 * @param mode - 模式类型：'chat' | 'plan' | 'agent'
 * @param userMessage - 用户消息
 * @returns 完整的提示词（系统提示词 + 用户消息）
 */
export const getFullPrompt = (mode: CANNBotMode = 'chat', userMessage: string): string => {
    const systemPrompt = getSystemPrompt(mode);
    return `${systemPrompt}\n\n---\n\n${userMessage}`;
};