/**
 * ChatSkeleton Component
 *
 * 骨架屏组件，用于在视图切换时显示加载状态
 * 模拟聊天界面的布局，提供平滑的视觉过渡
 *
 * @module components/Common/ChatSkeleton
 */

import React from "react";
import { cn } from "../../../shared/utils/cn";

interface ChatSkeletonProps {
    className?: string;
    mode?: "claude" | "opencode";
}

const SkeletonMessage: React.FC<{ isUser?: boolean }> = ({ isUser = false }) => (
    <div className={cn("flex gap-3 p-4 animate-pulse", isUser ? "flex-row-reverse" : "flex-row")}>
        <div
            className={cn(
                "w-8 h-8 rounded-full shrink-0",
                isUser ? "bg-orange-500/20" : "bg-white/10",
            )}
        />
        <div className="flex-1 space-y-2">
            <div
                className={cn(
                    "h-3 rounded",
                    isUser ? "bg-orange-500/10 w-3/4 ml-auto" : "bg-white/5 w-1/4",
                )}
            />
            <div className="space-y-1.5">
                <div className="h-3 bg-white/5 rounded w-full" />
                <div className="h-3 bg-white/5 rounded w-5/6" />
                <div className="h-3 bg-white/5 rounded w-4/6" />
            </div>
        </div>
    </div>
);

const SkeletonInput: React.FC = () => (
    <div className="border-t border-white/10 p-4 animate-pulse">
        <div className="flex items-center gap-2 bg-white/5 rounded-lg p-3">
            <div className="w-6 h-6 bg-white/10 rounded" />
            <div className="flex-1 h-4 bg-white/10 rounded" />
            <div className="w-8 h-8 bg-orange-500/20 rounded-lg" />
        </div>
        <div className="flex items-center gap-2 mt-2 px-1">
            <div className="w-6 h-6 bg-white/10 rounded" />
            <div className="w-6 h-6 bg-white/10 rounded" />
            <div className="w-6 h-6 bg-white/10 rounded" />
            <div className="flex-1" />
            <div className="h-3 bg-white/5 rounded w-16" />
        </div>
    </div>
);

const SkeletonHeader: React.FC<{ activeTab?: number }> = ({ activeTab = 0 }) => (
    <div className="border-b border-white/10 p-3 animate-pulse">
        <div className="flex items-center gap-2">
            <div className="w-6 h-6 bg-white/10 rounded" />
            <div className="h-4 bg-white/10 rounded w-32" />
            <div className="flex-1" />
            <div className="flex gap-1">
                {[
                    { label: "默认", width: "w-7" },
                    { label: "OpenCode", width: "w-12" },
                    { label: "ClaudeCode", width: "w-14" },
                ].map((item, index) => (
                    <div
                        key={item.label}
                        className={cn(
                            "px-3 py-1 rounded-full",
                            index === activeTab ? "bg-orange-500/15" : "bg-transparent",
                        )}
                    >
                        <div
                            className={cn(
                                "h-3 rounded",
                                item.width,
                                index === activeTab ? "bg-transparent" : "bg-white/10",
                            )}
                        />
                    </div>
                ))}
            </div>
        </div>
    </div>
);

export const ChatSkeleton: React.FC<ChatSkeletonProps> = ({ className, mode = "claude" }) => {
    return (
        <div
            className={cn(
                "flex flex-col h-screen bg-[#181818] text-white",
                "transition-opacity duration-300",
                className,
            )}
        >
            <SkeletonHeader activeTab={mode === "opencode" ? 1 : 2} />

            <div className="flex-1 overflow-hidden">
                <div className="space-y-1">
                    <SkeletonMessage isUser={true} />
                    <SkeletonMessage />
                    <SkeletonMessage isUser={true} />
                    <SkeletonMessage />
                </div>
            </div>

            <SkeletonInput />

            <div className="absolute inset-0 bg-gradient-to-b from-transparent via-transparent to-black/20 pointer-events-none" />
        </div>
    );
};

