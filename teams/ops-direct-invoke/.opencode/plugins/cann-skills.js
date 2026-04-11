/**
 * CANNBot (ops-direct-invoke) plugin for OpenCode.ai
 *
 * Injects CANNBot bootstrap context via system prompt transform.
 * Skills are discovered via OpenCode's native skill tool from symlinked directory.
 * Agents are discovered from .opencode/agents/ or ~/.config/opencode/agents/.
 */

import path from 'path';
import fs from 'fs';
import os from 'os';
import { fileURLToPath } from 'url';

const __dirname = path.dirname(fileURLToPath(import.meta.url));

const extractAndStripFrontmatter = (content) => {
  const match = content.match(/^---\n([\s\S]*?)\n---\n([\s\S]*)$/);
  if (!match) return { frontmatter: {}, content };

  const frontmatterStr = match[1];
  const body = match[2];
  const frontmatter = {};

  for (const line of frontmatterStr.split('\n')) {
    const colonIdx = line.indexOf(':');
    if (colonIdx > 0) {
      const key = line.slice(0, colonIdx).trim();
      const value = line.slice(colonIdx + 1).trim().replace(/^["']|["']$/g, '');
      frontmatter[key] = value;
    }
  }

  return { frontmatter, content: body };
};

const normalizePath = (p, homeDir) => {
  if (!p || typeof p !== 'string') return null;
  let normalized = p.trim();
  if (!normalized) return null;
  if (normalized.startsWith('~/')) {
    normalized = path.join(homeDir, normalized.slice(2));
  } else if (normalized === '~') {
    normalized = homeDir;
  }
  return path.resolve(normalized);
};

export const CANNBotPlugin = async ({ client, directory }) => {
  const homeDir = os.homedir();
  const teamRoot = path.resolve(__dirname, '../..');
  const skillsDir = path.join(teamRoot, 'skills');
  const envConfigDir = normalizePath(process.env.OPENCODE_CONFIG_DIR, homeDir);
  const configDir = envConfigDir || path.join(homeDir, '.config/opencode');

  const getBootstrapContent = () => {
    // Load AGENTS.md as bootstrap context (CANNBot orchestrator instructions)
    const agentsPath = path.join(teamRoot, 'AGENTS.md');
    if (!fs.existsSync(agentsPath)) return null;

    const fullContent = fs.readFileSync(agentsPath, 'utf8');
    const { content } = extractAndStripFrontmatter(fullContent);

    const toolMapping = `**Tool Mapping for OpenCode:**
When skills reference tools you don't have, substitute OpenCode equivalents:
- \`TodoWrite\` -> \`todowrite\`
- \`Task\` tool with subagents -> Use OpenCode's subagent system (@mention)
- \`Skill\` tool -> OpenCode's native \`skill\` tool
- \`Read\`, \`Write\`, \`Edit\`, \`Bash\` -> Your native tools

**Skills location:**
CANNBot skills are in \`${configDir}/skills/cann/\` or project \`.opencode/skills/\`.
Use OpenCode's native \`skill\` tool to list and load skills.

**Agents available:**
- ascendc-kernel-architect (subagent) - Ascend C operator architecture design
- ascendc-kernel-developer (subagent) - Ascend C operator implementation
- ascendc-kernel-reviewer (subagent) - Ascend C operator code review`;

    return `<CANNBOT_CONTEXT>
You are CANNBot - Ascend C Kernel Development Orchestrator.

${content}

${toolMapping}
</CANNBOT_CONTEXT>`;
  };

  return {
    'experimental.chat.system.transform': async (_input, output) => {
      const bootstrap = getBootstrapContent();
      if (bootstrap) {
        (output.system ||= []).push(bootstrap);
      }
    }
  };
};
