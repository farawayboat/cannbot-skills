/**
 * CANNBot Marketplace / Team / Skill shared types.
 *
 * Mirrors plan/team-skill-schemas.md (v1). Field names are camelCase.
 * All non-required fields are optional.
 */

// ============================================================================
// marketplace.json
// ============================================================================

export interface CategoryDef {
    id: string;
    name: string;
    icon?: string;
    description?: string;
    order: number;
}

export interface PluginAuthor {
    name?: string;
    url?: string;
}

export type PluginStatus = "stable" | "beta" | "preview" | "wip";

export interface PluginIndex {
    name: string;
    displayName?: string;
    source: string;
    path: string;
    description?: string;
    icon?: string;
    version?: string;
    author?: PluginAuthor;
    keywords?: string[];
    category: string;
    featured?: boolean;
    status?: PluginStatus;
}

export interface SkillIndex {
    name: string;
    path: string;
    title?: string;
    icon?: string;
    description?: string;
    category: string;
    featured?: boolean;
    form?: string;
    triggers?: string[];
    usage?: string;
}

export interface MarketplaceIndex {
    name: string;
    owner?: PluginAuthor;
    schemaVersion?: string;
    categories: CategoryDef[];
    plugins: PluginIndex[];
    skills?: SkillIndex[];
}

// ============================================================================
// Team plugin.json
// ============================================================================

export interface WorkflowStep {
    id: string;
    name: string;
    agent?: string;
    description?: string;
    after?: string[];
    maxIterations?: number;
    optional?: boolean;
}

export interface Workflow {
    steps: WorkflowStep[];
}

export interface AgentRef {
    name: string;
    displayName?: string;
    role?: string;
    path?: string;
}

export interface TeamSkillRef {
    name: string;
    path?: string;
    usedBy?: string[];
}

export interface TeamDetail {
    name: string;
    displayName?: string;
    version?: string;
    description?: string;
    icon?: string;
    category: string;
    workflow: Workflow;
    examples?: string[];
    agents?: AgentRef[];
    skills?: TeamSkillRef[];
    inputs?: FormSchema;
}

// ============================================================================
// Skill FORM.json
// ============================================================================

export type FormFieldType = "string" | "integer" | "number" | "boolean" | "array";

export type FormWidget =
    | "text"
    | "textarea"
    | "select"
    | "checkbox"
    | "radio"
    | "directory"
    | "file"
    | "number";

export type DefaultFromSource =
    | "activeFile.dirname"
    | "activeFile.basename"
    | "workspace.root"
    | "storage.lastUsed"
    | `workspace.scan:${string}`;

export interface FieldValidation {
    mustExist?: boolean;
    shouldContain?: string[];
    minLength?: number;
    maxLength?: number;
    min?: number;
    max?: number;
    pattern?: string;
    errorMessage?: string;
}

export interface FieldSpec {
    type: FormFieldType;
    widget: FormWidget;
    title: string;
    help?: string;
    placeholder?: string;
    default?: unknown;
    defaultFrom?: string[];
    enum?: Array<string | number>;
    enumLabels?: string[];
    showWhen?: string;
    validation?: FieldValidation;
}

export interface FormSchema {
    type: "object";
    required?: string[];
    properties: Record<string, FieldSpec>;
}

export type InvocationMode = "skill" | "team" | "prompt";

export interface Invocation {
    mode: InvocationMode;
    skillName?: string;
    teamName?: string;
    promptTemplate?: string;
    args?: Record<string, unknown>;
}

export interface SkillForm {
    title: string;
    icon?: string;
    description?: string;
    schema: FormSchema;
    invocation: Invocation;
    tips?: string;
}

// ============================================================================
// Directory picker
// ============================================================================

export interface PickDirectoryOptions {
    /** When true, return a list of workspace candidates instead of opening a dialog */
    candidates?: boolean;
    /** Glob patterns used to identify candidate directories (default: operator folders) */
    glob?: string[];
    /** Max depth to walk under workspace root for candidate scan */
    maxDepth?: number;
    /** Dialog title (dialog mode only) */
    title?: string;
    /** Default URI for dialog (dialog mode only) */
    defaultUri?: string;
}

