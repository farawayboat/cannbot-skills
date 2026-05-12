/**
 * SkillForm
 *
 * Modal for invoking a Skill. Two rendering modes:
 *   1. JSON Schema driven when the marketplace `skills[].form` points at a
 *      FORM.json. Fields are rendered from `schema.properties`, with `showWhen`
 *      field linking and per-field validation.
 *   2. Simplified fallback when the Skill has no FORM.json: single textarea
 *      so the user can describe the request; on submit we pass it as
 *      `args.description` to `invokeSkill`.
 *
 * Behavior:
 *   - Backdrop click / Esc / Cancel close the modal unless a submit is in flight.
 *   - Submit button is disabled while validating and while the extension is
 *     processing, so the user can't double-invoke.
 *   - On `skillInvoked { ok: true }` we optimistically flip
 *     `activeExecutionStore.mode = agent` so the ModeTag updates instantly; the
 *     extension's authoritative `activeModeChanged` arrives right after.
 */

import React, { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { Lightbulb, Loader2, Sparkles, X } from "lucide-react";
import { useSkillForm, useSkillMeta } from "../../hooks/useMarketplace";
import { useActiveExecutionStore } from "../../stores/activeExecutionStore";
import { useOpenCodeStore } from "../../stores/opencodeStore";
import { postMessageToExtension } from "../../hooks/useVSCode";
import type {
    FieldSpec,
    FormSchema,
    SkillForm as SkillFormData,
    SkillIndex,
} from "../../../shared/types/marketplace";
import {
    CheckboxField,
    CodeField,
    DirectoryField,
    FormField,
    NumberField,
    SelectField,
    TextField,
} from "../Common";
import {
    evaluateShowWhen,
    readSkillLastUsed,
    resolveDefaultFrom,
    substituteTemplate,
    writeSkillLastUsed,
} from "../../utils/schemaResolver";
import {
    mergeErrors,
    validateForm,
    validateFormPaths,
    type FieldErrors,
} from "../../utils/formValidator";
import "./skill-form.css";

export interface SkillFormProps {
    /** The skill to show a form for. Null hides the modal (unmount-on-close). */
    skill: SkillIndex | null;
    /** Close callback; invoked for cancel / esc / backdrop / success. */
    onClose: () => void;
    /** Fired after the extension acks `skillInvoked { ok: true }`. */
    onInvoked?: (skillName: string) => void;
}

const CLOSE_ANIMATION_MS = 180;

export const SkillForm: React.FC<SkillFormProps> = ({ skill, onClose, onInvoked }) => {
    const [mountedSkill, setMountedSkill] = useState<SkillIndex | null>(skill);
    const [closing, setClosing] = useState(false);
    const closeTimerRef = useRef<number | null>(null);

    // Keep the modal mounted during the close animation so fade-out actually
    // plays; React unmounts children immediately when the parent removes them.
    useEffect(() => {
        if (skill) {
            if (closeTimerRef.current !== null) {
                window.clearTimeout(closeTimerRef.current);
                closeTimerRef.current = null;
            }
            setClosing(false);
            setMountedSkill(skill);
            return;
        }
        if (mountedSkill) {
            setClosing(true);
            closeTimerRef.current = window.setTimeout(() => {
                setMountedSkill(null);
                setClosing(false);
                closeTimerRef.current = null;
            }, CLOSE_ANIMATION_MS);
        }
    }, [skill, mountedSkill]);

    useEffect(() => {
        return () => {
            if (closeTimerRef.current !== null) {
                window.clearTimeout(closeTimerRef.current);
            }
        };
    }, []);

    if (!mountedSkill) return null;

    return (
        <SkillFormModal
            key={mountedSkill.name}
            skill={mountedSkill}
            closing={closing}
            onClose={onClose}
            onInvoked={onInvoked}
        />
    );
};

interface SkillFormModalProps {
    skill: SkillIndex;
    closing: boolean;
    onClose: () => void;
    onInvoked?: (skillName: string) => void;
}

const SkillFormModal: React.FC<SkillFormModalProps> = ({
    skill,
    closing,
    onClose,
    onInvoked,
}) => {
    const { form, loading, error, hasForm } = useSkillForm(skill.name);
    // Only fetch SKILL.md meta when FORM.json is resolved as absent. The
    // meta fills in the fallback header (title/description/icon) so the user
    // sees the real Skill name instead of the raw slug.
    const shouldFetchMeta = !loading && !error && !hasForm;
    const { meta: skillMeta } = useSkillMeta(shouldFetchMeta ? skill.name : null);
    const [submitting, setSubmitting] = useState(false);
    const [submitError, setSubmitError] = useState<string | null>(null);

    const handleClose = useCallback(() => {
        if (submitting) return;
        onClose();
    }, [submitting, onClose]);

    useEffect(() => {
        const onKey = (e: KeyboardEvent) => {
            if (e.key === "Escape") handleClose();
        };
        window.addEventListener("keydown", onKey);
        return () => window.removeEventListener("keydown", onKey);
    }, [handleClose]);

    useEffect(() => {
        const onMessage = (event: MessageEvent) => {
            const msg = event.data;
            if (!msg || typeof msg !== "object" || msg.type !== "skillInvoked") return;
            if (typeof msg.skillName === "string" && msg.skillName !== skill.name) return;
            setSubmitting(false);
            if (msg.ok) {
                setSubmitError(null);
                useActiveExecutionStore.getState().setMode("agent");
                onInvoked?.(skill.name);
                onClose();
            } else {
                setSubmitError(typeof msg.error === "string" ? msg.error : "Skill 调用失败");
            }
        };
        window.addEventListener("message", onMessage);
        return () => window.removeEventListener("message", onMessage);
    }, [skill.name, onClose, onInvoked]);

    const title = form?.title ?? skillMeta?.title ?? skill.title ?? skill.name;
    const iconText = form?.icon ?? skillMeta?.icon ?? skill.icon ?? "🧩";
    const description = form?.description ?? skillMeta?.description ?? skill.description;

    return (
        <div
            className="skill-form__backdrop"
            data-closing={closing ? "true" : "false"}
            role="dialog"
            aria-modal="true"
            aria-labelledby="skill-form-title"
            onClick={handleClose}
        >
            <div
                className="skill-form"
                onClick={(e) => e.stopPropagation()}
            >
                <div className="skill-form__header">
                    <span className="skill-form__icon" aria-hidden="true">
                        {iconText.length <= 4 ? iconText : "🧩"}
                    </span>
                    <div className="skill-form__title-group">
                        <div id="skill-form-title" className="skill-form__title">
                            {title}
                        </div>
                        {description && (
                            <div className="skill-form__description">{description}</div>
                        )}
                    </div>
                    <button
                        type="button"
                        className="skill-form__close"
                        aria-label="关闭"
                        onClick={handleClose}
                        disabled={submitting}
                    >
                        <X size={14} aria-hidden="true" />
                    </button>
                </div>

                {loading && (
                    <div className="skill-form__loading">
                        <Loader2 size={16} className="animate-spin" aria-hidden="true" />
                        读取表单配置…
                    </div>
                )}

                {!loading && error && (
                    <div className="skill-form__body">
                        <div className="skill-form__form-error" role="alert">
                            <span>⚠️</span>
                            配置读取失败：{error}
                        </div>
                    </div>
                )}

                {!loading && !error && hasForm && form && (
                    <SchemaDrivenForm
                        skill={skill}
                        form={form}
                        submitting={submitting}
                        submitError={submitError}
                        setSubmitting={setSubmitting}
                        setSubmitError={setSubmitError}
                        onCancel={handleClose}
                    />
                )}

                {!loading && !error && !hasForm && (
                    <FallbackForm
                        skill={skill}
                        submitting={submitting}
                        submitError={submitError}
                        setSubmitting={setSubmitting}
                        setSubmitError={setSubmitError}
                        onCancel={handleClose}
                    />
                )}
            </div>
        </div>
    );
};

// ---------------------------------------------------------------------------
// Schema-driven form
// ---------------------------------------------------------------------------

interface SchemaFormProps {
    skill: SkillIndex;
    form: SkillFormData;
    submitting: boolean;
    submitError: string | null;
    setSubmitting: (v: boolean) => void;
    setSubmitError: (v: string | null) => void;
    onCancel: () => void;
}

function orderedFieldEntries(schema: FormSchema): Array<[string, FieldSpec]> {
    const required = new Set(schema.required ?? []);
    return Object.entries(schema.properties).sort(([a], [b]) => {
        const ar = required.has(a) ? 0 : 1;
        const br = required.has(b) ? 0 : 1;
        return ar - br;
    });
}

const SchemaDrivenForm: React.FC<SchemaFormProps> = ({
    skill,
    form,
    submitting,
    submitError,
    setSubmitting,
    setSubmitError,
    onCancel,
}) => {
    const [values, setValues] = useState<Record<string, unknown>>({});
    const [errors, setErrors] = useState<FieldErrors>({});
    const [preparing, setPreparing] = useState(true);
    const mountedRef = useRef(true);

    const schemaEntries = useMemo(() => orderedFieldEntries(form.schema), [form.schema]);
    const requiredSet = useMemo(() => new Set(form.schema.required ?? []), [form.schema.required]);

    useEffect(() => {
        return () => {
            mountedRef.current = false;
        };
    }, []);

    useEffect(() => {
        let cancelled = false;
        (async () => {
            setPreparing(true);
            const lastUsed = readSkillLastUsed(skill.name);
            const initial: Record<string, unknown> = {};
            for (const [name, spec] of schemaEntries) {
                if (spec.default !== undefined) {
                    initial[name] = spec.default;
                }
                if (initial[name] === undefined && spec.defaultFrom && spec.defaultFrom.length > 0) {
                    const resolved = await resolveDefaultFrom(spec.defaultFrom, {
                        skillName: skill.name,
                        lastUsedValues: lastUsed,
                    });
                    if (resolved !== undefined && resolved !== null && resolved !== "") {
                        initial[name] = resolved;
                    }
                }
                if (initial[name] === undefined && name in lastUsed) {
                    initial[name] = lastUsed[name];
                }
                if (initial[name] === undefined && spec.type === "boolean") {
                    initial[name] = false;
                }
            }
            if (!cancelled && mountedRef.current) {
                setValues(initial);
                setPreparing(false);
            }
        })();
        return () => {
            cancelled = true;
        };
    }, [skill.name, schemaEntries]);

    const visibleFields = useMemo(() => {
        const visible = new Set<string>();
        for (const [name, spec] of schemaEntries) {
            if (evaluateShowWhen(spec.showWhen, values)) visible.add(name);
        }
        return visible;
    }, [schemaEntries, values]);

    const setField = useCallback((name: string, value: unknown) => {
        setValues((prev) => ({ ...prev, [name]: value }));
        setErrors((prev) => {
            if (!prev[name]) return prev;
            const { [name]: _drop, ...rest } = prev;
            return rest;
        });
    }, []);

    const handleSubmit = useCallback(async () => {
        if (submitting || preparing) return;
        setSubmitError(null);

        const syncErrors = validateForm(form.schema, values, visibleFields);
        if (Object.keys(syncErrors).length > 0) {
            setErrors(syncErrors);
            return;
        }
        const fsErrors = await validateFormPaths(form.schema, values, visibleFields);
        const merged = mergeErrors(syncErrors, fsErrors);
        if (Object.keys(merged).length > 0) {
            setErrors(merged);
            return;
        }
        setErrors({});

        const visibleValues: Record<string, unknown> = {};
        for (const name of Object.keys(values)) {
            if (visibleFields.has(name)) visibleValues[name] = values[name];
        }

        const invocation = form.invocation ?? { mode: "skill" };
        const args = substituteTemplate(
            invocation.args ?? visibleValues,
            visibleValues,
        ) as Record<string, unknown>;

        writeSkillLastUsed(skill.name, visibleValues);

        setSubmitting(true);
        // 标记正在创建新会话，防止自动选择最近的已有会话
        useOpenCodeStore.getState().setIsCreatingNewChat(true);
        useOpenCodeStore.getState().setCurrentSessionId(null);
        postMessageToExtension({
            type: "invokeSkill",
            skillName: invocation.skillName ?? skill.name,
            args,
        });
    }, [
        submitting,
        preparing,
        form.schema,
        form.invocation,
        values,
        visibleFields,
        skill.name,
        setSubmitError,
        setSubmitting,
    ]);

    const busy = preparing || submitting;

    return (
        <form
            className="skill-form__body"
            onSubmit={(e) => {
                e.preventDefault();
                void handleSubmit();
            }}
        >
            {form.tips && (
                <div className="skill-form__tips">
                    <Lightbulb
                        size={14}
                        className="skill-form__tips-icon"
                        aria-hidden="true"
                    />
                    <span>{form.tips}</span>
                </div>
            )}

            {preparing && (
                <div className="skill-form__loading">
                    <Loader2 size={14} className="animate-spin" aria-hidden="true" />
                    正在准备字段默认值…
                </div>
            )}

            {!preparing &&
                schemaEntries.map(([name, spec]) => {
                    if (!visibleFields.has(name)) return null;
                    return (
                        <div key={name} className="skill-form__field-enter">
                            <FieldRenderer
                                name={name}
                                spec={spec}
                                value={values[name]}
                                error={errors[name]}
                                required={requiredSet.has(name)}
                                disabled={busy}
                                onChange={(v) => setField(name, v)}
                            />
                        </div>
                    );
                })}

            {submitError && (
                <div className="skill-form__form-error" role="alert">
                    <span>⚠️</span>
                    {submitError}
                </div>
            )}

            <div className="skill-form__footer">
                <button
                    type="button"
                    className="skill-form__cancel"
                    onClick={onCancel}
                    disabled={submitting}
                >
                    取消
                </button>
                <button
                    type="submit"
                    className="skill-form__submit"
                    disabled={busy}
                >
                    {submitting ? (
                        <>
                            <Loader2 size={14} className="animate-spin" aria-hidden="true" />
                            启动中…
                        </>
                    ) : (
                        <>
                            <Sparkles size={14} aria-hidden="true" />
                            开始
                        </>
                    )}
                </button>
            </div>
        </form>
    );
};

// ---------------------------------------------------------------------------
// Field renderer (widget dispatcher)
// ---------------------------------------------------------------------------

interface FieldRendererProps {
    name: string;
    spec: FieldSpec;
    value: unknown;
    error?: string;
    required: boolean;
    disabled: boolean;
    onChange: (v: unknown) => void;
}

const FieldRenderer: React.FC<FieldRendererProps> = ({
    name,
    spec,
    value,
    error,
    required,
    disabled,
    onChange,
}) => {
    const id = `skill-field-${name}`;
    const invalid = Boolean(error);

    const numberValue =
        value === undefined || value === null || value === ""
            ? ("" as const)
            : (Number(value) as number);
    const handleNumber = (v: number | "") =>
        onChange(v === "" ? undefined : v);

    const content = (() => {
        switch (spec.widget) {
            case "directory":
            case "file": {
                return (
                    <DirectoryField
                        value={typeof value === "string" ? value : ""}
                        onChange={onChange}
                        placeholder={spec.placeholder}
                        scanGlobs={spec.validation?.shouldContain}
                        help={spec.help}
                        disabled={disabled}
                    />
                );
            }
            case "select":
            case "radio": {
                return (
                    <SelectField
                        id={id}
                        value={value}
                        options={spec.enum ?? []}
                        labels={spec.enumLabels}
                        placeholder={spec.placeholder}
                        onChange={onChange}
                        invalid={invalid}
                        disabled={disabled}
                    />
                );
            }
            case "checkbox": {
                return (
                    <CheckboxField
                        id={id}
                        value={Boolean(value)}
                        onChange={onChange}
                        label={spec.placeholder}
                        disabled={disabled}
                    />
                );
            }
            case "textarea": {
                return (
                    <CodeField
                        id={id}
                        value={typeof value === "string" ? value : ""}
                        onChange={onChange}
                        placeholder={spec.placeholder ?? ""}
                        invalid={invalid}
                        disabled={disabled}
                    />
                );
            }
            case "number": {
                const integer = spec.type === "integer";
                return (
                    <NumberField
                        id={id}
                        value={numberValue}
                        onChange={handleNumber}
                        placeholder={spec.placeholder}
                        invalid={invalid}
                        disabled={disabled}
                        integer={integer}
                        min={spec.validation?.min}
                        max={spec.validation?.max}
                    />
                );
            }
            case "text":
            default: {
                if (spec.type === "integer" || spec.type === "number") {
                    return (
                        <NumberField
                            id={id}
                            value={numberValue}
                            onChange={handleNumber}
                            placeholder={spec.placeholder}
                            invalid={invalid}
                            disabled={disabled}
                            integer={spec.type === "integer"}
                            min={spec.validation?.min}
                            max={spec.validation?.max}
                        />
                    );
                }
                return (
                    <TextField
                        id={id}
                        value={typeof value === "string" ? value : ""}
                        onChange={onChange}
                        placeholder={spec.placeholder}
                        invalid={invalid}
                        disabled={disabled}
                    />
                );
            }
        }
    })();

    return (
        <FormField
            name={name}
            label={spec.title}
            required={required}
            help={spec.help}
            error={error}
        >
            {content}
        </FormField>
    );
};

// ---------------------------------------------------------------------------
// Fallback form (Skill without FORM.json)
// ---------------------------------------------------------------------------

interface FallbackProps {
    skill: SkillIndex;
    submitting: boolean;
    submitError: string | null;
    setSubmitting: (v: boolean) => void;
    setSubmitError: (v: string | null) => void;
    onCancel: () => void;
}

const FallbackForm: React.FC<FallbackProps> = ({
    skill,
    submitting,
    submitError,
    setSubmitting,
    setSubmitError,
    onCancel,
}) => {
    const [text, setText] = useState("");

    const handleSubmit = useCallback(() => {
        if (submitting) return;
        setSubmitError(null);
        setSubmitting(true);
        useOpenCodeStore.getState().setIsCreatingNewChat(true);
        useOpenCodeStore.getState().setCurrentSessionId(null);
        postMessageToExtension({
            type: "invokeSkill",
            skillName: skill.name,
            args: { description: text.trim() },
        });
    }, [skill.name, submitting, text, setSubmitError, setSubmitting]);

    const usageHint = skill.usage;
    const placeholder = skill.description || "例如：检查当前 NPU 设备状态...";

    return (
        <form
            className="skill-form__body"
            onSubmit={(e) => {
                e.preventDefault();
                handleSubmit();
            }}
        >
            {usageHint && (
                <div className="skill-form__tips">
                    <Lightbulb
                        size={14}
                        className="skill-form__tips-icon"
                        aria-hidden="true"
                    />
                    <span>{usageHint}</span>
                </div>
            )}

            <FormField name="description" label="描述" required={false}>
                <CodeField
                    id="skill-field-description"
                    value={text}
                    onChange={setText}
                    placeholder={placeholder}
                    rows={5}
                    disabled={submitting}
                />
            </FormField>

            {submitError && (
                <div className="skill-form__form-error" role="alert">
                    <span>⚠️</span>
                    {submitError}
                </div>
            )}

            <div className="skill-form__footer">
                <button
                    type="button"
                    className="skill-form__cancel"
                    onClick={onCancel}
                    disabled={submitting}
                >
                    取消
                </button>
                <button
                    type="submit"
                    className="skill-form__submit"
                    disabled={submitting}
                >
                    {submitting ? (
                        <>
                            <Loader2 size={14} className="animate-spin" aria-hidden="true" />
                            启动中…
                        </>
                    ) : (
                        <>
                            <Sparkles size={14} aria-hidden="true" />
                            开始
                        </>
                    )}
                </button>
            </div>
        </form>
    );
};

export default SkillForm;
