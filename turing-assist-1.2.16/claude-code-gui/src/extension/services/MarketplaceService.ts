/**
 * MarketplaceService
 *
 * Reads the CANNBot skills marketplace from `plan/skills/.claude-plugin/marketplace.json`.
 * Team detail (plugin.json) and Skill form (FORM.json) are loaded lazily.
 *
 * Graceful degradation: missing plugin.json / FORM.json returns null instead of throwing.
 * The underlying marketplace.json file is watched and caches are invalidated on change.
 */

import * as fs from "fs/promises";
import * as path from "path";
import * as vscode from "vscode";
import type {
    MarketplaceIndex,
    PickDirectoryOptions,
    SkillForm,
    SkillMeta,
    TeamDetail,
} from "../../shared/types/marketplace";

const MARKETPLACE_RELATIVE = path.join("plan", "skills", ".claude-plugin", "marketplace.json");
const MARKETPLACE_LIVE = path.join(".cannbot-skills", ".claude-plugin", "marketplace.json");

export type MarketplaceInvalidationListener = () => void;

export class MarketplaceService implements vscode.Disposable {
    private readonly _workspaceRoot: string | undefined;
    private readonly _extensionRoot: string;

    private _indexCache: MarketplaceIndex | null = null;
    private _indexPath: string | null = null;
    private _teamCache = new Map<string, TeamDetail | null>();
    private _skillFormCache = new Map<string, SkillForm | null>();
    private _skillMetaCache = new Map<string, SkillMeta | null>();

    private _watcher: vscode.FileSystemWatcher | undefined;
    private readonly _listeners = new Set<MarketplaceInvalidationListener>();
    private readonly _disposables: vscode.Disposable[] = [];

    constructor(extensionRoot: string, workspaceRoot: string | undefined) {
        this._extensionRoot = extensionRoot;
        this._workspaceRoot = workspaceRoot;
    }

    public onInvalidated(listener: MarketplaceInvalidationListener): vscode.Disposable {
        this._listeners.add(listener);
        return { dispose: () => this._listeners.delete(listener) };
    }

    public dispose(): void {
        this._listeners.clear();
        this._watcher?.dispose();
        this._watcher = undefined;
        for (const d of this._disposables) {
            d.dispose();
        }
        this._disposables.length = 0;
    }

    /**
     * Force a fresh disk read, bypassing the in-memory cache. Used by the
     * webview's manual "retry" action when the prior load failed.
     */
    public async reloadIndex(): Promise<MarketplaceIndex> {
        this._invalidate();
        return this.loadIndex();
    }

    /**
     * Load the marketplace index. Uses an in-memory cache; first call also installs
     * a file watcher so edits to marketplace.json and any plugin.json / FORM.json
     * invalidate the cache and notify listeners.
     */
    public async loadIndex(): Promise<MarketplaceIndex> {
        if (this._indexCache) {
            return this._indexCache;
        }

        const indexPath = await this._resolveIndexPath();
        const raw = await fs.readFile(indexPath, "utf-8");
        const parsed = JSON.parse(raw) as MarketplaceIndex;

        // Defensive normalisation: live skills repo may omit categories/skills/plugins.
        if (!Array.isArray(parsed.categories)) parsed.categories = [];
        if (!Array.isArray(parsed.plugins)) parsed.plugins = [];
        if (!Array.isArray(parsed.skills)) parsed.skills = [];

        this._indexCache = parsed;
        this._indexPath = indexPath;
        this._ensureWatcher(indexPath);

        return parsed;
    }

