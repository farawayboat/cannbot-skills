/**
 * schemaResolver
 *
 * Helpers that drive FORM.json-based dynamic Skill forms:
 *
 *  - resolveDefaultFrom: pick the first non-empty value from a ranked list of
 *    sources (e.g. `activeFile.dirname`, `workspace.scan:*.cpp`, `lastUsed.<name>`).
 *    Async because `workspace.scan:*` may round-trip to the extension.
 *
 *  - evaluateShowWhen: tiny expression evaluator for the `showWhen` field
 *    (e.g. `advanced_mode == true && profile != "off"`). Supports ==, !=, &&, ||
 *    and parenthesised groups. Values are compared stringly after normalization.
 *
 *  - substituteTemplate: replaces `${field}` placeholders inside invocation
 *    args / promptTemplate with form values (used at submit time).
 */

import { useMarketplaceStore } from "../stores/marketplaceStore";

// ---------------------------------------------------------------------------
// defaultFrom resolver
// ---------------------------------------------------------------------------

const LAST_USED_PREFIX = "lastUsed.";
const SCAN_PREFIX = "workspace.scan:";
const DIRECTORY_LAST_USED_KEY = "cannbot.directoryPicker.lastUsed";

export interface ResolveDefaultContext {
    /** Skill form scope: used to key the `lastUsed.<field>` lookup into localStorage. */
    skillName: string;
    /** Currently focused editor file (absolute path). Extension fills this in if available. */
    activeFilePath?: string | null;
    /** Current workspace root. */
    workspaceRoot?: string | null;
    /** Cached lookup of previously-submitted values for this skill (loaded from localStorage). */
    lastUsedValues?: Record<string, unknown>;
}

function dirname(p: string): string {
    const normalized = p.replace(/\\/g, "/");
    const idx = normalized.lastIndexOf("/");
    return idx <= 0 ? normalized : normalized.slice(0, idx);
}

function basename(p: string): string {
    const normalized = p.replace(/\\/g, "/");
    const idx = normalized.lastIndexOf("/");
    return idx < 0 ? normalized : normalized.slice(idx + 1);
}

function readDirectoryLastUsed(): string[] {
    if (typeof window === "undefined") return [];
    try {
        const raw = window.localStorage.getItem(DIRECTORY_LAST_USED_KEY);
        if (!raw) return [];
        const parsed = JSON.parse(raw);
        return Array.isArray(parsed) ? parsed.filter((x): x is string => typeof x === "string") : [];
    } catch {
        return [];
    }
}

async function scanWorkspace(glob: string): Promise<string | undefined> {
    const store = useMarketplaceStore.getState();
    try {
        const paths = await store.pickDirectory({ candidates: true, glob: [glob] });
        return paths[0];
    } catch {
        return undefined;
    }
}

/**
 * Resolve `defaultFrom` in order; first non-empty wins. Returns `undefined` if
 * no source produced a value (the field default / blank then takes over).
 */
export async function resolveDefaultFrom(
    sources: string[] | undefined,
    ctx: ResolveDefaultContext,
): Promise<unknown> {
    if (!sources || sources.length === 0) return undefined;

    for (const raw of sources) {
        const source = raw.trim();
        if (!source) continue;

        if (source === "activeFile.dirname") {
            if (ctx.activeFilePath) return dirname(ctx.activeFilePath);
            continue;
        }
        if (source === "activeFile.basename") {
            if (ctx.activeFilePath) return basename(ctx.activeFilePath);
            continue;
        }
        if (source === "workspace.root") {
            if (ctx.workspaceRoot) return ctx.workspaceRoot;
            continue;
        }
        if (source === "storage.lastUsed") {
            // Directory picker persists its own recent list; bubble up first entry.
            const recent = readDirectoryLastUsed();
            if (recent.length > 0) return recent[0];
            continue;
        }
        if (source.startsWith(LAST_USED_PREFIX)) {
            const fieldName = source.slice(LAST_USED_PREFIX.length);
            const v = ctx.lastUsedValues?.[fieldName];
            if (v !== undefined && v !== null && v !== "") return v;
            continue;
        }
        if (source.startsWith(SCAN_PREFIX)) {
            const glob = source.slice(SCAN_PREFIX.length);
            if (!glob) continue;
            const hit = await scanWorkspace(glob);
            if (hit) return hit;
            continue;
        }
        // Unknown source — skip silently; authors may use custom tokens the
        // extension extends later.
    }
    return undefined;
}