export const OpenCodeSkeleton: React.FC<ChatSkeletonProps> = ({ className }) => {
    return (
        <div
            className={cn(
                "flex flex-col h-screen bg-[#181818] text-white",
                "transition-opacity duration-300",
                className,
            )}
        >
            <div className="border-b border-white/10 p-3 animate-pulse">
                <div className="flex items-center gap-3">
                    <div className="w-8 h-8 bg-white/10 rounded-lg" />
                    <div className="h-4 bg-white/10 rounded w-40" />
                    <div className="flex-1" />
                    <div className="flex gap-1">
                        <div className="px-3 py-1 rounded-full bg-transparent">
                            <div className="w-7 h-3 bg-white/10 rounded" />
                        </div>
                        <div className="px-3 py-1 rounded-full bg-orange-500/15">
                            <div className="w-12 h-3 bg-transparent" />
                        </div>
                        <div className="px-3 py-1 rounded-full bg-transparent">
                            <div className="w-14 h-3 bg-white/10 rounded" />
                        </div>
                    </div>
                </div>
            </div>

            <div className="flex-1 overflow-hidden p-4">
                <div className="space-y-6">
                    <div className="flex gap-3 animate-pulse">
                        <div className="w-8 h-8 bg-white/10 rounded-full shrink-0" />
                        <div className="flex-1 bg-white/5 rounded-lg p-4 space-y-2">
                            <div className="h-3 bg-white/10 rounded w-full" />
                            <div className="h-3 bg-white/10 rounded w-5/6" />
                            <div className="h-3 bg-white/10 rounded w-4/6" />
                        </div>
                    </div>
                    <div className="flex gap-3 justify-end animate-pulse">
                        <div className="bg-orange-500/10 rounded-lg p-4 space-y-2 max-w-[80%]">
                            <div className="h-3 bg-orange-500/20 rounded w-48" />
                        </div>
                        <div className="w-8 h-8 bg-orange-500/20 rounded-full shrink-0" />
                    </div>
                    <div className="flex gap-3 animate-pulse">
                        <div className="w-8 h-8 bg-white/10 rounded-full shrink-0" />
                        <div className="flex-1 space-y-3">
                            <div className="bg-white/5 rounded-lg p-3 flex items-center gap-2">
                                <div className="w-5 h-5 bg-white/10 rounded" />
                                <div className="h-3 bg-white/10 rounded flex-1" />
                                <div className="w-4 h-4 bg-green-500/20 rounded" />
                            </div>
                            <div className="bg-white/5 rounded-lg p-4 space-y-2">
                                <div className="h-3 bg-white/10 rounded w-full" />
                                <div className="h-3 bg-white/10 rounded w-3/4" />
                            </div>
                        </div>
                    </div>
                </div>
            </div>

            <div className="border-t border-white/10 p-3 animate-pulse">
                <div className="bg-white/5 rounded-lg p-3">
                    <div className="flex items-center gap-2">
                        <div className="w-6 h-6 bg-white/10 rounded" />
                        <div className="flex-1 h-4 bg-white/10 rounded" />
                        <div className="w-8 h-8 bg-orange-500/20 rounded-lg" />
                    </div>
                    <div className="flex items-center gap-2 mt-2">
                        <div className="h-5 bg-white/5 rounded px-2 w-12" />
                        <div className="h-5 bg-white/5 rounded px-2 w-16" />
                        <div className="flex-1" />
                        <div className="h-3 bg-white/5 rounded w-20" />
                    </div>
                </div>
            </div>
        </div>
    );
};

export const ModeSwitchSkeleton: React.FC<ChatSkeletonProps> = ({ mode = "claude" }) => {
    return mode === "opencode" ? <OpenCodeSkeleton /> : <ChatSkeleton mode={mode} />;
};

export default ChatSkeleton;