// ============================================================================
// Active mode (implicit mode switch)
// ============================================================================

/**
 * Implicit session mode shown as a read-only badge in the chat UI.
 * - `team`: a Team is active (filesystem Team mode via `enterTeamMode`)
 * - `agent`: default agent mode (build prompt)
 * - `ask`: plan prompt mode (read-only)
 */
export type ActiveMode = "ask" | "agent" | "team";

export interface ActiveModeSnapshot {
    mode: ActiveMode;
    /** When mode = 'team', the active team name (directory basename) */
    teamName?: string;
    /** When mode = 'team', the active team display name (from plugin.json) */
    teamDisplayName?: string;
    /** Active team directory (absolute path) when available */
    teamDir?: string;
}

// ============================================================================
// startTeam / invokeSkill request + persistence
// ============================================================================

export interface StartTeamRequest {
    teamName: string;
    /** Absolute path of the operator/project directory the user selected */
    directory: string;
    /** Optional free-text task description appended to the startup prompt */
    description?: string;
}

export interface InvokeSkillRequest {
    skillName: string;
    /** Arguments collected from the FORM.json-driven form */
    args: Record<string, unknown>;
}

export interface LastSessionRecord {
    teamName: string;
    teamDisplayName?: string;
    teamIcon?: string;
    directory?: string;
    description?: string;
    startedAt: number;
    sessionId?: string;
    step?: number;
    totalSteps?: number;
    stepLabel?: string;
}

export interface LastSkillRecord {
    skillName: string;
    skillTitle?: string;
    skillIcon?: string;
    args?: Record<string, unknown>;
    invokedAt: number;
    sessionId?: string;
}

// ============================================================================
// validatePath (Phase 4: FORM.json field validation)
// ============================================================================

export interface ValidatePathChecks {
    /** Path must exist on disk */
    mustExist?: boolean;
    /** Path must exist AND be a directory */
    shouldBeDirectory?: boolean;
    /**
     * Glob patterns matched against the top-level basenames of the directory.
     * All patterns must find at least one match. No path separators.
     * e.g. `['*.cpp', 'CMakeLists.txt']`.
     */
    shouldContain?: string[];
}

export interface ValidatePathFailures {
    notExist?: boolean;
    notDirectory?: boolean;
    /** Glob patterns from `shouldContain` that had no match in the directory */
    missing?: string[];
}

export interface ValidatePathResult {
    path: string;
    ok: boolean;
    failures?: ValidatePathFailures;
}

// ============================================================================
// getSkillMeta (Phase 4: FORM.json fallback — reads SKILL.md frontmatter)
// ============================================================================

export interface SkillMeta {
    title?: string;
    description?: string;
    icon?: string;
}

// ============================================================================
// Phase 5: Team progress + lifecycle events
// ============================================================================

/**
 * Progress tick emitted while a Team is running. `step` is 1-based; the webview
 * should clamp to `[1, totalSteps]` when both are present. Best-effort: the
 * extension may derive step from todo completion rather than explicit step
 * markers — there is no precise step protocol in the current OpenCode Team SDK.
 */
export interface TeamProgressEvent {
    teamName: string;
    step?: number;
    totalSteps?: number;
    stepLabel?: string;
    /** Source hint for debugging ('todo' | 'explicit' | 'agent-switch') */
    source?: string;
}

export type TeamEndedReason =
    | "exited"
    | "user-stopped"
    | "error"
    | "completed";

export interface TeamEndedEvent {
    teamName: string;
    ok: boolean;
    reason?: TeamEndedReason;
    error?: string;
}

/** Marketplace load failure surfaced to the webview for the 5-state UI. */
export interface MarketplaceErrorEvent {
    code: "NOT_FOUND" | "PARSE_ERROR" | "IO_ERROR" | "UNKNOWN";
    message: string;
}