    /**
     * Load a Team's detail (plugin.json). Returns null on missing file or parse error.
     */
    public async getTeamDetail(teamName: string): Promise<TeamDetail | null> {
        if (this._teamCache.has(teamName)) {
            return this._teamCache.get(teamName) ?? null;
        }

        const index = await this.loadIndex();
        const plugin = index.plugins.find((p) => p.name === teamName);
        if (!plugin) {
            this._teamCache.set(teamName, null);
            return null;
        }

        // Try paths in priority order:
        // 1. Explicit `path` from marketplace.json (resolved via index — works for OBS and bundled)
        // 2. Bundled extensionRoot fallback — same source path under plan/skills/
        // 3. Live skills repo convention — <source>/.claude-plugin/plugin.json
        const candidatePaths: string[] = [];
        if (plugin.path) {
            candidatePaths.push(this._resolveRelativeToIndex(plugin.path));
        }
        if (plugin.source) {
            const sourceClean = plugin.source.replace(/^\.\//, "");
            candidatePaths.push(
                path.join(this._extensionRoot, "plan", "skills", sourceClean, "plugin.json"),
            );
            candidatePaths.push(
                this._resolveRelativeToIndex(`${plugin.source}/.claude-plugin/plugin.json`),
            );
        }
        if (candidatePaths.length === 0) {
            this._teamCache.set(teamName, null);
            return null;
        }

        let abs: string | undefined;
        for (const candidate of candidatePaths) {
            if (await this._exists(candidate)) {
                abs = candidate;
                break;
            }
        }
        if (!abs) {
            this._teamCache.set(teamName, null);
            return null;
        }
        try {
            const raw = await fs.readFile(abs, "utf-8");
            const detail = JSON.parse(raw) as TeamDetail;
            this._teamCache.set(teamName, detail);
            return detail;
        } catch (err) {
            console.warn(
                `[MarketplaceService] getTeamDetail(${teamName}) failed, degrading to null:`,
                err,
            );
            this._teamCache.set(teamName, null);
            return null;
        }
    }

    /**
     * Load a Skill's FORM.json. Returns null when the skill has no form field,
     * file is missing, or JSON is invalid (front-end should render a simplified form).
     */
    public async getSkillForm(skillName: string): Promise<SkillForm | null> {
        console.log(`[MarketplaceService] getSkillForm("${skillName}") called`);
        if (this._skillFormCache.has(skillName)) {
            const cached = this._skillFormCache.get(skillName) ?? null;
            console.log(`[MarketplaceService] getSkillForm("${skillName}") → cached: ${cached ? "has form" : "null"}`);
            return cached;
        }

        const index = await this.loadIndex();
        console.log(`[MarketplaceService] getSkillForm: _indexPath = ${this._indexPath}`);
        const skill = index.skills?.find((s) => s.name === skillName);
        if (!skill || !skill.form) {
            console.warn(`[MarketplaceService] getSkillForm("${skillName}"): skill ${skill ? "found but form=" + skill.form : "NOT found"}`);
            this._skillFormCache.set(skillName, null);
            return null;
        }

        // Try resolved index path first (works for OBS and bundled), then bundled fallback
        const candidates = [
            this._resolveRelativeToIndex(skill.form),
            path.join(this._extensionRoot, "plan", "skills", skill.form),
        ];
        console.log(`[MarketplaceService] getSkillForm("${skillName}") candidates:`, candidates);

        for (const abs of candidates) {
            try {
                const raw = await fs.readFile(abs, "utf-8");
                const form = JSON.parse(raw) as SkillForm;
                console.log(`[MarketplaceService] getSkillForm("${skillName}") → OK from ${abs} (title: "${form.title}")`);
                this._skillFormCache.set(skillName, form);
                return form;
            } catch (e) {
                console.warn(`[MarketplaceService] getSkillForm("${skillName}") candidate ${abs} failed: ${(e as Error).message}`);
            }
        }

        console.warn(`[MarketplaceService] getSkillForm(${skillName}) ALL candidates failed, degrading to null`);
        this._skillFormCache.set(skillName, null);
        return null;
    }

    /**
     * Read a skill's fallback metadata from `<skill-path>/SKILL.md` frontmatter.
     * Used by the front-end to render a simplified form when FORM.json is absent.
     * Returns null when skill is unknown or SKILL.md is missing/unreadable.
     */
    public async getSkillMeta(skillName: string): Promise<SkillMeta | null> {
        if (this._skillMetaCache.has(skillName)) {
            return this._skillMetaCache.get(skillName) ?? null;
        }

        const index = await this.loadIndex();
        const skill = index.skills?.find((s) => s.name === skillName);
        if (!skill || !skill.path) {
            this._skillMetaCache.set(skillName, null);
            return null;
        }

        // Index entries often carry title/icon/description; use them as a default.
        const fromIndex: SkillMeta = {
            title: skill.title,
            description: skill.description,
            icon: skill.icon,
        };

        const abs = path.join(this._resolveRelativeToIndex(skill.path), "SKILL.md");
        try {
            const raw = await fs.readFile(abs, "utf-8");
            const fm = parseFrontmatter(raw);
            // Frontmatter keys supersede index, but only when non-empty.
            const merged: SkillMeta = {
                title: fm.title ?? fm.name ?? fromIndex.title,
                description: fm.description ?? fromIndex.description,
                icon: fm.icon ?? fromIndex.icon,
            };
            this._skillMetaCache.set(skillName, merged);
            return merged;
        } catch (err) {
            console.warn(
                `[MarketplaceService] getSkillMeta(${skillName}) SKILL.md read failed, falling back to index:`,
                err,
            );
            this._skillMetaCache.set(skillName, fromIndex);
            return fromIndex;
        }
    }

    /**
     * Validate a filesystem path against FORM.json `validation` rules.
     * All checks are opt-in via `checks`. Returns `ok: true` iff all specified
     * checks pass. On failure the `failures` object names each broken rule.
     *
     * `shouldContain` interprets patterns as glob-on-basename (no nested paths)
     * — matches the top-level contents of the target directory. This mirrors
     * how authors typically write FORM.json: `['*.cpp', 'CMakeLists.txt']`.
     */
    public async validatePath(
        targetPath: string,
        checks: {
            mustExist?: boolean;
            shouldBeDirectory?: boolean;
            shouldContain?: string[];
        },
    ): Promise<{
        ok: boolean;
        failures?: {
            notExist?: boolean;
            notDirectory?: boolean;
            missing?: string[];
        };
    }> {
        const failures: { notExist?: boolean; notDirectory?: boolean; missing?: string[] } = {};

        if (!targetPath || typeof targetPath !== "string") {
            return { ok: false, failures: { notExist: true } };
        }

        // stat once; subsequent checks reuse it when they need file-type info.
        let stat: import("fs").Stats | null = null;
        try {
            stat = (await fs.stat(targetPath)) as unknown as import("fs").Stats;
        } catch {
            stat = null;
        }

        if (checks.mustExist && !stat) {
            failures.notExist = true;
        }

        if (checks.shouldBeDirectory) {
            if (!stat) {
                // Treat "doesn't exist" as "not a directory"; avoid redundant notExist
                // when caller only asked for shouldBeDirectory.
                failures.notDirectory = true;
            } else if (!stat.isDirectory()) {
                failures.notDirectory = true;
            }
        }

        if (checks.shouldContain && checks.shouldContain.length > 0) {
            const missing: string[] = [];
            if (!stat || !stat.isDirectory()) {
                // Can't scan contents; everything is missing.
                missing.push(...checks.shouldContain);
            } else {
                let entries: import("fs").Dirent[] = [];
                try {
                    entries = await fs.readdir(targetPath, { withFileTypes: true });
                } catch {
                    missing.push(...checks.shouldContain);
                }
                const names = entries.map((e) => e.name);
                for (const pattern of checks.shouldContain) {
                    if (!names.some((n) => matchesGlob(n, pattern))) {
                        missing.push(pattern);
                    }
                }
            }
            if (missing.length > 0) {
                failures.missing = missing;
            }
        }

        const ok = !failures.notExist && !failures.notDirectory && !failures.missing;
        return ok ? { ok: true } : { ok: false, failures };
    }

    /**
     * Directory picker helper. Two modes:
     *  - candidates=true: scan workspace and return directories matching heuristic globs
     *    (default: contains *.cpp + CMakeLists.txt, or dirname includes op/kernel).
     *  - otherwise: open the native `showOpenDialog` and return selection.
     */
    public async pickDirectory(options: PickDirectoryOptions = {}): Promise<string[]> {
        if (options.candidates) {
            return this._scanCandidates(options.glob, options.maxDepth ?? 4);
        }

        const defaultUri =
            options.defaultUri
                ? vscode.Uri.file(options.defaultUri)
                : this._workspaceRoot
                  ? vscode.Uri.file(this._workspaceRoot)
                  : undefined;

        const picked = await vscode.window.showOpenDialog({
            canSelectFolders: true,
            canSelectFiles: false,
            canSelectMany: false,
            openLabel: "选择目录",
            title: options.title,
            defaultUri,
        });

        return (picked ?? []).map((uri) => uri.fsPath);
    }

    // ------------------------------------------------------------------------
    // Internals
    // ------------------------------------------------------------------------

    private async _resolveIndexPath(): Promise<string> {
        const os = await import("os");
        const metaDir = path.join(os.homedir(), ".cannbot", "metadata");

        // 最高优先：OBS 拉取的最新元数据（独立更新，不需发版）
        const remote = path.join(metaDir, "marketplace.json");
        if (await this._exists(remote)) {
            return remote;
        }

        // 次优先：插件打包内置版本（离线 fallback）
        const bundled = path.join(this._extensionRoot, MARKETPLACE_RELATIVE);
        if (await this._exists(bundled)) {
            return bundled;
        }

        // 兜底 1：.cannbot-skills/（由 SkillsManager git clone/pull 的 live 数据）
        if (this._workspaceRoot) {
            const live = path.join(this._workspaceRoot, MARKETPLACE_LIVE);
            if (await this._exists(live)) {
                return live;
            }
        }

        // 兜底 2：workspace 内的静态快照（无网 / 首次 clone 未完成时）
        if (this._workspaceRoot) {
            const snapshot = path.join(this._workspaceRoot, MARKETPLACE_RELATIVE);
            if (await this._exists(snapshot)) {
                return snapshot;
            }
        }

        throw new Error(
            `marketplace.json not found. Looked in ~/.cannbot/metadata/, plan/skills/, .cannbot-skills/, and ${bundled}`,
        );
    }

    private _resolveRelativeToIndex(relative: string): string {
        if (!this._indexPath) {
            throw new Error("index path not resolved yet");
        }
        const os = require("os");
        const metaDir = path.join(os.homedir(), ".cannbot", "metadata");
        // OBS path: marketplace.json sits directly in ~/.cannbot/metadata/
        if (this._indexPath.startsWith(metaDir + path.sep) || this._indexPath === path.join(metaDir, "marketplace.json")) {
            const resolved = path.resolve(metaDir, relative);
            console.log(`[MarketplaceService] _resolveRelativeToIndex("${relative}") → OBS mode → ${resolved}`);
            return resolved;
        }
        // Bundled/cloned path: marketplace.json is at <root>/.claude-plugin/marketplace.json
        const claudePluginDir = path.dirname(this._indexPath);
        const marketplaceRoot = path.dirname(claudePluginDir);
        const resolved = path.resolve(marketplaceRoot, relative);
        console.log(`[MarketplaceService] _resolveRelativeToIndex("${relative}") → bundled mode → ${resolved}`);
        return resolved;
    }

    private async _exists(p: string): Promise<boolean> {
        try {
            await fs.access(p);
            return true;
        } catch {
            return false;
        }
    }

    private _ensureWatcher(indexPath: string): void {
        if (this._watcher) {
            return;
        }

        // Determine marketplace root based on path structure
        const os = require("os");
        const metaDir = path.join(os.homedir(), ".cannbot", "metadata");
        let marketplaceRoot: string;
        if (indexPath.startsWith(metaDir + path.sep) || indexPath === path.join(metaDir, "marketplace.json")) {
            marketplaceRoot = metaDir;
        } else {
            marketplaceRoot = path.dirname(path.dirname(indexPath));
        }
        const pattern = new vscode.RelativePattern(marketplaceRoot, "**/*.{json,md}");
        this._watcher = vscode.workspace.createFileSystemWatcher(pattern);

        const invalidate = () => this._invalidate();
        this._disposables.push(this._watcher.onDidChange(invalidate));
        this._disposables.push(this._watcher.onDidCreate(invalidate));
        this._disposables.push(this._watcher.onDidDelete(invalidate));
    }

    private _invalidate(): void {
        this._indexCache = null;
        this._teamCache.clear();
        this._skillFormCache.clear();
        this._skillMetaCache.clear();
        for (const l of this._listeners) {
            try {
                l();
            } catch (err) {
                console.warn("[MarketplaceService] listener threw:", err);
            }
        }
    }

    private async _scanCandidates(
        globs: string[] | undefined,
        maxDepth: number,
    ): Promise<string[]> {
        if (!this._workspaceRoot) {
            return [];
        }

        const hints = globs && globs.length > 0 ? globs : ["*.cpp", "CMakeLists.txt"];
        const dirNameHint = /\b(op|kernel|ops|kernels)\b/i;
        const found = new Set<string>();

        const walk = async (dir: string, depth: number): Promise<void> => {
            if (depth > maxDepth || found.size >= 50) {
                return;
            }
            let entries: import("fs").Dirent[];
            try {
                entries = await fs.readdir(dir, { withFileTypes: true });
            } catch {
                return;
            }

            const fileNames = new Set<string>();
            const subdirs: string[] = [];
            for (const e of entries) {
                if (e.name.startsWith(".") || e.name === "node_modules") {
                    continue;
                }
                if (e.isDirectory()) {
                    subdirs.push(path.join(dir, e.name));
                } else if (e.isFile()) {
                    fileNames.add(e.name);
                }
            }

            const matchesHint = hints.every((pattern) =>
                [...fileNames].some((f) => matchesGlob(f, pattern)),
            );
            if (matchesHint || dirNameHint.test(path.basename(dir))) {
                // Heuristic: only report dirs that actually contain source files
                const hasSource = [...fileNames].some((f) => /\.(cpp|cc|h|hpp|cu|py)$/i.test(f));
                if (hasSource) {
                    found.add(dir);
                }
            }

            for (const sub of subdirs) {
                await walk(sub, depth + 1);
            }
        };

        await walk(this._workspaceRoot, 0);
        return [...found];
    }
}

function matchesGlob(name: string, pattern: string): boolean {
    // Minimal glob: supports * and ? only, no path separators.
    const escaped = pattern.replace(/[.+^${}()|[\]\\]/g, "\\$&");
    const regex = new RegExp("^" + escaped.replace(/\*/g, ".*").replace(/\?/g, ".") + "$", "i");
    return regex.test(name);
}

/**
 * Minimal YAML frontmatter parser. Handles the subset CANNBot SKILL.md files use:
 *  - `---` open/close fences
 *  - top-level `key: value` lines (no nesting, no anchors, no multi-line folds)
 *  - scalar values (optionally wrapped in `"..."` or `'...'`)
 *
 * Deliberately not YAML-compliant. If authors need richer structure, replace
 * this with a real parser — but avoid an extra dependency for this use case.
 */
function parseFrontmatter(raw: string): Record<string, string> {
    const result: Record<string, string> = {};
    if (!raw.startsWith("---")) {
        return result;
    }

    // Split off everything up to the next `---` line.
    const firstFenceEnd = raw.indexOf("\n");
    if (firstFenceEnd === -1) {
        return result;
    }
    const afterFirst = raw.slice(firstFenceEnd + 1);
    const closing = afterFirst.search(/^---\s*$/m);
    if (closing === -1) {
        return result;
    }
    const body = afterFirst.slice(0, closing);

    for (const line of body.split(/\r?\n/)) {
        const trimmed = line.trim();
        if (!trimmed || trimmed.startsWith("#")) {
            continue;
        }
        const colon = trimmed.indexOf(":");
        if (colon === -1) {
            continue;
        }
        const key = trimmed.slice(0, colon).trim();
        let value = trimmed.slice(colon + 1).trim();
        if (
            (value.startsWith('"') && value.endsWith('"')) ||
            (value.startsWith("'") && value.endsWith("'"))
        ) {
            value = value.slice(1, -1);
        }
        if (key) {
            result[key] = value;
        }
    }
    return result;
}
