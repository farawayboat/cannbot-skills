/**
 * Common Components
 *
 * Reusable UI components shared across the webview application.
 *
 * @module components/Common
 */

export { ErrorBoundary, withErrorBoundary } from "./ErrorBoundary";
export { WSLAlert } from "./WSLAlert";
export { CodeBlock } from "./CodeBlock";
export type { CodeBlockProps } from "./CodeBlock";
export { StatusBadge } from "./StatusBadge";
export type { StatusBadgeProps, StatusVariant } from "./StatusBadge";
export { CollapsibleSection } from "./CollapsibleSection";
export type { CollapsibleSectionProps } from "./CollapsibleSection";
export { ToolIcon, getToolIcon } from "./ToolIcon";
export type { ToolIconProps } from "./ToolIcon";
export { ChatSkeleton, OpenCodeSkeleton, ModeSwitchSkeleton } from "./ChatSkeleton";
export { DirectoryPicker } from "./DirectoryPicker";
export type { DirectoryPickerProps } from "./DirectoryPicker";
export {
    FormField,
    TextField,
    NumberField,
    SelectField,
    CheckboxField,
    CodeField,
    DirectoryField,
} from "./FormFields";
export type {
    FormFieldProps,
    TextFieldProps,
    NumberFieldProps,
    SelectFieldProps,
    CheckboxFieldProps,
    CodeFieldProps,
    DirectoryFieldProps,
} from "./FormFields";
