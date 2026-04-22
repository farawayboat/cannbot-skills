#!/usr/bin/env node
/**
 * CANNBot postinstall hook.
 *
 * Runs once at `opencode plugin install cannbot@...` (or `npm/bun install`)
 * and pre-clones the default team's external repo (asc-devkit) into
 * ~/.cache/cannbot/<team>/. Keeping the heavy network I/O here means every
 * subsequent `opencode` startup is zero-network — plugin init just reads
 * local manifest + .md files.
 *
 * Design constraints:
 * - Non-fatal: a network failure or missing `git` must NOT break plugin
 *   install. Warn and exit 0; the plugin's shell.env hook has a lazy
 *   fallback that will retry on first real use.
 * - Opt-out via env vars for CI / offline / minimal installs:
 *     CANNBOT_POSTINSTALL_SKIP=1   → skip entirely
 *     CANNBOT_POSTINSTALL_TEAM=<n> → clone a specific team's deps
 *     CANNBOT_DATA_DIR=<path>      → honored (same override as runtime)
 * - Team scope: default is ops-direct-invoke only. pypto/ is large and
 *   rarely used; its clone happens lazily at runtime when a user actually
 *   selects that team.
 */
import fs from 'node:fs';
import os from 'node:os';
import path from 'node:path';
import { execFile } from 'node:child_process';
import { promisify } from 'node:util';

const execFileAsync = promisify(execFile);

const warn = (msg) => { try { console.error(`[cannbot postinstall] ${msg}`); } catch {} };
const info = (msg) => { try { console.log(`[cannbot postinstall] ${msg}`); } catch {} };

if (process.env.CANNBOT_POSTINSTALL_SKIP === '1') {
  info('skipped via CANNBOT_POSTINSTALL_SKIP=1');
  process.exit(0);
}

const team = process.env.CANNBOT_POSTINSTALL_TEAM || 'ops-direct-invoke';

const cannbotDataRoot = () => {
  const override = process.env.CANNBOT_DATA_DIR;
  if (override && path.isAbsolute(override)) return override;
  const xdg = process.env.XDG_CACHE_HOME;
  if (xdg && path.isAbsolute(xdg)) return path.join(xdg, 'cannbot');
  const home = process.env.HOME || os.homedir();
  if (home) return path.join(home, '.cache', 'cannbot');
  return path.join(os.tmpdir(), 'cannbot');
};

const isUsableClone = (dir) => {
  try { return fs.statSync(path.join(dir, '.git', 'HEAD')).isFile(); }
  catch { return false; }
};

const rmRfQuiet = (target) => {
  try { fs.rmSync(target, { recursive: true, force: true }); } catch {}
};

const cloneRepo = async (url, dstDir) => {
  if (isUsableClone(dstDir)) return true;
  try { fs.mkdirSync(path.dirname(dstDir), { recursive: true }); }
  catch (e) { warn(`cannot create parent dir for ${dstDir}: ${e.message}`); return false; }

  if (fs.existsSync(dstDir)) {
    warn(`removing partial clone at ${dstDir}`);
    rmRfQuiet(dstDir);
  }

  try {
    await execFileAsync('git', [
      'clone', '--quiet', '--depth', '1', '--single-branch', url, dstDir,
    ], { timeout: 180000 });
  } catch (e) {
    warn(`git clone ${url} failed: ${e.message}`);
    rmRfQuiet(dstDir);
    return false;
  }
  return isUsableClone(dstDir);
};

const REPO_URLS = {
  'ops-direct-invoke':     { name: 'asc-devkit', url: 'https://gitcode.com/cann/asc-devkit.git' },
  'pypto-op-orchestrator': { name: 'pypto',      url: 'https://gitcode.com/cann/pypto.git' },
};

const spec = REPO_URLS[team];
if (!spec) {
  warn(`unknown team "${team}", nothing to pre-clone`);
  process.exit(0);
}

const dstDir = path.join(cannbotDataRoot(), team, spec.name);

if (isUsableClone(dstDir)) {
  info(`${spec.name} already present at ${dstDir}`);
  process.exit(0);
}

info(`pre-cloning ${spec.name} for team "${team}" → ${dstDir}`);

cloneRepo(spec.url, dstDir).then((ok) => {
  if (ok) info(`${spec.name} ready at ${dstDir}`);
  else warn(`${spec.name} clone did not complete; plugin will retry on first use`);
  // Always exit 0 — we never want to fail plugin installation.
  process.exit(0);
}).catch((e) => {
  warn(`unexpected: ${e.message}`);
  process.exit(0);
});
