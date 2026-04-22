/**
 * DirectoryPicker
 *
 * Smart directory selector used across Skill forms and Team launch.
 * - Shows a path display with a "重选" button once picked.
 * - Opens a dropdown on trigger: "最近使用" + "工作区候选" + "手动浏览…".
 * - Workspace candidates are scanned lazily via `useDirectoryPicker.scanCandidates`
 *   so a cold open doesn't pay the fs walk cost.
 * - Selection writes through `useDirectoryPicker` (which persists to localStorage).
 *
 * Keyboard: ArrowUp / ArrowDown traverse items, Enter activates, Esc closes.
 */

import React, {
    useCallback,
    useEffect,
    useMemo,
    useRef,
    useState,
} from "react";
import {
    ChevronDown,
    Folder,
    FolderOpen,
    HelpCircle,
    History as HistoryIcon,
    Loader2,
    Star,
    X,
} from "lucide-react";
import { useDirectoryPicker } from "../../hooks/useDirectoryPicker";
import "./DirectoryPicker.css";

const DEFAULT_SCAN_GLOBS = ["*.cpp", "CMakeLists.txt"];
const MAX_RECENT = 5;

interface CandidateEntry {
    path: string;
    /** true when the candidate path hit every requested glob (shouldContain style). */
    starred?: boolean;
}

export interface DirectoryPickerProps {
    /** Current value (absolute path). */
    value?: string;
    /** Called when the user picks or clears a directory. Empty string = cleared. */
    onChange: (path: string) => void;
    /**
     * Glob patterns used to scan workspace candidates. Defaults to operator folders
     * (`*.cpp` / `CMakeLists.txt`).
     */
    scanGlobs?: string[];
    /** Short label shown above the trigger. */
    label?: string;
    /** Placeholder when no value is selected. */
    placeholder?: string;
    /** Help tooltip shown next to the label. */
    help?: string;
    /** Disable all interactions. */
    disabled?: boolean;
}

