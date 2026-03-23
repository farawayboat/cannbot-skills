import type { SkillConfig } from "@stores/skillsStore";
import { AlertCircle, Edit, FileText, Trash2, Zap } from "lucide-react";
import React from "react";

export interface SkillCardProps {
    skill: SkillConfig;
    onToggle: (id: string) => void;
    onDelete: (id: string) => void;
    onEdit?: (id: string) => void;
}

export const SkillCard: React.FC<SkillCardProps> = ({ skill, onToggle, onDelete, onEdit }) => {
    const { metadata, enabled, error, isBuiltIn } = skill;

    return (
        <div
            className={`
                relative rounded-lg transition-all duration-200 overflow-hidden
                ${enabled ? "bg-white/[0.03]" : "bg-white/[0.02] opacity-60"}
                hover:bg-white/[0.05]
                ${error ? "border border-red-500/30" : ""}
            `}
        >
            <div className="px-3 py-2.5">
                {/* Header Row */}
                <div className="flex items-center justify-between gap-3">
                    <div className="flex items-center gap-2.5 min-w-0">
                        <div
                            className={`
                                flex-shrink-0 w-7 h-7 rounded flex items-center justify-center
                                ${enabled ? "bg-blue-500/20 text-blue-400" : "bg-white/[0.06] text-white/40"}
                            `}
                        >
                            <FileText className="w-3.5 h-3.5" />
                        </div>
                        <div className="min-w-0 flex-1">
                            <h3 className="text-[13px] font-medium text-white/90 truncate">
                                {metadata.name}
                            </h3>
                            {metadata.version && (
                                <span className="text-[9px] text-white/30 font-mono">
                                    v{metadata.version}
                                </span>
                            )}
                        </div>
                        {metadata.category && (
                            <span className="px-1.5 py-0.5 text-[9px] font-medium uppercase rounded bg-white/[0.06] text-white/50 flex-shrink-0">
                                {metadata.category}
                            </span>
                        )}
                    </div>

                    <div className="flex items-center gap-2 flex-shrink-0">
                        <label className="relative inline-flex items-center cursor-pointer">
                            <input
                                type="checkbox"
                                checked={enabled}
                                onChange={() => !isBuiltIn && onToggle(metadata.id)}
                                disabled={isBuiltIn}
                                className="sr-only peer"
                            />
                            <div
                                className={`
                                    w-7 h-4 rounded-full transition-all duration-200
                                    peer-checked:bg-blue-500/80
                                    ${isBuiltIn ? "opacity-40 cursor-not-allowed" : "bg-white/10"}
                                    after:content-[''] after:absolute after:top-0.5 after:left-0.5
                                    after:bg-white after:rounded-full after:h-3 after:w-3
                                    after:transition-all after:duration-200
                                    peer-checked:after:translate-x-3
                            `}
                            />
                        </label>
                        {onEdit && !isBuiltIn && (
                            <button
                                onClick={() => onEdit(metadata.id)}
                                className="p-1 rounded text-blue-400 hover:text-blue-300 hover:bg-blue-500/10 transition-colors"
                                title="编辑skills"
                            >
                                <Edit className="w-3.5 h-3.5" />
                            </button>
                        )}
                        {!isBuiltIn && (
                            <button
                                onClick={() => onDelete(metadata.id)}
                                className="p-1 rounded text-red-500 hover:text-red-400 hover:bg-red-500/10 transition-colors"
                                title="删除skills"
                            >
                                <Trash2 className="w-3.5 h-3.5" />
                            </button>
                        )}
                    </div>
                </div>

                {/* Description */}
                {metadata.description && (
                    <p className="mt-2 text-[11px] text-white/40 line-clamp-2">
                        {metadata.description}
                    </p>
                )}

                {/* Metadata */}
                <div className="mt-2 flex items-center gap-3 text-[10px] text-white/30">
                    {metadata.author && (
                        <span className="truncate">作者: {metadata.author}</span>
                    )}
                    {metadata.requires && metadata.requires.length > 0 && (
                        <span className="flex items-center gap-1 truncate">
                            <Zap className="w-3 h-3" />
                            {metadata.requires.length} 个工具
                        </span>
                    )}
                </div>

                {/* Error Message */}
                {error && (
                    <div className="mt-2 flex items-center gap-1.5 text-[10px] text-red-400">
                        <AlertCircle className="w-3 h-3 flex-shrink-0" />
                        <span className="truncate">{error}</span>
                    </div>
                )}
            </div>
        </div>
    );
};
