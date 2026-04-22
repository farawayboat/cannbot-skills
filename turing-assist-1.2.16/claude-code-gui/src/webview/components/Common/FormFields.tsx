/**
 * FormFields
 *
 * Thin form controls used by SkillForm. Each control renders ONLY the input
 * element — the label / required marker / help tooltip / error row live in
 * the shared `FormField` wrapper so every field picks up the same layout
 * without prop drilling.
 *
 * The split lets SkillForm compose the label once and pass any of these
 * controls as children, keeping the schema-driven renderer small.
 */

import React, { useCallback } from "react";
import { ChevronDown, HelpCircle } from "lucide-react";
import { DirectoryPicker } from "./DirectoryPicker";
import "./FormFields.css";

// ---------------------------------------------------------------------------
// FormField: shared label + help + error shell.
// ---------------------------------------------------------------------------

export interface FormFieldProps {
    name: string;
    label: string;
    required?: boolean;
    help?: string;
    error?: string;
    children: React.ReactNode;
}

export const FormField: React.FC<FormFieldProps> = ({
    name,
    label,
    required,
    help,
    error,
    children,
}) => {
    const hasError = Boolean(error);
    return (
        <div
            className="form-field"
            data-has-error={hasError ? "true" : "false"}
        >
            <label className="form-field__label" htmlFor={`skill-field-${name}`}>
                <span className="form-field__label-text">
                    {label}
                    {required && (
                        <span className="form-field__required" aria-hidden="true">
                            ✱
                        </span>
                    )}
                </span>
                {help && (
                    <span className="form-field__help" title={help} aria-label={help}>
                        <HelpCircle size={12} aria-hidden="true" />
                    </span>
                )}
            </label>
            <div className="form-field__control">{children}</div>
            {hasError && (
                <div className="form-field__error" role="alert">
                    {error}
                </div>
            )}
        </div>
    );
};

// ---------------------------------------------------------------------------
// TextField
// ---------------------------------------------------------------------------

export interface TextFieldProps {
    id: string;
    value: string;
    onChange: (v: string) => void;
    placeholder?: string;
    invalid?: boolean;
    disabled?: boolean;
}

export const TextField: React.FC<TextFieldProps> = ({
    id,
    value,
    onChange,
    placeholder,
    invalid,
    disabled,
}) => (
    <input
        id={id}
        className="form-field__input"
        type="text"
        value={value}
        placeholder={placeholder}
        onChange={(e) => onChange(e.target.value)}
        disabled={disabled}
        aria-invalid={invalid ? "true" : "false"}
    />
);

// ---------------------------------------------------------------------------
// NumberField
// ---------------------------------------------------------------------------

export interface NumberFieldProps {
    id: string;
    value: number | "";
    onChange: (v: number | "") => void;
    placeholder?: string;
    invalid?: boolean;
    disabled?: boolean;
    integer?: boolean;
    min?: number;
    max?: number;
}

export const NumberField: React.FC<NumberFieldProps> = ({
    id,
    value,
    onChange,
    placeholder,
    invalid,
    disabled,
    integer,
    min,
    max,
}) => {
    const handle = useCallback(
        (raw: string) => {
            if (raw === "") {
                onChange("");
                return;
            }
            const parsed = integer ? parseInt(raw, 10) : Number(raw);
            if (Number.isNaN(parsed)) {
                onChange("");
                return;
            }
            onChange(parsed);
        },
        [onChange, integer],
    );

    return (
        <input
            id={id}
            className="form-field__input"
            type="number"
            value={value === "" ? "" : String(value)}
            placeholder={placeholder}
            onChange={(e) => handle(e.target.value)}
            disabled={disabled}
            aria-invalid={invalid ? "true" : "false"}
            step={integer ? 1 : undefined}
            min={min}
            max={max}
        />
    );
};

// ---------------------------------------------------------------------------
// SelectField (supports `select` + `radio` widgets)
// ---------------------------------------------------------------------------

export interface SelectFieldProps {
    id: string;
    value: unknown;
    options: Array<string | number>;
    labels?: string[];
    onChange: (v: string | number) => void;
    placeholder?: string;
    invalid?: boolean;
    disabled?: boolean;
}

export const SelectField: React.FC<SelectFieldProps> = ({
    id,
    value,
    options,
    labels,
    onChange,
    placeholder,
    invalid,
    disabled,
}) => {
    const stringValue = value === undefined || value === null ? "" : String(value);

    return (
        <div className="form-field__select-wrap">
            <select
                id={id}
                className="form-field__input form-field__select"
                value={stringValue}
                disabled={disabled}
                aria-invalid={invalid ? "true" : "false"}
                onChange={(e) => {
                    const raw = e.target.value;
                    const match = options.find((opt) => String(opt) === raw);
                    onChange(match === undefined ? raw : match);
                }}
            >
                {placeholder && stringValue === "" && (
                    <option value="" disabled>
                        {placeholder}
                    </option>
                )}
                {options.map((opt, i) => (
                    <option key={String(opt)} value={String(opt)}>
                        {labels?.[i] ?? String(opt)}
                    </option>
                ))}
            </select>
            <ChevronDown
                className="form-field__select-icon"
                size={14}
                aria-hidden="true"
            />
        </div>
    );
};

// ---------------------------------------------------------------------------
// CheckboxField (pill-style switch)
// ---------------------------------------------------------------------------

export interface CheckboxFieldProps {
    id: string;
    value: boolean;
    onChange: (v: boolean) => void;
    label?: string;
    disabled?: boolean;
}

export const CheckboxField: React.FC<CheckboxFieldProps> = ({
    id,
    value,
    onChange,
    label,
    disabled,
}) => (
    <label className="form-field__switch" htmlFor={id}>
        <input
            id={id}
            type="checkbox"
            className="form-field__switch-input"
            checked={value}
            disabled={disabled}
            onChange={(e) => onChange(e.target.checked)}
        />
        <span className="form-field__switch-track" aria-hidden="true">
            <span className="form-field__switch-thumb" />
        </span>
        {label && <span className="form-field__switch-label">{label}</span>}
    </label>
);

// ---------------------------------------------------------------------------
// CodeField (multi-line monospace)
// ---------------------------------------------------------------------------

export interface CodeFieldProps {
    id: string;
    value: string;
    onChange: (v: string) => void;
    placeholder?: string;
    rows?: number;
    invalid?: boolean;
    disabled?: boolean;
}

export const CodeField: React.FC<CodeFieldProps> = ({
    id,
    value,
    onChange,
    placeholder,
    rows = 6,
    invalid,
    disabled,
}) => (
    <textarea
        id={id}
        className="form-field__input form-field__code"
        value={value}
        placeholder={placeholder}
        onChange={(e) => onChange(e.target.value)}
        disabled={disabled}
        rows={rows}
        spellCheck={false}
        aria-invalid={invalid ? "true" : "false"}
    />
);

// ---------------------------------------------------------------------------
// DirectoryField (wraps shared DirectoryPicker)
// ---------------------------------------------------------------------------

export interface DirectoryFieldProps {
    value: string;
    onChange: (v: string) => void;
    placeholder?: string;
    scanGlobs?: string[];
    help?: string;
    disabled?: boolean;
}

export const DirectoryField: React.FC<DirectoryFieldProps> = ({
    value,
    onChange,
    placeholder,
    scanGlobs,
    help,
    disabled,
}) => (
    <DirectoryPicker
        value={value}
        onChange={onChange}
        scanGlobs={scanGlobs}
        label=""
        placeholder={placeholder ?? "点击选择目录"}
        help={help}
        disabled={disabled}
    />
);