// ---------------------------------------------------------------------------
// showWhen evaluator
// ---------------------------------------------------------------------------

type Token =
    | { t: "ident"; v: string }
    | { t: "num"; v: number }
    | { t: "str"; v: string }
    | { t: "bool"; v: boolean }
    | { t: "op"; v: "==" | "!=" | "&&" | "||" | "(" | ")" };

function tokenize(expr: string): Token[] {
    const tokens: Token[] = [];
    let i = 0;
    while (i < expr.length) {
        const c = expr[i];
        if (c === " " || c === "\t" || c === "\n") {
            i++;
            continue;
        }
        if (c === "(" || c === ")") {
            tokens.push({ t: "op", v: c });
            i++;
            continue;
        }
        if (c === "=" && expr[i + 1] === "=") {
            tokens.push({ t: "op", v: "==" });
            i += 2;
            continue;
        }
        if (c === "!" && expr[i + 1] === "=") {
            tokens.push({ t: "op", v: "!=" });
            i += 2;
            continue;
        }
        if (c === "&" && expr[i + 1] === "&") {
            tokens.push({ t: "op", v: "&&" });
            i += 2;
            continue;
        }
        if (c === "|" && expr[i + 1] === "|") {
            tokens.push({ t: "op", v: "||" });
            i += 2;
            continue;
        }
        if (c === '"' || c === "'") {
            const quote = c;
            let j = i + 1;
            while (j < expr.length && expr[j] !== quote) j++;
            tokens.push({ t: "str", v: expr.slice(i + 1, j) });
            i = j + 1;
            continue;
        }
        if (/[0-9]/.test(c) || (c === "-" && /[0-9]/.test(expr[i + 1] ?? ""))) {
            let j = i + 1;
            while (j < expr.length && /[0-9.]/.test(expr[j])) j++;
            const num = Number(expr.slice(i, j));
            tokens.push({ t: "num", v: num });
            i = j;
            continue;
        }
        if (/[A-Za-z_]/.test(c)) {
            let j = i + 1;
            while (j < expr.length && /[A-Za-z0-9_.]/.test(expr[j])) j++;
            const word = expr.slice(i, j);
            if (word === "true") tokens.push({ t: "bool", v: true });
            else if (word === "false") tokens.push({ t: "bool", v: false });
            else tokens.push({ t: "ident", v: word });
            i = j;
            continue;
        }
        // unknown char — skip to avoid blowing up the form
        i++;
    }
    return tokens;
}

function lookupIdent(name: string, state: Record<string, unknown>): unknown {
    if (name in state) return state[name];
    // Support "a.b" dotted access for nested form state if authors use it.
    const parts = name.split(".");
    let cur: unknown = state;
    for (const p of parts) {
        if (cur === null || cur === undefined || typeof cur !== "object") return undefined;
        cur = (cur as Record<string, unknown>)[p];
    }
    return cur;
}

function stringifyForCompare(value: unknown): string {
    if (value === undefined || value === null) return "";
    if (typeof value === "boolean") return value ? "true" : "false";
    return String(value);
}

function compareEq(a: unknown, b: unknown): boolean {
    // Bool-aware compare: "true" === true, 10 === "10".
    if (typeof a === "boolean" || typeof b === "boolean") {
        return stringifyForCompare(a) === stringifyForCompare(b);
    }
    if (typeof a === "number" || typeof b === "number") {
        const na = typeof a === "number" ? a : Number(a);
        const nb = typeof b === "number" ? b : Number(b);
        if (!Number.isNaN(na) && !Number.isNaN(nb)) return na === nb;
    }
    return stringifyForCompare(a) === stringifyForCompare(b);
}

/**
 * Evaluate a `showWhen` expression. Grammar:
 *   expr   = or ( "||" or )*
 *   or     = and ( "&&" and )*
 *   and    = cmp | "(" expr ")"
 *   cmp    = atom ( ("==" | "!=") atom )?
 *   atom   = ident | number | string | bool
 *
 * Unparseable expressions default to `true` so a bad expression doesn't hide
 * the field entirely — easier for authors to spot.
 */
