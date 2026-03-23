import { useSkillsStore } from "@stores/skillsStore";
import { AlertCircle, AlertTriangle, Loader2, Package } from "lucide-react";
import React, { useCallback, useEffect, useState } from "react";
import { SkillCard } from "./SkillCard";
import { SkillUploadForm } from "./SkillUploadForm";

export interface SkillsTabProps {
    initialSkills?: ReturnType<typeof useSkillsStore.getState>["skills"];
}

export const SkillsTab: React.FC<SkillsTabProps> = ({ initialSkills }) => {
    const [showUploadForm, setShowUploadForm] = useState(false);
    const [editingSkillId, setEditingSkillId] = useState<string | null>(null);
    const [error, setError] = useState<string | null>(null);
    const [success, setSuccess] = useState<string | null>(null);
    const [deleteConfirm, setDeleteConfirm] = useState<{ id: string; name: string } | null>(null);

    const {
        skills,
        isLoading,
        uploadProgress,
        upsertSkill,
        deleteSkill,
        toggleSkill,
        setLoading,
    } = useSkillsStore();

    useEffect(() => {
        vscode.postMessage({ type: "loadSkills" });
    }, []);

    useEffect(() => {
        const handleMessage = (event: MessageEvent) => {
            const message = event.data;
            switch (message.type) {
                case "skillsData":
                    console.log("[SkillsTab] Received skillsData from extension:", message.skills.map((s: any) => ({ id: s.metadata.id, isBuiltIn: s.isBuiltIn })));
                    const currentState = useSkillsStore.getState();
                    const currentIds = new Set(currentState.skills.map(s => s.metadata.id));
                    const newIds = new Set(message.skills.map((s: any) => s.metadata.id));

                    // First, delete skills that are no longer present
                    currentIds.forEach(id => {
                        if (!newIds.has(id)) {
                            currentState.deleteSkill(id);
                        }
                    });

                    // Then, upsert all skills from extension (extension is the source of truth)
                    message.skills.forEach((skill: any) => {
                        console.log("[SkillsTab] Upserting skill:", skill.metadata.id, "isBuiltIn:", skill.isBuiltIn, "enabled:", skill.enabled);
                        // Ensure isBuiltIn is explicitly set from extension data
                        const skillWithExplicitBuiltIn = {
                            ...skill,
                            isBuiltIn: skill.isBuiltIn === true, // Force boolean
                        };
                        upsertSkill(skillWithExplicitBuiltIn);
                    });
                    
                    // Verify store state after upsert
                    setTimeout(() => {
                        const verifyState = useSkillsStore.getState();
                        console.log("[SkillsTab] Store state after upsert:", verifyState.skills.map(s => ({ id: s.metadata.id, isBuiltIn: s.isBuiltIn })));
                    }, 0);
                    
                    setLoading(false);
                    break;
                case "skillUploaded":
                    upsertSkill(message.skill);
                    setShowUploadForm(false);
                    setSuccess(`skills "${message.skill.metadata.name}" 上传成功！`);
                    setTimeout(() => setSuccess(null), 3000);
                    setLoading(false);
                    break;
                case "skillError":
                    setError(message.error);
                    setTimeout(() => setError(null), 5000);
                    setLoading(false);
                    break;
                case "skillDeleted":
                    deleteSkill(message.id);
                    setSuccess(`skills已删除`);
                    setTimeout(() => setSuccess(null), 3000);
                    break;
                case "skillToggled":
                    upsertSkill({
                        ...message.skill,
                        error: undefined,
                    });
                    break;
                case "skillUpdated":
                    upsertSkill({
                        ...message.skill,
                        error: undefined,
                    });
                    setEditingSkillId(null);
                    setSuccess(`skills "${message.skill.metadata.name}" 更新成功！`);
                    setTimeout(() => setSuccess(null), 3000);
                    break;
                case "builtInSkillsSynced":
                    setLoading(false);
                    break;
            }
        };

        window.addEventListener("message", handleMessage);
        return () => window.removeEventListener("message", handleMessage);
    }, [upsertSkill, deleteSkill, setLoading]);

    const handleToggleSkill = useCallback((id: string) => {
        const skill = skills.find((s) => s.metadata.id === id);
        if (!skill) return;

        toggleSkill(id);

        vscode.postMessage({
            type: "toggleSkill",
            id,
            enabled: !skill.enabled,
        });
    }, [skills, toggleSkill]);

    const handleDeleteSkill = useCallback((id: string) => {
        const skill = skills.find((s) => s.metadata.id === id);
        if (!skill) return;

        setDeleteConfirm({ id, name: skill.metadata.name });
    }, [skills]);

    const confirmDelete = useCallback(() => {
        if (!deleteConfirm) return;

        vscode.postMessage({
            type: "deleteSkill",
            id: deleteConfirm.id,
        });

        setDeleteConfirm(null);
    }, [deleteConfirm]);

    const cancelDelete = useCallback(() => {
        setDeleteConfirm(null);
    }, []);

    const handleEditSkill = useCallback((id: string) => {
        setEditingSkillId(id);
        setShowUploadForm(true);
    }, []);

    const handleEditComplete = useCallback(() => {
        setEditingSkillId(null);
        setShowUploadForm(false);
    }, []);

    const handleUploadError = useCallback((errorMessage: string) => {
        setError(errorMessage);
        setTimeout(() => setError(null), 5000);
    }, []);

    const sortedSkills = [...skills].sort((a, b) => {
        if (a.enabled !== b.enabled) {
            return a.enabled ? -1 : 1;
        }
        return a.metadata.name.localeCompare(b.metadata.name);
    });

    return (
        <div className="space-y-4">
            {/* Notifications */}
            {error && (
                <div className="flex items-center gap-2 p-2 rounded-lg bg-red-500/10 border border-red-500/30">
                    <AlertCircle className="w-4 h-4 text-red-400 flex-shrink-0" />
                    <span className="text-xs text-red-300">{error}</span>
                    <button
                        onClick={() => setError(null)}
                        className="ml-auto p-1 rounded hover:bg-red-500/20 text-red-400"
                    >
                        ×
                    </button>
                </div>
            )}

            {success && (
                <div className="flex items-center gap-2 p-2 rounded-lg bg-green-500/10 border border-green-500/30">
                    <span className="text-xs text-green-300">{success}</span>
                    <button
                        onClick={() => setSuccess(null)}
                        className="ml-auto p-1 rounded hover:bg-green-500/20 text-green-400"
                    >
                        ×
                    </button>
                </div>
            )}

            {/* Skills List */}
            <div className="space-y-2">
                {isLoading && skills.length === 0 ? (
                    <div className="p-6 text-center rounded-xl border border-dashed border-white/20">
                        <Loader2 className="w-6 h-6 mx-auto mb-2 text-white/30 animate-spin" />
                        <p className="text-xs text-white/50">加载skills中...</p>
                    </div>
                ) : sortedSkills.length === 0 ? (
                    <div className="p-6 text-center rounded-xl border border-dashed border-white/20">
                        <Package className="w-6 h-6 mx-auto mb-2 text-white/30" />
                        <p className="text-xs text-white/50">暂无自定义skills</p>
                        <p className="text-[10px] text-white/30 mt-1">
                            上传skills以开始使用
                        </p>
                    </div>
                ) : (
                    <div className="grid gap-2">
                        {sortedSkills.map((skill) => (
                            <SkillCard
                                key={skill.metadata.id}
                                skill={skill}
                                onToggle={handleToggleSkill}
                                onDelete={handleDeleteSkill}
                                onEdit={handleEditSkill}
                            />
                        ))}
                    </div>
                )}
            </div>

            {/* Upload Form */}
            {showUploadForm ? (
                <SkillUploadForm
                    onUploadComplete={handleEditComplete}
                    onError={handleUploadError}
                    editingSkillId={editingSkillId}
                />
            ) : (
                <>
                    <button
                        onClick={() => setShowUploadForm(true)}
                        className="w-full py-2 text-xs font-medium rounded-lg
                            bg-white/[0.03] hover:bg-white/[0.06] text-white/50 hover:text-white/70
                            transition-all flex items-center justify-center gap-1.5"
                    >
                        <Package className="w-3.5 h-3.5" />
                        上传skills
                    </button>

                    {/* 
                    <button
                        onClick={() => vscode.postMessage({ type: "resetBuiltInSkills" })}
                        className="w-full py-2 text-xs font-medium rounded-lg
                            bg-blue-500/20 hover:bg-blue-500/30 text-blue-300 hover:text-blue-200
                            transition-all flex items-center justify-center gap-1.5"
                    >
                        重置内置skills
                    </button>
                    */}
                </>
            )}

            {/* Delete Confirmation Modal */}
            {deleteConfirm && (
                <div className="fixed inset-0 z-50 flex items-center justify-center">
                    {/* Backdrop */}
                    <div
                        className="absolute inset-0 bg-black/50 backdrop-blur-sm"
                        onClick={cancelDelete}
                    />

                    {/* Modal */}
                    <div className="relative bg-[#1e1e1e] border border-white/10 rounded-lg shadow-xl max-w-sm w-full mx-4">
                        <div className="p-4">
                            <div className="flex items-center gap-3 mb-3">
                                <div className="p-2 rounded-full bg-red-500/20">
                                    <AlertTriangle className="w-5 h-5 text-red-400" />
                                </div>
                                <h3 className="text-sm font-medium text-white/90">删除skills</h3>
                            </div>

                            <p className="text-xs text-white/60 mb-4">
                                确定要删除 "{deleteConfirm.name}" 吗？此操作无法撤销。
                            </p>

                            <div className="flex gap-2 justify-end">
                                <button
                                    onClick={cancelDelete}
                                    className="px-3 py-1.5 text-xs font-medium rounded bg-white/[0.05] text-white/60 hover:bg-white/[0.10] transition-colors"
                                >
                                    取消
                                </button>
                                <button
                                    onClick={confirmDelete}
                                    className="px-3 py-1.5 text-xs font-medium rounded bg-red-500/80 hover:bg-red-500 text-white transition-colors"
                                >
                                    删除
                                </button>
                            </div>
                        </div>
                    </div>
                </div>
            )}
        </div>
    );
};

declare const vscode: {
    postMessage: (message: unknown) => void;
};

export default SkillsTab;