export const DirectoryPicker: React.FC<DirectoryPickerProps> = ({
    value,
    onChange,
    scanGlobs,
    label = "选择目录",
    placeholder = "点击选择目录",
    help = "💡 什么是算子目录？通常是含 .cpp/.h 和 CMakeLists.txt 的目录",
    disabled = false,
}) => {
    const { pickDirectory, scanCandidates, lastUsed } = useDirectoryPicker();

    const [open, setOpen] = useState(false);
    const [candidates, setCandidates] = useState<CandidateEntry[]>([]);
    const [scanning, setScanning] = useState(false);
    const [scanError, setScanError] = useState<string | null>(null);
    const [activeIndex, setActiveIndex] = useState(0);

    const rootRef = useRef<HTMLDivElement>(null);
    const triggerRef = useRef<HTMLButtonElement>(null);

    const globsKey = useMemo(() => (scanGlobs || DEFAULT_SCAN_GLOBS).join("|"), [scanGlobs]);

    const doScan = useCallback(async () => {
        setScanning(true);
        setScanError(null);
        try {
            const effectiveGlobs = scanGlobs && scanGlobs.length > 0 ? scanGlobs : DEFAULT_SCAN_GLOBS;
            const paths = await scanCandidates(effectiveGlobs);
            setCandidates(paths.map((p) => ({ path: p, starred: false })));
        } catch (err) {
            setScanError(err instanceof Error ? err.message : String(err));
            setCandidates([]);
        } finally {
            setScanning(false);
        }
    }, [scanCandidates, scanGlobs]);

    // Lazy scan: only when the dropdown is opened for the first time per glob-set.
    const hasScannedRef = useRef<string | null>(null);
    useEffect(() => {
        if (!open) return;
        if (hasScannedRef.current === globsKey) return;
        hasScannedRef.current = globsKey;
        void doScan();
    }, [open, globsKey, doScan]);

    // Close on outside click / Escape.
    useEffect(() => {
        if (!open) return;
        const handlePointer = (event: MouseEvent) => {
            if (!rootRef.current) return;
            if (!rootRef.current.contains(event.target as Node)) {
                setOpen(false);
            }
        };
        const handleKey = (event: KeyboardEvent) => {
            if (event.key === "Escape") {
                setOpen(false);
                triggerRef.current?.focus();
            }
        };
        window.addEventListener("mousedown", handlePointer);
        window.addEventListener("keydown", handleKey);
        return () => {
            window.removeEventListener("mousedown", handlePointer);
            window.removeEventListener("keydown", handleKey);
        };
    }, [open]);

    const recent = useMemo(() => lastUsed.slice(0, MAX_RECENT), [lastUsed]);
    const filteredCandidates = useMemo(
        // hide candidates that are already in recent to keep the list tight
        () => candidates.filter((c) => !recent.includes(c.path)),
        [candidates, recent],
    );

    // Flat keyboard-navigable list. Index order mirrors the render order below.
    const items = useMemo(() => {
        const rows: Array<{ kind: "recent" | "candidate" | "browse"; path?: string }> = [];
        recent.forEach((path) => rows.push({ kind: "recent", path }));
        filteredCandidates.forEach((c) => rows.push({ kind: "candidate", path: c.path }));
        rows.push({ kind: "browse" });
        return rows;
    }, [recent, filteredCandidates]);

    useEffect(() => {
        setActiveIndex(0);
    }, [open]);

    const commit = useCallback(
        (path: string) => {
            onChange(path);
            setOpen(false);
            triggerRef.current?.focus();
        },
        [onChange],
    );

    const handleBrowse = useCallback(async () => {
        const picked = await pickDirectory();
        if (picked) {
            commit(picked);
        }
    }, [pickDirectory, commit]);

    const handleClear = useCallback(
        (event: React.MouseEvent) => {
            event.stopPropagation();
            onChange("");
        },
        [onChange],
    );

    const handleKeyDown = (event: React.KeyboardEvent<HTMLDivElement>) => {
        if (!open) {
            if (event.key === "Enter" || event.key === " " || event.key === "ArrowDown") {
                event.preventDefault();
                setOpen(true);
            }
            return;
        }
        if (event.key === "ArrowDown") {
            event.preventDefault();
            setActiveIndex((i) => (i + 1) % items.length);
        } else if (event.key === "ArrowUp") {
            event.preventDefault();
            setActiveIndex((i) => (i - 1 + items.length) % items.length);
        } else if (event.key === "Enter") {
            event.preventDefault();
            const target = items[activeIndex];
            if (!target) return;
            if (target.kind === "browse") {
                void handleBrowse();
            } else if (target.path) {
                commit(target.path);
            }
        }
    };

    return (
        <div
            ref={rootRef}
            className="directory-picker"
            onKeyDown={handleKeyDown}
        >
            {label && (
                <div className="directory-picker__label">
                    <span className="directory-picker__label-icon" aria-hidden="true">
                        <FolderOpen size={14} />
                    </span>
                    <span>{label}</span>
                    {help && (
                        <span className="directory-picker__help" title={help}>
                            <HelpCircle size={12} aria-hidden="true" />
                        </span>
                    )}
                </div>
            )}

            <div style={{ display: "flex", alignItems: "center", gap: 4 }}>
                <button
                    ref={triggerRef}
                    type="button"
                    className="directory-picker__trigger"
                    aria-haspopup="listbox"
                    aria-expanded={open}
                    disabled={disabled}
                    onClick={() => !disabled && setOpen((o) => !o)}
                >
                    {value ? (
                        <span
                            className="directory-picker__trigger-value"
                            title={value}
                        >
                            {value}
                        </span>
                    ) : (
                        <span className="directory-picker__trigger-placeholder">
                            {placeholder}
                        </span>
                    )}
                    <ChevronDown
                        className="directory-picker__trigger-icon"
                        size={14}
                        aria-hidden="true"
                    />
                </button>
                {value && !disabled && (
                    <button
                        type="button"
                        className="directory-picker__reset"
                        title="清空"
                        aria-label="清空已选目录"
                        onClick={handleClear}
                    >
                        <X size={14} aria-hidden="true" />
                    </button>
                )}
            </div>

            {open && (
                <div className="directory-picker__dropdown" role="listbox">
                    {recent.length > 0 && (
                        <div className="directory-picker__section">
                            <div className="directory-picker__section-title">
                                <HistoryIcon size={12} aria-hidden="true" />
                                最近使用
                            </div>
                            {recent.map((path, index) => (
                                <button
                                    key={path}
                                    type="button"
                                    role="option"
                                    aria-selected={items[activeIndex]?.path === path}
                                    data-active={items[activeIndex]?.path === path}
                                    className="directory-picker__item"
                                    onMouseEnter={() => setActiveIndex(index)}
                                    onClick={() => commit(path)}
                                >
                                    <Folder
                                        className="directory-picker__item-icon"
                                        size={14}
                                        aria-hidden="true"
                                    />
                                    <span className="directory-picker__item-path" title={path}>
                                        {path}
                                    </span>
                                </button>
                            ))}
                        </div>
                    )}

                    <div className="directory-picker__section">
                        <div className="directory-picker__section-title">
                            <Star size={12} aria-hidden="true" />
                            工作区候选
                        </div>
                        {scanning && (
                            <div className="directory-picker__loading">
                                <Loader2 size={12} className="animate-spin" aria-hidden="true" />
                                扫描工作区…
                            </div>
                        )}
                        {!scanning && scanError && (
                            <div className="directory-picker__empty">
                                扫描失败：{scanError}
                            </div>
                        )}
                        {!scanning &&
                            !scanError &&
                            filteredCandidates.length === 0 && (
                                <div className="directory-picker__empty">
                                    🔍 没找到匹配的目录，使用下方手动浏览
                                </div>
                            )}
                        {!scanning &&
                            filteredCandidates.map((candidate, i) => {
                                const listIndex = recent.length + i;
                                return (
                                    <button
                                        key={candidate.path}
                                        type="button"
                                        role="option"
                                        aria-selected={activeIndex === listIndex}
                                        data-active={activeIndex === listIndex}
                                        data-starred={candidate.starred ? "true" : "false"}
                                        className="directory-picker__item"
                                        onMouseEnter={() => setActiveIndex(listIndex)}
                                        onClick={() => commit(candidate.path)}
                                    >
                                        {candidate.starred ? (
                                            <Star
                                                className="directory-picker__item-icon"
                                                size={14}
                                                aria-hidden="true"
                                            />
                                        ) : (
                                            <Folder
                                                className="directory-picker__item-icon"
                                                size={14}
                                                aria-hidden="true"
                                            />
                                        )}
                                        <span
                                            className="directory-picker__item-path"
                                            title={candidate.path}
                                        >
                                            {candidate.path}
                                        </span>
                                    </button>
                                );
                            })}
                    </div>

                    <div className="directory-picker__section">
                        <button
                            type="button"
                            role="option"
                            aria-selected={activeIndex === items.length - 1}
                            data-active={activeIndex === items.length - 1}
                            className="directory-picker__browse"
                            onClick={handleBrowse}
                        >
                            <FolderOpen size={14} aria-hidden="true" />
                            手动浏览…
                        </button>
                    </div>
                </div>
            )}
        </div>
    );
};

export default DirectoryPicker;