export function evaluateShowWhen(expr: string | undefined, state: Record<string, unknown>): boolean {
    if (!expr || !expr.trim()) return true;
    const tokens = tokenize(expr);
    if (tokens.length === 0) return true;

    let pos = 0;
    const peek = (): Token | undefined => tokens[pos];
    const eat = (): Token | undefined => tokens[pos++];

    function parseAtom(): unknown {
        const tok = eat();
        if (!tok) return undefined;
        if (tok.t === "op" && tok.v === "(") {
            const v = parseOr();
            const next = eat();
            if (!next || next.t !== "op" || next.v !== ")") {
                // unbalanced — fall through
            }
            return v;
        }
        if (tok.t === "ident") return lookupIdent(tok.v, state);
        if (tok.t === "num" || tok.t === "str" || tok.t === "bool") return tok.v;
        return undefined;
    }

    function parseCmp(): unknown {
        const left = parseAtom();
        const next = peek();
        if (next && next.t === "op" && (next.v === "==" || next.v === "!=")) {
            eat();
            const right = parseAtom();
            const eq = compareEq(left, right);
            return next.v === "==" ? eq : !eq;
        }
        return left;
    }

    function parseAnd(): boolean {
        let v = Boolean(parseCmp());
        while (true) {
            const next = peek();
            if (next && next.t === "op" && next.v === "&&") {
                eat();
                v = Boolean(parseCmp()) && v;
            } else {
                break;
            }
        }
        return v;
    }

    function parseOr(): boolean {
        let v = parseAnd();
        while (true) {
            const next = peek();
            if (next && next.t === "op" && next.v === "||") {
                eat();
                const rhs = parseAnd();
                v = v || rhs;
            } else {
                break;
            }
        }
        return v;
    }

    try {
        return parseOr();
    } catch {
        return true;
    }
}

// ---------------------------------------------------------------------------
// ${placeholder} substitution for invocation args / promptTemplate
// ---------------------------------------------------------------------------

export function substituteTemplate(
    value: unknown,
    formState: Record<string, unknown>,
): unknown {
    if (typeof value === "string") {
        // Whole-string placeholder: `${field}` → raw value (preserve type).
        const whole = value.match(/^\s*\$\{([A-Za-z_][A-Za-z0-9_.]*)\}\s*$/);
        if (whole) {
            const v = lookupIdent(whole[1], formState);
            return v === undefined ? "" : v;
        }
        return value.replace(/\$\{([A-Za-z_][A-Za-z0-9_.]*)\}/g, (_, name) => {
            const v = lookupIdent(name, formState);
            return v === undefined || v === null ? "" : String(v);
        });
    }
    if (Array.isArray(value)) {
        return value.map((item) => substituteTemplate(item, formState));
    }
    if (value && typeof value === "object") {
        const out: Record<string, unknown> = {};
        for (const [k, v] of Object.entries(value as Record<string, unknown>)) {
            out[k] = substituteTemplate(v, formState);
        }
        return out;
    }
    return value;
}

// ---------------------------------------------------------------------------
// lastUsed persistence for per-skill field recall
// ---------------------------------------------------------------------------

const SKILL_LAST_USED_KEY = (skillName: string) => `cannbot.skillForm.lastUsed.${skillName}`;

export function readSkillLastUsed(skillName: string): Record<string, unknown> {
    if (typeof window === "undefined" || !skillName) return {};
    try {
        const raw = window.localStorage.getItem(SKILL_LAST_USED_KEY(skillName));
        if (!raw) return {};
        const parsed = JSON.parse(raw);
        return parsed && typeof parsed === "object" ? (parsed as Record<string, unknown>) : {};
    } catch {
        return {};
    }
}

export function writeSkillLastUsed(skillName: string, values: Record<string, unknown>): void {
    if (typeof window === "undefined" || !skillName) return;
    try {
        window.localStorage.setItem(SKILL_LAST_USED_KEY(skillName), JSON.stringify(values));
    } catch {
        // quota / serialization — best effort only
    }
}
