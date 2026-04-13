/**
 * CANNBot plugin for OpenCode.ai
 *
 * Registers CANNBot skills for auto-discovery and injects AGENTS.md
 * orchestration context into the first user message of each session.
 *
 * Supports multiple teams via plugin options:
 *   ["cann-skills@...", {"team": "ops-direct-invoke"}]
 *   ["cann-skills@...", {"team": "pypto-op-orchestrator"}]
 *
 * Default team: ops-direct-invoke
 *
 * Equivalent to the Claude Code hooks (hooks.json + session-start),
 * but implemented as a native OpenCode JS plugin.
 */

import path from 'path';
import fs from 'fs';
import { fileURLToPath } from 'url';
import { execSync } from 'child_process';

const __dirname = path.dirname(fileURLToPath(import.meta.url));
const REPO_ROOT = path.resolve(__dirname, '../..');
const TEAMS_DIR = path.join(REPO_ROOT, 'ops/teams');

const DEFAULT_TEAM = 'ops-direct-invoke';
const CONTEXT_TAG = 'CANNBOT_CONTEXT';

/**
 * Resolve team directory and validate it exists.
 */
const resolveTeam = (teamName) => {
  const teamDir = path.join(TEAMS_DIR, teamName);
  if (!fs.existsSync(teamDir)) {
    const available = fs.readdirSync(TEAMS_DIR).filter(
      d => fs.existsSync(path.join(TEAMS_DIR, d, 'AGENTS.md'))
    );
    console.error(
      `[CANNBot] Team "${teamName}" not found. Available: ${available.join(', ')}`
    );
    return null;
  }
  return teamDir;
};

/**
 * Strip YAML frontmatter (--- ... ---) from markdown content.
 */
const stripFrontmatter = (content) => {
  const match = content.match(/^---\n[\s\S]*?\n---\n([\s\S]*)$/);
  return match ? match[1] : content;
};

/**
 * Lazily ensure asc-devkit is cloned and cleaned.
 * Only applicable to teams that use asc-devkit (e.g., ops-direct-invoke).
 */
const ensureAscDevkit = (teamDir) => {
  const devkitDir = path.join(teamDir, 'asc-devkit');
  if (fs.existsSync(devkitDir)) return devkitDir;

  try {
    execSync(
      `git clone --quiet https://gitcode.com/cann/asc-devkit.git "${devkitDir}"`,
      { stdio: 'ignore', timeout: 120000 }
    );
  } catch {
    return devkitDir;
  }

  const cleanScript = path.join(teamDir, 'skills/ascendc-docs-search/scripts/clean_markdown.py');
  if (fs.existsSync(devkitDir) && fs.existsSync(cleanScript)) {
    try {
      execSync(
        `python3 "${cleanScript}" --dir "${devkitDir}" --no-backup --quiet`,
        { stdio: 'ignore', timeout: 60000 }
      );
    } catch {
      // cleanup failed, non-fatal
    }
  }

  return devkitDir;
};

/**
 * Build the bootstrap context string for a given team.
 * Mirrors the logic in hooks/session-start (bash version).
 */
const buildBootstrapContent = (teamDir, teamName) => {
  const agentsMdPath = path.join(teamDir, 'AGENTS.md');
  if (!fs.existsSync(agentsMdPath)) return null;

  const raw = fs.readFileSync(agentsMdPath, 'utf8');
  const agentsContent = stripFrontmatter(raw);

  // Build path guide with absolute paths
  const workflowsDir = path.join(teamDir, 'workflows');
  const ascDevkitDir = path.join(teamDir, 'asc-devkit');

  let pathGuide = `## CANNBot Installation Paths (Team: ${teamName})\n`;

  if (fs.existsSync(workflowsDir)) {
    pathGuide += `
All \`workflows/\` references in this document resolve to absolute paths:
- \`workflows/task-prompts.md\` → \`${teamDir}/workflows/task-prompts.md\`
- \`workflows/development-guide.md\` → \`${teamDir}/workflows/development-guide.md\`
- \`workflows/scripts/init_operator_project.sh\` → \`${teamDir}/workflows/scripts/init_operator_project.sh\`
- \`workflows/scripts/verify_environment.sh\` → \`${teamDir}/workflows/scripts/verify_environment.sh\`
- \`workflows/templates/\` → \`${teamDir}/workflows/templates/\``;
  }

  if (fs.existsSync(ascDevkitDir) || teamName === 'ops-direct-invoke') {
    pathGuide += `\n- \`asc-devkit/\` → \`${ascDevkitDir}/\``;
  }

  pathGuide += `\n\nPaths starting with \`ops/{operator_name}/\` are relative to the user's current working directory.`;

  // Build agent list for tool mapping (from OpenCode-format agents)
  const agentsDir = path.join(REPO_ROOT, 'ops/agents');
  let agentNames = [];
  if (fs.existsSync(agentsDir)) {
    agentNames = fs.readdirSync(agentsDir)
      .filter(f => f.endsWith('.md'))
      .map(f => f.replace('.md', ''));
  }

  const agentMentions = agentNames.map(a => `\`@${a}\``).join(', ');
  const toolMapping = `## Tool Mapping for OpenCode

When AGENTS.md references Claude Code tools, substitute OpenCode equivalents:
- Subagent dispatch → Use OpenCode's \`@mention\` system (${agentMentions || 'see agents/ directory'})
- \`Read\`, \`Write\`, \`Edit\`, \`Bash\` → Your native tools
- \`skill\` tool → OpenCode's native \`skill\` tool`;

  return `<${CONTEXT_TAG}>
You are CANNBot - Ascend C Kernel Development Orchestrator.
Active team: ${teamName}

${pathGuide}

${toolMapping}

${agentsContent}
</${CONTEXT_TAG}>`;
};

