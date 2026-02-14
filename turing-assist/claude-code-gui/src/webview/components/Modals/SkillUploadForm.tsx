import JSZip from "jszip";
import { AlertCircle, FileArchive, Loader2, Save, Upload, X } from "lucide-react";
import React, { useCallback, useEffect, useRef, useState } from "react";

const MAX_FILE_SIZE = 25 * 1024 * 1024; // 25MB

interface SkillContent {
    name: string;
    description: string;
    content: string;
}

interface SkillUploadFormProps {
    onUploadComplete: () => void;
    onError: (error: string) => void;
    editingSkillId?: string | null;
    initialContent?: SkillContent;
}

function parseYamlFrontmatter(content: string): { frontmatter: Record<string, unknown>; content: string } {
    const frontmatterRegex = /^---\r?\n([\s\S]*?)\r?\n---\r?\n?([\s\S]*)$/;
    const match = content.match(frontmatterRegex);

    if (!match) {
        return { frontmatter: {}, content };
    }

    const yamlContent = match[1];
    const bodyContent = match[2];

    const frontmatter: Record<string, unknown> = {};
    const lines = yamlContent.split(/\r?\n/);

    for (const line of lines) {
        const colonIndex = line.indexOf(':');
        if (colonIndex > 0) {
            const key = line.slice(0, colonIndex).trim();
            const value = line.slice(colonIndex + 1).trim();
            frontmatter[key] = value;
        }
    }

    return { frontmatter, content: bodyContent };
}

function buildSkillContent(name: string, description: string, content: string): string {
    return `---
name: ${name}
description: ${description}
---

${content}`;
}

