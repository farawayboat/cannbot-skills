import { useState, useCallback, useEffect, useRef } from "react";
import { getVSCode } from "./useVSCode";
import type { FileMentionRequest } from "../../shared/types/index";

export interface FileItem {
    path: string;
    name: string;
    type: "file" | "directory";
    extension?: string;
}

interface UseFileMentionReturn {
    isActive: boolean;
    query: string;
    files: FileItem[];
    selectedIndex: number;
    isLoading: boolean;
    setQuery: (query: string) => void;
    setSelectedIndex: (index: number) => void;
    close: () => void;
    selectFile: (file: FileItem) => void;
    handleFocus: () => void;
    handleBlur: () => void;
}

const AT_TRIGGER_REGEX = /@(\S*)$/;

export function useFileMention(
    content: string,
    onInsertText: (text: string) => void
): UseFileMentionReturn {
    const [isActive, setIsActive] = useState(false);
    const [query, setQuery] = useState("");
    const [files, setFiles] = useState<FileItem[]>([]);
    const [selectedIndex, setSelectedIndex] = useState(0);
    const [isLoading, setIsLoading] = useState(false);
    const debounceTimerRef = useRef<NodeJS.Timeout | null>(null);
    const vscodeApi = getVSCode();
    const isFocusedRef = useRef(false);
    const lastContentRef = useRef(content);
    // Track if user manually closed the dropdown (e.g., with ESC)
    const isManuallyClosedRef = useRef(false);

    const requestFiles = useCallback(
        (searchQuery: string) => {
            if (debounceTimerRef.current) {
                clearTimeout(debounceTimerRef.current);
            }

            setIsLoading(true);
            debounceTimerRef.current = setTimeout(() => {
                if (vscodeApi) {
                    const request: FileMentionRequest = {
                        type: "fileMentionRequest",
                        query: searchQuery,
                    };
                    vscodeApi.postMessage(request);
                }
            }, 150);
        },
        [vscodeApi]
    );

    useEffect(() => {
        const match = content.match(AT_TRIGGER_REGEX);
        
        // Reset manual close flag when content changes (user continues typing)
        if (content !== lastContentRef.current) {
            isManuallyClosedRef.current = false;
        }
        
        if (match && isFocusedRef.current && !isManuallyClosedRef.current) {
            const triggerPart = match[1];
            
            if (!isActive) {
                setIsActive(true);
                setQuery(triggerPart);
                setSelectedIndex(0);
                requestFiles(triggerPart);
            } else if (triggerPart !== query) {
                setQuery(triggerPart);
                requestFiles(triggerPart);
            }
            
            lastContentRef.current = content;
        } else if (isActive) {
            setIsActive(false);
            setQuery("");
            setFiles([]);
            setSelectedIndex(0);
            lastContentRef.current = content;
        }
    }, [content, isActive, query, requestFiles]);

    const handleFocus = useCallback(() => {
        isFocusedRef.current = true;
        // Reset manual close flag on explicit focus
        isManuallyClosedRef.current = false;
        const match = content.match(AT_TRIGGER_REGEX);
        if (match && !isActive) {
            const triggerPart = match[1];
            setIsActive(true);
            setQuery(triggerPart);
            setSelectedIndex(0);
            requestFiles(triggerPart);
        }
    }, [content, isActive, requestFiles]);

    const handleBlur = useCallback(() => {
        isFocusedRef.current = false;
        if (isActive) {
            setIsActive(false);
            setQuery("");
            setFiles([]);
            setSelectedIndex(0);
        }
    }, [isActive]);

    useEffect(() => {
        if (!vscodeApi) return;

        const handler = (event: MessageEvent) => {
            const message = event.data;
            if (message.type === "fileMentionResponse") {
                setFiles(message.files || []);
                setSelectedIndex(0);
                setIsLoading(false);
            }
        };

        window.addEventListener("message", handler);
        return () => window.removeEventListener("message", handler);
    }, [vscodeApi]);

    const close = useCallback(() => {
        // Mark as manually closed to prevent auto-reopen
        isManuallyClosedRef.current = true;
        setIsActive(false);
        setQuery("");
        setFiles([]);
        setSelectedIndex(0);
    }, []);

    const selectFile = useCallback(
        (file: FileItem) => {
            const match = content.match(AT_TRIGGER_REGEX);
            if (match) {
                const prefix = content.substring(0, match.index);
                const newText = prefix + "@" + file.path + " ";
                onInsertText(newText);
            }
            close();
        },
        [content, onInsertText, close]
    );

    return {
        isActive,
        query,
        files,
        selectedIndex,
        isLoading,
        setQuery,
        setSelectedIndex,
        close,
        selectFile,
        handleFocus,
        handleBlur,
    };
}

export default useFileMention;