/**
 * Symlink asc-devkit from team cache into the project root so that
 * verify_environment.sh (which uses the relative path "asc-devkit") can find it.
 */
const linkAscDevkit = (teamDir, projectDir) => {
  const src = path.join(teamDir, 'asc-devkit');
  const dst = path.join(projectDir, 'asc-devkit');
  if (!fs.existsSync(src)) return;
  try {
    if (fs.lstatSync(dst).isSymbolicLink() && fs.readlinkSync(dst) === src) return;
    fs.unlinkSync(dst);
  } catch {
    // dst doesn't exist, proceed
  }
  fs.symlinkSync(src, dst);
};

/**
 * Link OpenCode-format agent .md files into the project's .opencode/agents/ directory.
 * OpenCode discovers agents from .opencode/agents/ (not via config hook),
 * so we must place them there for @mention to work.
 *
 * Uses ops/agents/ (OpenCode-compatible format with mode/skills/permission fields),
 * NOT ops/teams/<team>/agents/ (Claude Code format with model: inherit).
 */
const linkAgents = (teamDir, projectDir) => {
  const srcAgentsDir = path.join(REPO_ROOT, 'ops/agents');
  if (!fs.existsSync(srcAgentsDir)) return;

  const dstAgentsDir = path.join(projectDir, '.opencode', 'agents');
  fs.mkdirSync(dstAgentsDir, { recursive: true });

  const agentFiles = fs.readdirSync(srcAgentsDir).filter(f => f.endsWith('.md'));
  for (const file of agentFiles) {
    const src = path.join(srcAgentsDir, file);
    const dst = path.join(dstAgentsDir, file);
    // Skip if already linked to the same target
    try {
      if (fs.lstatSync(dst).isSymbolicLink() && fs.readlinkSync(dst) === src) continue;
      fs.unlinkSync(dst);
    } catch {
      // dst doesn't exist, proceed
    }
    fs.symlinkSync(src, dst);
  }
};

export const CANNBotPlugin = async ({ client, directory }, options) => {
  const teamName = (options && options.team) || DEFAULT_TEAM;
  const teamDir = resolveTeam(teamName);
  if (!teamDir) return {};

  const teamSkillsDir = path.join(teamDir, 'skills');
  let ascDevkitReady = false;

  // Link agents into project .opencode/agents/ for @mention discovery
  linkAgents(teamDir, directory);

  return {
    // Register team skills directory for auto-discovery.
    config: async (config) => {
      config.skills = config.skills || {};
      config.skills.paths = config.skills.paths || [];
      if (fs.existsSync(teamSkillsDir) && !config.skills.paths.includes(teamSkillsDir)) {
        config.skills.paths.push(teamSkillsDir);
      }
    },

    // Inject AGENTS.md orchestration context into the first user message.
    'experimental.chat.messages.transform': async (_input, output) => {
      // Lazy asc-devkit setup (once per session)
      if (!ascDevkitReady) {
        ascDevkitReady = true;
        ensureAscDevkit(teamDir);
        linkAscDevkit(teamDir, directory);
      }

      const bootstrap = buildBootstrapContent(teamDir, teamName);
      if (!bootstrap || !output.messages.length) return;

      const firstUser = output.messages.find(m => m.info.role === 'user');
      if (!firstUser || !firstUser.parts.length) return;

      // Only inject once
      if (firstUser.parts.some(p => p.type === 'text' && p.text.includes(CONTEXT_TAG))) return;

      const ref = firstUser.parts[0];
      firstUser.parts.unshift({ ...ref, type: 'text', text: bootstrap });
    }
  };
};
