/**
 * formValidator
 *
 * Pure form-level validation (required, minLength, pattern, min/max, ...).
 * `mustExist` / `shouldContain` checks touch the filesystem and therefore run
 * on the extension side via `validatePath`; this module just orchestrates the
 * round trip and merges the result back into the errors map.
 *
 * Errors are keyed by field name; a field with no entry is valid.
 */

import { postMessageToExtension } from "../hooks/useVSCode";
import type {
    FieldSpec,
    FormSchema,
    ValidatePathChecks,
    ValidatePathResult,
} from "../../shared/types/marketplace";

export type FieldErrors = Record<string, string>;

// ---------------------------------------------------------------------------
// Synchronous validation (covers everything except filesystem checks)
// ---------------------------------------------------------------------------

function validateSingleField(name: string, spec: FieldSpec, value: unknown): string | undefined {
    const custom = spec.validation?.errorMessage;

    // type-specific emptiness
    const isEmpty =
        value === undefined ||
        value === null ||
        (typeof value === "string" && value.trim().length === 0) ||
        (Array.isArray(value) && value.length === 0);

    if (isEmpty) {
        // required handled by outer loop via schema.required; skip other checks here.
        return undefined;
    }

    if (spec.type === "string") {
        const s = typeof value === "string" ? value : String(value);
        const v = spec.validation;
        if (v?.minLength !== undefined && s.length < v.minLength) {
            return custom ?? `${spec.title}长度不能少于 ${v.minLength} 个字符`;
        }
        if (v?.maxLength !== undefined && s.length > v.maxLength) {
            return custom ?? `${spec.title}长度不能超过 ${v.maxLength} 个字符`;
        }
        if (v?.pattern) {
            try {
                const re = new RegExp(v.pattern);
                if (!re.test(s)) {
                    return custom ?? `${spec.title}格式不正确`;
                }
            } catch {
                // Bad pattern in FORM.json — ignore so author can fix without blocking users.
            }
        }
    }

    if (spec.type === "integer" || spec.type === "number") {
        const n = typeof value === "number" ? value : Number(value);
        if (Number.isNaN(n)) {
            return custom ?? `${spec.title}必须是数字`;
        }
        if (spec.type === "integer" && !Number.isInteger(n)) {
            return custom ?? `${spec.title}必须是整数`;
        }
        const v = spec.validation;
        if (v?.min !== undefined && n < v.min) {
            return custom ?? `${spec.title}不能小于 ${v.min}`;
        }
        if (v?.max !== undefined && n > v.max) {
            return custom ?? `${spec.title}不能大于 ${v.max}`;
        }
    }

    return undefined;
}

/**
 * Validate the required + field-level constraints (no filesystem checks).
 * `visibleFields` lets the caller skip validation for fields hidden by showWhen.
 */
export function validateForm(
    schema: FormSchema,
    values: Record<string, unknown>,
    visibleFields: Set<string>,
): FieldErrors {
    const errors: FieldErrors = {};
    const required = schema.required ?? [];

    for (const name of required) {
        if (!visibleFields.has(name)) continue; // hidden required fields aren't enforced
        const v = values[name];
        const empty =
            v === undefined ||
            v === null ||
            (typeof v === "string" && v.trim().length === 0) ||
            (Array.isArray(v) && v.length === 0);
        if (empty) {
            const spec = schema.properties[name];
            errors[name] = spec?.validation?.errorMessage ?? `${spec?.title ?? name} 为必填项`;
        }
    }

    for (const [name, spec] of Object.entries(schema.properties)) {
        if (!visibleFields.has(name)) continue;
        if (errors[name]) continue; // required already flagged
        const err = validateSingleField(name, spec, values[name]);
        if (err) errors[name] = err;
    }

    return errors;
}

// ---------------------------------------------------------------------------
// Filesystem checks via extension (validatePath)
// ---------------------------------------------------------------------------

