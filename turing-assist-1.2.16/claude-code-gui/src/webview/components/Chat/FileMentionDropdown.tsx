import React, { useCallback, useEffect, useRef } from "react";
import { Folder, File } from "lucide-react";

export interface FileItem {
    path: string;
    name: string;
    type: "file" | "directory";
    extension?: string;
}

interface FileMentionDropdownProps {
    isOpen: boolean;
    onClose: () => void;
    onSelect: (file: FileItem) => void;
    files: FileItem[];
    selectedIndex: number;
    onSelectedIndexChange: (index: number) => void;
    isLoading: boolean;
}

const FILE_ICONS: Record<string, string> = {
    ts: "📜",
    tsx: "⚛️",
    js: "🟨",
    jsx: "⚛️",
    json: "📄",
    md: "📝",
    css: "🎨",
    scss: "🎨",
    html: "🌐",
    py: "🐍",
    rs: "🦀",
    go: "🐹",
    java: "☕",
    rb: "💎",
    php: "🐘",
    c: "⚙️",
    cpp: "⚙️",
    h: "⚙️",
    sh: "💻",
    yaml: "⚙️",
    yml: "⚙️",
    toml: "⚙️",
    xml: "📋",
    svg: "🖼️",
    png: "🖼️",
    jpg: "🖼️",
    jpeg: "🖼️",
    gif: "🖼️",
    sql: "🗄️",
    directory: "📁",
    default: "📄",
};

const getFileIcon = (file: FileItem): string => {
    if (file.type === "directory") return FILE_ICONS.directory;
    const ext = file.extension?.toLowerCase() || "";
    return FILE_ICONS[ext] || FILE_ICONS.default;
};

const isDirectory = (path: string): boolean => {
    const parts = path.split("/");
    const lastPart = parts[parts.length - 1];
    return !lastPart.includes(".");
};

export const FileMentionDropdown: React.FC<FileMentionDropdownProps> = ({
    isOpen,
    onClose,
    onSelect,
    files,
    selectedIndex,
    onSelectedIndexChange,
    isLoading,
}) => {
    const listRef = useRef<HTMLUListElement>(null);

    const handleKeyDown = useCallback(
        (e: KeyboardEvent) => {
            if (!isOpen) return;
            
            switch (e.key) {
                case "ArrowDown":
                    e.preventDefault();
                    e.stopImmediatePropagation();
                    onSelectedIndexChange(Math.min(selectedIndex + 1, files.length - 1));
                    break;
                case "ArrowUp":
                    e.preventDefault();
                    e.stopImmediatePropagation();
                    onSelectedIndexChange(Math.max(selectedIndex - 1, 0));
                    break;
                case "Enter":
                    e.preventDefault();
                    e.stopImmediatePropagation();
                    if (files[selectedIndex]) {
                        onSelect(files[selectedIndex]);
                    }
                    break;
                case "Escape":
                    e.preventDefault();
                    e.stopImmediatePropagation();
                    onClose();
                    break;
            }
        },
        [isOpen, files, selectedIndex, onSelectedIndexChange, onSelect, onClose]
    );

    useEffect(() => {
        if (isOpen) {
            document.addEventListener("keydown", handleKeyDown, true);
            return () => document.removeEventListener("keydown", handleKeyDown, true);
        }
    }, [isOpen, handleKeyDown]);

    useEffect(() => {
        if (listRef.current && files.length > 0) {
            const selectedItem = listRef.current.children[selectedIndex] as HTMLElement;
            selectedItem?.scrollIntoView({ block: "nearest" });
        }
    }, [selectedIndex, files.length]);

    if (!isOpen) return null;

    return (
        <div className="absolute z-50 bottom-full left-0 mb-2 w-80 bg-[#1a1a1a] border border-white/10 rounded-xl shadow-2xl overflow-hidden animate-slide-up backdrop-blur-xl">
            <div className="px-3 py-2 border-b border-white/5">
                <span className="text-xs text-white/50">选择项目文件</span>
            </div>
            <ul
                ref={listRef}
                className="max-h-56 overflow-y-auto divide-y divide-white/5"
                role="listbox"
                aria-activedescendant={`file-${selectedIndex}`}
            >
                {isLoading ? (
                    <li className="px-3 py-4 text-sm text-white/40 text-center flex items-center justify-center gap-2">
                        <div className="w-4 h-4 border-2 border-orange-400 border-t-transparent rounded-full animate-spin" />
                        加载中...
                    </li>
                ) : files.length === 0 ? (
                    <li className="px-3 py-4 text-sm text-white/40 text-center">
                        暂无文件
                    </li>
                ) : (
                    files.map((file, index) => (
                        <li
                            key={file.path}
                            id={`file-${index}`}
                            role="option"
                            aria-selected={index === selectedIndex}
                            onClick={(e) => {
                                e.preventDefault();
                                e.stopPropagation();
                                onSelect(file);
                            }}
                            onMouseDown={(e) => {
                                e.preventDefault();
                                e.stopPropagation();
                            }}
                            onMouseEnter={() => onSelectedIndexChange(index)}
                            className={`
                flex items-center gap-2 px-3 py-2 cursor-pointer
                transition-colors
                ${
                    index === selectedIndex
                        ? "bg-orange-500/10 text-orange-400"
                        : "hover:bg-white/10 text-white/80"
                }
              `}
                        >
                            <span className="text-base flex-shrink-0">
                                {isDirectory(file.path) ? (
                                    <Folder className="w-4 h-4 text-blue-400" />
                                ) : (
                                    <span>{getFileIcon(file)}</span>
                                )}
                            </span>
                            <div className="min-w-0 flex-1">
                                <div className="text-sm font-medium truncate">
                                    {file.name}
                                </div>
                                <div className="text-xs text-white/40 truncate">
                                    {file.path}
                                </div>
                            </div>
                        </li>
                    ))
                )}
            </ul>
            <div className="flex items-center gap-3 px-3 py-2 border-t border-white/5 text-xs text-white/40">
                <span>
                    <kbd className="px-1 py-0.5 rounded bg-white/10">↑</kbd>
                    <kbd className="px-1 py-0.5 rounded bg-white/10 ml-0.5">↓</kbd> 导航
                </span>
                <span>
                    <kbd className="px-1 py-0.5 rounded bg-white/10">Enter</kbd> 选择
                </span>
                <span>
                    <kbd className="px-1 py-0.5 rounded bg-white/10">Esc</kbd> 关闭
                </span>
            </div>
        </div>
    );
};

export default FileMentionDropdown;
