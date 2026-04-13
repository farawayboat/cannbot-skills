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
 * Each team declares its dependencies in .claude-plugin/plugin.json:
 *   { "deps": { "agents": [...], "skills": [...] } }
 * Only declared agents and skills are installed for the selected team.
 */

import path from 'path';
import fs from 'fs';
import { fileURLToPath } from 'url';
import { execSync } from 'child_process';

const __dirname = path.dirname(fileURLToPath(import.meta.url));
const REPO_ROOT = path.resolve(__dirname, '../..');
const TEAMS_DIR = path.join(REPO_ROOT, 'ops/teams');
const SHARED_AGENTS_DIR = path.join(REPO_ROOT, 'ops/agents');
const SHARED_SKILLS_DIR = path.join(REPO_ROOT, 'ops/skills');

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
 * Load team dependency declarations from .claude-plugin/plugin.json.
 * Returns { agents: string[], skills: string[] } or null on failure.
 */
const loadTeamDeps = (teamDir) => {
  const manifestPath = path.join(teamDir, '.claude-plugin', 'plugin.json');
  try {
    const manifest = JSON.parse(fs.readFileSync(manifestPath, 'utf8'));
    return {
      agents: manifest.deps?.agents || [],
      skills: manifest.deps?.skills || [],
    };
  } catch {
    console.error(`[CANNBot] Failed to load ${manifestPath}, no agents/skills will be installed`);
    return null;
  }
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

  const cleanScript = path.join(SHARED_SKILLS_DIR, 'ascendc-docs-search/scripts/clean_markdown.py');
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
const buildBootstrapContent = (teamDir, teamName, depAgents) => {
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

  // Build @mention list from team's declared agents only
  const agentMentions = depAgents.map(a => `\`@${a}\``).join(', ');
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
 * Link only the team's declared skills from the shared ops/skills/ pool
 * into .opencode/skills/ for discovery. OpenCode expects a parent directory
 * containing skill subdirectories (each with SKILL.md), not individual paths.
 *
 * Also cleans up stale symlinks from a previously active team.
 */
const linkSkills = (depSkills, projectDir) => {
  const dstSkillsDir = path.join(projectDir, '.opencode', 'skills');
  fs.mkdirSync(dstSkillsDir, { recursive: true });

  const depSet = new Set(depSkills);

  // Phase 1: link declared skills
  for (const name of depSkills) {
    const src = path.join(SHARED_SKILLS_DIR, name);
    const dst = path.join(dstSkillsDir, name);
    if (!fs.existsSync(src)) {
      console.error(`[CANNBot] Declared skill "${name}" not found in ${SHARED_SKILLS_DIR}`);
      continue;
    }
    try {
      if (fs.lstatSync(dst).isSymbolicLink() && fs.readlinkSync(dst) === src) continue;
      fs.unlinkSync(dst);
    } catch {
      // dst doesn't exist, proceed
    }
    fs.symlinkSync(src, dst);
  }

  // Phase 2: remove stale symlinks that point into SHARED_SKILLS_DIR but are not in depSet
  try {
    for (const entry of fs.readdirSync(dstSkillsDir)) {
      const dst = path.join(dstSkillsDir, entry);
      try {
        if (!fs.lstatSync(dst).isSymbolicLink()) continue;
        const target = fs.readlinkSync(dst);
        if (!target.startsWith(SHARED_SKILLS_DIR)) continue;
        if (!depSet.has(entry)) {
          fs.unlinkSync(dst);
        }
      } catch {
        // skip unreadable entries
      }
    }
  } catch {
    // dstSkillsDir unreadable, skip cleanup
  }

  return dstSkillsDir;
};

/**
 * Link only the team's declared agents from the shared ops/agents/ pool
 * into .opencode/agents/ for @mention discovery.
 *
 * Also cleans up stale symlinks from a previously active team.
 */
const linkAgents = (depAgents, projectDir) => {
  const dstAgentsDir = path.join(projectDir, '.opencode', 'agents');
  fs.mkdirSync(dstAgentsDir, { recursive: true });

  const depSet = new Set(depAgents);

  // Phase 1: link declared agents
  for (const name of depAgents) {
    const src = path.join(SHARED_AGENTS_DIR, `${name}.md`);
    const dst = path.join(dstAgentsDir, `${name}.md`);
    if (!fs.existsSync(src)) {
      console.error(`[CANNBot] Declared agent "${name}" not found in ${SHARED_AGENTS_DIR}`);
      continue;
    }
    try {
      if (fs.lstatSync(dst).isSymbolicLink() && fs.readlinkSync(dst) === src) continue;
      fs.unlinkSync(dst);
    } catch {
      // dst doesn't exist, proceed
    }
    fs.symlinkSync(src, dst);
  }

  // Phase 2: remove stale symlinks that point into SHARED_AGENTS_DIR but are not in depSet
  try {
    for (const file of fs.readdirSync(dstAgentsDir)) {
      const dst = path.join(dstAgentsDir, file);
      try {
        if (!fs.lstatSync(dst).isSymbolicLink()) continue;
        const target = fs.readlinkSync(dst);
        if (!target.startsWith(SHARED_AGENTS_DIR)) continue;
        const agentName = file.replace(/\.md$/, '');
        if (!depSet.has(agentName)) {
          fs.unlinkSync(dst);
        }
      } catch {
        // skip unreadable entries
      }
    }
  } catch {
    // dstAgentsDir unreadable, skip cleanup
  }
};

export const CANNBotPlugin = async ({ client, directory }, options) => {
  const teamName = (options && options.team) || DEFAULT_TEAM;
  const teamDir = resolveTeam(teamName);
  if (!teamDir) return {};

  const deps = loadTeamDeps(teamDir) || { agents: [], skills: [] };
  let ascDevkitReady = false;

  // Link only team-declared agents and skills into project .opencode/
  linkAgents(deps.agents, directory);
  const teamSkillsDir = linkSkills(deps.skills, directory);

  return {
    // Register the linked skills directory for auto-discovery.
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

      const bootstrap = buildBootstrapContent(teamDir, teamName, deps.agents);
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