interface PendingValidation {
    resolve: (r: ValidatePathResult) => void;
    reject: (e: Error) => void;
}

const pendingValidations = new Map<string, PendingValidation>();
let validateListenerInstalled = false;

function ensureValidateListener(): void {
    if (validateListenerInstalled || typeof window === "undefined") return;
    validateListenerInstalled = true;

    window.addEventListener("message", (event: MessageEvent) => {
        const msg = event.data;
        if (!msg || typeof msg !== "object" || msg.type !== "pathValidated") return;
        const path = typeof msg.path === "string" ? msg.path : "";
        const pending = pendingValidations.get(path);
        if (!pending) return;
        pendingValidations.delete(path);
        if (typeof msg.error === "string") {
            pending.reject(new Error(msg.error));
            return;
        }
        pending.resolve({
            path,
            ok: msg.ok === true,
            failures: msg.failures,
        });
    });
}

/**
 * Validate a single path against FORM.json `validation` rules that require
 * filesystem access (mustExist / shouldContain). Safe to call repeatedly —
 * concurrent calls for different paths share the single message listener.
 */
export function validatePathOnExtension(
    path: string,
    checks: ValidatePathChecks,
): Promise<ValidatePathResult> {
    ensureValidateListener();
    return new Promise<ValidatePathResult>((resolve, reject) => {
        // Last-write-wins for the same path: replace any pending entry.
        const prev = pendingValidations.get(path);
        if (prev) {
            prev.resolve({ path, ok: false });
        }
        pendingValidations.set(path, { resolve, reject });
        postMessageToExtension({ type: "validatePath", path, checks });
    });
}

/**
 * Describe a ValidatePathFailures object as a user-facing error message.
 */
export function describeValidatePathFailure(
    field: FieldSpec,
    result: ValidatePathResult,
): string {
    const custom = field.validation?.errorMessage;
    if (custom) return custom;
    const f = result.failures ?? {};
    if (f.notExist) return "路径不存在";
    if (f.notDirectory) return "需要选择一个目录";
    if (f.missing && f.missing.length > 0) {
        return `目录下缺少：${f.missing.join(" / ")}`;
    }
    return "校验失败";
}

/**
 * Run filesystem checks for every field that declares mustExist / shouldContain
 * AND currently has a non-empty value. Returns additional errors to merge into
 * the synchronous result.
 */
export async function validateFormPaths(
    schema: FormSchema,
    values: Record<string, unknown>,
    visibleFields: Set<string>,
): Promise<FieldErrors> {
    const out: FieldErrors = {};
    const jobs: Array<Promise<void>> = [];

    for (const [name, spec] of Object.entries(schema.properties)) {
        if (!visibleFields.has(name)) continue;
        const v = spec.validation;
        if (!v) continue;
        if (!v.mustExist && (!v.shouldContain || v.shouldContain.length === 0)) continue;

        const raw = values[name];
        if (typeof raw !== "string" || raw.trim().length === 0) continue;

        const checks: ValidatePathChecks = {
            mustExist: v.mustExist === true,
            shouldContain: v.shouldContain,
            // shouldContain implies the target is a directory.
            shouldBeDirectory: v.shouldContain && v.shouldContain.length > 0 ? true : undefined,
        };

        jobs.push(
            validatePathOnExtension(raw, checks)
                .then((r) => {
                    if (!r.ok) {
                        out[name] = describeValidatePathFailure(spec, r);
                    }
                })
                .catch(() => {
                    // Defensive: if the extension round-trip errors, don't block the user;
                    // the subsequent invokeSkill will surface a clearer error.
                }),
        );
    }

    await Promise.all(jobs);
    return out;
}

export function mergeErrors(...groups: FieldErrors[]): FieldErrors {
    const out: FieldErrors = {};
    for (const g of groups) {
        for (const [k, v] of Object.entries(g)) {
            if (!out[k]) out[k] = v;
        }
    }
    return out;
}