export const SkillUploadForm: React.FC<SkillUploadFormProps> = ({
    onUploadComplete,
    onError,
    editingSkillId,
    initialContent,
}) => {
    const [isDragging, setIsDragging] = useState(false);
    const [selectedFile, setSelectedFile] = useState<File | null>(null);
    const [isUploading, setIsUploading] = useState(false);
    const [isLoadingContent, setIsLoadingContent] = useState(false);
    const [isSaving, setIsSaving] = useState(false);
    const [zipFiles, setZipFiles] = useState<Map<string, Uint8Array> | null>(null);
    const fileInputRef = useRef<HTMLInputElement>(null);
    const [name, setName] = useState(initialContent?.name || "");
    const [description, setDescription] = useState(initialContent?.description || "");
    const [content, setContent] = useState(initialContent?.content || "");
    const isEditMode = !!editingSkillId;
    const isUploadModeWithFile = !isEditMode && selectedFile && zipFiles;

    useEffect(() => {
        if (initialContent) {
            setName(initialContent.name);
            setDescription(initialContent.description);
            setContent(initialContent.content);
        }
    }, [initialContent]);

    useEffect(() => {
        const handleMessage = (event: MessageEvent) => {
            const message = event.data;
            if (message.type === "skillUploaded" || message.type === "skillUpdated") {
                setIsUploading(false);
                setIsSaving(false);
                onUploadComplete();
            } else if (message.type === "skillError") {
                setIsUploading(false);
                setIsSaving(false);
                onError(message.error);
            } else if (message.type === "skillContentLoaded") {
                setIsLoadingContent(false);
                const skillContent = message.content as SkillContent;
                setName(skillContent.name);
                setDescription(skillContent.description);
                setContent(skillContent.content);
            }
        };

        window.addEventListener("message", handleMessage);
        return () => window.removeEventListener("message", handleMessage);
    }, [onUploadComplete, onError]);

    useEffect(() => {
        if (editingSkillId && !initialContent) {
            setIsLoadingContent(true);
            (vscode as any).postMessage({
                type: "getSkillContent",
                id: editingSkillId,
            });
        }
    }, [editingSkillId, initialContent]);

    const validateFile = (file: File): string | null => {
        if (!file.name.endsWith(".zip")) {
            return "Only .zip files are supported";
        }
        if (file.size > MAX_FILE_SIZE) {
            return `File size exceeds 25MB limit (${(file.size / 1024 / 1024).toFixed(1)}MB)`;
        }
        return null;
    };

    const parseZipFile = useCallback(async (file: File): Promise<void> => {
        setIsLoadingContent(true);

        try {
            const arrayBuffer = await file.arrayBuffer();
            const zip = await JSZip.loadAsync(arrayBuffer);

            const filesMap = new Map<string, Uint8Array>();

            for (const [path, zipEntry] of Object.entries(zip.files)) {
                if (zipEntry.dir) continue;
                if (path === "SKILL.md" || path.endsWith("/SKILL.md")) continue;

                const content = await zipEntry.async("uint8array");
                filesMap.set(path, content);
            }

            let skillMdContent = "";
            for (const [path, zipEntry] of Object.entries(zip.files)) {
                if (zipEntry.dir) continue;
                if (path === "SKILL.md" || path.endsWith("/SKILL.md")) {
                    skillMdContent = await zipEntry.async("string");
                    break;
                }
            }

            if (!skillMdContent) {
                throw new Error("SKILL.md not found in zip file");
            }

            const { frontmatter, content: bodyContent } = parseYamlFrontmatter(skillMdContent);
            const parsedName = (frontmatter.name as string) || "";
            const parsedDescription = (frontmatter.description as string) || "";

            if (!parsedName) {
                throw new Error("SKILL.md must contain a 'name' field in YAML frontmatter");
            }

            setName(parsedName);
            setDescription(parsedDescription);
            setContent(bodyContent);
            setZipFiles(filesMap);
            setIsLoadingContent(false);
        } catch (error) {
            setIsLoadingContent(false);
            onError(error instanceof Error ? error.message : "Failed to parse zip file");
            setSelectedFile(null);
            setZipFiles(null);
        }
    }, [onError]);

    const handleFileSelect = useCallback(async (file: File) => {
        const error = validateFile(file);
        if (error) {
            onError(error);
            setSelectedFile(null);
            setZipFiles(null);
            return;
        }

        setSelectedFile(file);

        await parseZipFile(file);
    }, [onError, parseZipFile]);

    const handleDragOver = useCallback((e: React.DragEvent) => {
        e.preventDefault();
        e.stopPropagation();
        setIsDragging(true);
    }, []);

    const handleDragLeave = useCallback((e: React.DragEvent) => {
        e.preventDefault();
        e.stopPropagation();
        setIsDragging(false);
    }, []);

    const handleDrop = useCallback((e: React.DragEvent) => {
        e.preventDefault();
        e.stopPropagation();
        setIsDragging(false);

        const files = Array.from(e.dataTransfer.files);
        if (files.length > 0) {
            handleFileSelect(files[0]);
        }
    }, [handleFileSelect]);

    const handleFileInputChange = useCallback((e: React.ChangeEvent<HTMLInputElement>) => {
        const files = e.target.files;
        if (files && files.length > 0) {
            handleFileSelect(files[0]);
        }
    }, [handleFileSelect]);

    const handleUpload = useCallback(async () => {
        if (!selectedFile || !zipFiles || isUploading) return;

        if (!name.trim()) {
            onError("Name is required");
            return;
        }
        if (!content.trim()) {
            onError("Content is required");
            return;
        }

        setIsUploading(true);

        try {
            const newSkillMdContent = buildSkillContent(name.trim(), description.trim(), content.trim());
            const zip = new JSZip();

            for (const [path, content] of zipFiles.entries()) {
                zip.file(path, content);
            }

            zip.file("SKILL.md", newSkillMdContent);

            const zipBlob = await zip.generateAsync({ type: "uint8array" });
            const base64 = btoa(String.fromCharCode(...zipBlob));

            (vscode as any).postMessage({
                type: "uploadSkill",
                fileName: selectedFile.name,
                fileData: base64,
            });
        } catch (error) {
            onError(error instanceof Error ? error.message : "Failed to create zip file");
            setIsUploading(false);
        }
    }, [selectedFile, zipFiles, name, description, content, isUploading, onError]);

    const handleSave = useCallback(() => {
        if (!editingSkillId || isSaving) return;
        if (!name.trim()) {
            onError("Name is required");
            return;
        }
        if (!content.trim()) {
            onError("Content is required");
            return;
        }

        setIsSaving(true);

        (vscode as any).postMessage({
            type: "updateSkill",
            id: editingSkillId,
            name: name.trim(),
            description: description.trim(),
            content: content.trim(),
        });
    }, [editingSkillId, name, description, content, isSaving, onError]);

    const handleCancel = useCallback(() => {
        if (isUploading || isSaving || isLoadingContent) return;
        setSelectedFile(null);
        setZipFiles(null);
        setName("");
        setDescription("");
        setContent("");
        if (fileInputRef.current) {
            fileInputRef.current.value = "";
        }
        onUploadComplete();
    }, [isUploading, isSaving, isLoadingContent, onUploadComplete]);

    const formatFileSize = (bytes: number): string => {
        if (bytes < 1024) return `${bytes} B`;
        if (bytes < 1024 * 1024) return `${(bytes / 1024).toFixed(1)} KB`;
        return `${(bytes / 1024 / 1024).toFixed(1)} MB`;
    };

    if (isLoadingContent) {
        return (
            <div className="p-6 rounded-lg bg-white/[0.02] flex items-center justify-center">
                <Loader2 className="w-6 h-6 text-white/30 animate-spin mr-2" />
                <span className="text-xs text-white/50">Loading skill content...</span>
            </div>
        );
    }

    return (
        <div className="p-3 rounded-lg bg-white/[0.02] space-y-3">
            <div className="flex items-center justify-between">
                <h4 className="text-xs font-medium text-white/70">
                    {isEditMode ? "Edit Skill" : "Upload Skill Package"}
                </h4>
                <button
                    onClick={handleCancel}
                    disabled={isUploading || isSaving || isLoadingContent}
                    className="p-1 rounded hover:bg-white/10 text-white/30 hover:text-white/50 disabled:opacity-50"
                >
                    <X className="w-3.5 h-3.5" />
                </button>
            </div>

            {/* Edit/Upload Mode: Name, Description, Content fields */}
            {(isEditMode || isUploadModeWithFile) && (
                <div className="space-y-3">
                    {/* File info (upload mode only) */}
                    {selectedFile && !isEditMode && (
                        <div className="flex items-center gap-2 p-2 rounded bg-white/[0.03]">
                            <FileArchive className="w-4 h-4 text-white/40 flex-shrink-0" />
                            <div className="min-w-0 flex-1">
                                <p className="text-xs text-white/70 truncate">{selectedFile.name}</p>
                                <p className="text-[10px] text-white/30">
                                    {formatFileSize(selectedFile.size)}
                                </p>
                            </div>
                        </div>
                    )}

                    {/* Name */}
                    <div>
                        <label className="block text-[10px] font-medium text-white/50 mb-1">
                            Name <span className="text-red-400">*</span>
                        </label>
                        <input
                            type="text"
                            value={name}
                            onChange={(e) => setName(e.target.value)}
                            disabled={isUploading || isSaving}
                            className="w-full px-2 py-1.5 text-xs bg-white/[0.03] border border-white/10 rounded text-white/70 focus:outline-none focus:border-blue-500/50 disabled:opacity-50"
                            placeholder="Skill name"
                        />
                    </div>

                    {/* Description */}
                    <div>
                        <label className="block text-[10px] font-medium text-white/50 mb-1">
                            Description
                        </label>
                        <input
                            type="text"
                            value={description}
                            onChange={(e) => setDescription(e.target.value)}
                            disabled={isUploading || isSaving}
                            className="w-full px-2 py-1.5 text-xs bg-white/[0.03] border border-white/10 rounded text-white/70 focus:outline-none focus:border-blue-500/50 disabled:opacity-50"
                            placeholder="Skill description"
                        />
                    </div>

                    {/* Content */}
                    <div>
                        <label className="block text-[10px] font-medium text-white/50 mb-1">
                            Content <span className="text-red-400">*</span>
                        </label>
                        <textarea
                            value={content}
                            onChange={(e) => setContent(e.target.value)}
                            disabled={isUploading || isSaving}
                            rows={12}
                            className="w-full px-2 py-1.5 text-xs bg-white/[0.03] border border-white/10 rounded text-white/70 focus:outline-none focus:border-blue-500/50 disabled:opacity-50 font-mono resize-y"
                            placeholder="Skill content here..."
                        />
                    </div>

                    {/* Save/Upload Button */}
                    <button
                        onClick={isEditMode ? handleSave : handleUpload}
                        disabled={isUploading || isSaving || !name.trim() || !content.trim()}
                        className={`
                            flex items-center justify-center gap-1.5 w-full py-2 text-xs font-medium rounded transition-all
                            ${isUploading || isSaving || !name.trim() || !content.trim()
                                ? "bg-white/5 text-white/20 cursor-not-allowed"
                                : "bg-blue-500/80 hover:bg-blue-500 text-white"
                            }
                        `}
                    >
                        {isUploading || isSaving ? (
                            <>
                                <Loader2 className="w-3.5 h-3.5 animate-spin" />
                                {isEditMode ? "Saving..." : "Uploading..."}
                            </>
                        ) : isEditMode ? (
                            <>
                                <Save className="w-3.5 h-3.5" />
                                Save Changes
                            </>
                        ) : (
                            <>
                                <Upload className="w-3.5 h-3.5" />
                                Upload
                            </>
                        )}
                    </button>
                </div>
            )}

            {/* Upload Mode: File selection (only when no file selected) */}
            {!isEditMode && !selectedFile && (
                <>
                    <div
                        onDragOver={handleDragOver}
                        onDragLeave={handleDragLeave}
                        onDrop={handleDrop}
                        className={`
                            relative rounded-lg border-2 border-dashed transition-all duration-200
                            ${isDragging
                                ? "border-blue-500/50 bg-blue-500/10"
                                : "border-white/10 hover:border-white/20 bg-white/[0.02]"
                            }
                        `}
                    >
                        <input
                            ref={fileInputRef}
                            type="file"
                            accept=".zip"
                            onChange={handleFileInputChange}
                            className="absolute inset-0 w-full h-full opacity-0 cursor-pointer"
                        />
                        <div className="p-6 flex flex-col items-center justify-center text-center">
                            <FileArchive className="w-8 h-8 mb-2 text-white/30" />
                            <p className="text-xs text-white/50 mb-1">
                                Drop a zip file here or click to browse
                            </p>
                            <p className="text-[10px] text-white/30">
                                Max 25MB • Must contain SKILL.md
                            </p>
                        </div>
                    </div>

                    {/* Info message */}
                    <div className="flex items-start gap-2 p-2 rounded bg-blue-500/10 border border-blue-500/20">
                        <AlertCircle className="w-3.5 h-3.5 text-blue-400 flex-shrink-0 mt-0.5" />
                        <div className="text-[10px] text-blue-300/80">
                            <p className="font-medium mb-0.5">Skill Package Format</p>
                            <p className="text-white/50">
                                Zip files must contain a SKILL.md file with YAML frontmatter defining the skill name and description.
                            </p>
                        </div>
                    </div>
                </>
            )}
        </div>
    );
};

declare const vscode: {
    postMessage: (message: unknown) => void;
};

export default SkillUploadForm;
