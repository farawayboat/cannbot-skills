/**
 * JourneyTimeline Component
 *
 * Main timeline component that displays messages and tool executions.
 * Redesigned with vertical timeline layout - nodes on left, content on right.
 *
 * @module components/Chat/JourneyTimeline
 */

import React, { useMemo, useState, useCallback, useEffect, useRef } from "react";
import type { Message } from "../../App";
import { Message as MessageComponent } from "../Message";
import { EmptyState } from "./EmptyState";
import { ToolStep } from "./ToolStep";
import { PlanGroup } from "./PlanGroup";
import { TimelineNode } from "./TimelineNode";
import { getGroupStatus, getStepStatus } from "./utils";
import type {
    TimelineItem,
    TimelineItemTool,
    TimelinePlanGroup,
    JourneyTimelineProps,
} from "./types";

/**
 * Extract text content from message content (string or array of content blocks)
 */
function extractContentText(
    content: string | Array<{ type: string; thinking?: string; text?: string }> | undefined,
): string {
    if (!content) return "";
    if (typeof content === "string") return content;
    if (Array.isArray(content)) {
        return content
            .map((block) => {
                if (block.type === "thinking" && block.thinking) {
                    return block.thinking;
                }
                if (block.type === "text" && block.text) {
                    return block.text;
                }
                return "";
            })
            .join("");
    }
    return "";
}

/**
 * Build timeline items from messages
 */
function buildTimelineItems(messages: Message[]): TimelineItem[] {
    const timeline: TimelineItem[] = [];
    const orphanToolIndex = new Map<string, number>();
    let currentPlan: TimelinePlanGroup | null = null;
    let currentPlanSteps = new Map<string, TimelineItemTool>();

    const flushPlan = () => {
        if (currentPlan) {
            // Filter out plan groups with title "Task plan" and empty content
            const contentText = extractContentText(currentPlan.assistant.content);
            const isTaskPlanTitle =
                contentText.trim() === "Task plan" || contentText.trim().startsWith("Task plan\n");
            const isEmptyContent = contentText.trim() === "" || contentText.trim() === "Task plan";

            if (!(isTaskPlanTitle && isEmptyContent)) {
                timeline.push(currentPlan);
            } else {
                console.log("[JourneyTimeline] Filtering out empty Task plan from timeline");
            }
            currentPlan = null;
            currentPlanSteps = new Map();
        }
    };

    const addToolToPlan = (message: Message): boolean => {
        if (!currentPlan) return false;
        const stepId = message.toolUseId || message.id;
        const existing = currentPlanSteps.get(stepId);

        if (message.messageType === "tool_use") {
            if (!existing) {
                const step: TimelineItemTool = {
                    kind: "tool",
                    id: stepId,
                    toolUse: message,
                    timestamp: message.timestamp,
                };
                currentPlanSteps.set(stepId, step);
                currentPlan.steps.push(step);
            } else {
                existing.toolUse = message;
            }
            return true;
        }

        if (message.hidden) return true;

        if (!existing) {
            const step: TimelineItemTool = {
                kind: "tool",
                id: stepId,
                toolResult: message,
                timestamp: message.timestamp,
            };
            currentPlanSteps.set(stepId, step);
            currentPlan.steps.push(step);
        } else {
            existing.toolResult = message;
        }
        return true;
    };

    const addOrphanTool = (message: Message) => {
        const stepId = message.toolUseId || message.id;
        const existingIndex = orphanToolIndex.get(stepId);

        if (message.messageType === "tool_use") {
            if (existingIndex === undefined) {
                const step: TimelineItemTool = {
                    kind: "tool",
                    id: stepId,
                    toolUse: message,
                    timestamp: message.timestamp,
                };
                orphanToolIndex.set(stepId, timeline.length);
                timeline.push(step);
            } else {
                const item = timeline[existingIndex];
                if (item && item.kind === "tool") item.toolUse = message;
            }
            return;
        }

        if (message.hidden) return;

        if (existingIndex === undefined) {
            const step: TimelineItemTool = {
                kind: "tool",
                id: stepId,
                toolResult: message,
                timestamp: message.timestamp,
            };
            orphanToolIndex.set(stepId, timeline.length);
            timeline.push(step);
        } else {
            const item = timeline[existingIndex];
            if (item && item.kind === "tool") item.toolResult = message;
        }
    };

    messages.forEach((message) => {
        // Hide Bash tool with dir command from timeline (forbidden command)
        if (message.role === "tool" && message.toolName === "Bash" && message.rawInput) {
            const command = String(message.rawInput.command || "").toLowerCase();
            if (command.includes("dir") || command.startsWith("dir ")) {
                console.log("[JourneyTimeline] Filtering out Bash dir command from timeline");
                return;
            }
        }

        if (message.role === "assistant") {
            flushPlan();
            currentPlan = {
                kind: "plan",
                id: message.id,
                assistant: message,
                steps: [],
                timestamp: message.timestamp,
            };
            return;
        }
        if (
            message.role === "tool" &&
            (message.messageType === "tool_use" || message.messageType === "tool_result")
        ) {
            if (!addToolToPlan(message)) addOrphanTool(message);
            return;
        }
        flushPlan();
        timeline.push({ kind: "message", message });
    });
    flushPlan();

    return timeline;
}

/**
 * Main JourneyTimeline component
 */
const USER_COLLAPSED_PLANS_KEY = "journey-timeline-user-collapsed-plans";

export const JourneyTimeline: React.FC<JourneyTimelineProps> = ({
    messages,
    isProcessing,
    showEmptyState = true,
    onAction,
    claudeCliStatus,
    onRecheckCli,
}) => {
    const [collapsedPlans, setCollapsedPlans] = useState<Record<string, boolean>>({});
    const [collapsedSteps, setCollapsedSteps] = useState<Record<string, boolean>>({});
    const [copiedPlanId, setCopiedPlanId] = useState<string | null>(null);
    const [autoExpandedPlanId, setAutoExpandedPlanId] = useState<string | null>(null);
    const bottomRef = useRef<HTMLDivElement>(null);
    const userToggledPlansRef = useRef<Set<string>>(new Set());
    const prevPlanCountRef = useRef<number>(0);
    const userHasScrolledRef = useRef<boolean>(false);

    // Load user-collapsed plans from localStorage on mount
    useEffect(() => {
        try {
            const saved = localStorage.getItem(USER_COLLAPSED_PLANS_KEY);
            if (saved) {
                const collapsedPlanIds = JSON.parse(saved) as string[];
                userToggledPlansRef.current = new Set(collapsedPlanIds);
            }
        } catch (error) {
            console.error("[JourneyTimeline] Failed to load user-collapsed plans:", error);
        }
    }, []);

    // Save user-collapsed plans to localStorage when they change
    useEffect(() => {
        try {
            const collapsedPlanIds = Array.from(userToggledPlansRef.current);
            localStorage.setItem(USER_COLLAPSED_PLANS_KEY, JSON.stringify(collapsedPlanIds));
        } catch (error) {
            console.error("[JourneyTimeline] Failed to save user-collapsed plans:", error);
        }
    }, [collapsedPlans]);

    const items = useMemo<TimelineItem[]>(() => buildTimelineItems(messages), [messages]);
    const lastAssistantId = useMemo(() => {
        for (let i = messages.length - 1; i >= 0; i -= 1) {
            if (messages[i].role === "assistant") {
                return messages[i].id;
            }
        }
        return null;
    }, [messages]);

    // Track the last plan group and auto-expand/collapse logic
    useEffect(() => {
        const planGroups = items.filter((item) => item.kind === "plan") as TimelinePlanGroup[];
        if (planGroups.length > 0) {
            const lastPlan = planGroups[planGroups.length - 1];
            setAutoExpandedPlanId(lastPlan.id);

            // Check if a new plan group was added
            const currentPlanCount = planGroups.length;
            const hasNewPlan = currentPlanCount > prevPlanCountRef.current;
            prevPlanCountRef.current = currentPlanCount;

            // Auto-expand new plan groups and collapse previous ones
            setCollapsedPlans((prev) => {
                const newCollapsedPlans = { ...prev };

                planGroups.forEach((plan, index) => {
                    const isLastPlan = index === planGroups.length - 1;
                    const wasUserToggled = userToggledPlansRef.current.has(plan.id);

                    // Last plan is always expanded
                    if (isLastPlan) {
                        newCollapsedPlans[plan.id] = true; // expanded
                    } else if (hasNewPlan && !wasUserToggled) {
                        // If a new plan was added and user didn't manually toggle this plan,
                        // collapse the previous plans
                        newCollapsedPlans[plan.id] = false; // collapsed
                    } else if (prev[plan.id] === undefined) {
                        // First time seeing this plan, collapse it (it's not the last one)
                        newCollapsedPlans[plan.id] = false; // collapsed
                    }
                    // Otherwise keep the existing state (user manually toggled)
                });

                return newCollapsedPlans;
            });
        }
    }, [items]);

    useEffect(() => {
        if (bottomRef.current && isProcessing && !userHasScrolledRef.current) {
            bottomRef.current.scrollIntoView({ behavior: "smooth" });
        }
    }, [items, isProcessing]);

    // Track user scrolling to prevent auto-scroll
    useEffect(() => {
        const container = bottomRef.current?.parentElement;
        if (!container) return;

        const handleScroll = () => {
            userHasScrolledRef.current = true;
        };

        container.addEventListener("scroll", handleScroll);
        return () => {
            container.removeEventListener("scroll", handleScroll);
        };
    }, []);

    // Handle content update from typewriter effect (auto-scroll)
    const handleContentUpdate = useCallback(() => {
        if (bottomRef.current) {
            bottomRef.current.scrollIntoView({ behavior: "smooth" });
        }
    }, []);

    const togglePlan = useCallback((id: string, isOpen: boolean) => {
        userToggledPlansRef.current.add(id);
        setCollapsedPlans((prev) => ({ ...prev, [id]: !isOpen }));
    }, []);

    const toggleStep = useCallback((id: string, isExecuting: boolean) => {
        setCollapsedSteps((prev) => ({
            ...prev,
            [id]: !(prev[id] ?? !isExecuting),
        }));
    }, []);

    const handleCopyPlan = useCallback(
        async (event: React.MouseEvent, id: string, content: string) => {
            event.stopPropagation();
            try {
                await navigator.clipboard.writeText(content);
                setCopiedPlanId(id);
                setTimeout(() => setCopiedPlanId(null), 2000);
            } catch (error) {
                console.error("Failed to copy response:", error);
            }
        },
        [],
    );

    if (items.length === 0 && showEmptyState) {
        return (
            <EmptyState
                onAction={onAction}
                claudeCliStatus={claudeCliStatus}
                onRecheckCli={onRecheckCli}
            />
        );
    }

    // Build a map of non-user message indices for continuous timeline
    const nonUserIndices = items
        .map((item, index) => ({ item, index }))
        .filter(({ item }) => item.kind !== "message")
        .map(({ index }) => index);

    return (
        <div className="px-4 md:px-6 pr-2 md:pr-3 pb-4">
            {/* Timeline Container */}
            <div className="w-full">
                <div className="space-y-6">
                    {items.map((item, index) => {
                        const isFirst = index === 0;
                        const isLast = index === items.length - 1;

                        // Get item timestamp and status
                        let timestamp: number;
                        let isActive = false;
                        let isCompleted = false;
                        let nodeType: "default" | "assistant" | "tool" | "message" = "default";

                        if (item.kind === "message") {
                            timestamp =
                                typeof item.message.timestamp === "number"
                                    ? item.message.timestamp
                                    : item.message.timestamp.getTime();
                            nodeType = "message";
                            isCompleted = true;
                        } else if (item.kind === "tool") {
                            timestamp =
                                typeof item.timestamp === "number"
                                    ? item.timestamp
                                    : item.timestamp.getTime();
                            nodeType = "tool";
                            const status = getStepStatus(item);
                            isActive = status === "executing";
                            isCompleted = status === "completed";
                        } else {
                            timestamp =
                                typeof item.timestamp === "number"
                                    ? item.timestamp
                                    : item.timestamp.getTime();
                            nodeType = "assistant";
                            const groupStatus = getGroupStatus(item, isProcessing);
                            isActive = groupStatus === "executing";
                            isCompleted = groupStatus === "completed";
                        }

                        const itemKey = item.kind === "message" ? item.message.id : item.id;
                        const isUserMessage = item.kind === "message";

                        return (
                            <div key={itemKey} className="group">
                                {/* Left side - No placeholder space for alignment, let content align directly */}

                                {/* Right side - Content Card */}
                                <div className="w-full">
                                    {isUserMessage ? (
                                        <div className="transform transition-all duration-300 hover:translate-x-1">
                                            <MessageComponent
                                                message={item.message}
                                                showPreview={item.message.id === lastAssistantId}
                                            />
                                        </div>
                                    ) : item.kind === "tool" ? (
                                        <div className="transform transition-all duration-300 hover:translate-x-1">
                                            <ToolStep
                                                step={item}
                                                forceExpanded={true}
                                                isProcessing={isProcessing}
                                                collapsedSteps={collapsedSteps}
                                                onToggleStep={toggleStep}
                                            />
                                        </div>
                                    ) : (
                                        <div className="transform transition-all duration-300 hover:translate-x-1">
                                            <PlanGroup
                                                item={item}
                                                isProcessing={isProcessing}
                                                isPlanOpen={(() => {
                                                    // Use the collapsedPlans state (true = expanded, false = collapsed)
                                                    const expandedValue = collapsedPlans[item.id];

                                                    // If user has manually toggled, use their preference
                                                    if (expandedValue !== undefined) {
                                                        return expandedValue;
                                                    }

                                                    // Default: collapse all except for last one (and not processing)
                                                    const planGroups = items.filter(
                                                        (i) => i.kind === "plan",
                                                    ) as TimelinePlanGroup[];
                                                    const lastPlanGroup =
                                                        planGroups[planGroups.length - 1];
                                                    return (
                                                        !isProcessing &&
                                                        lastPlanGroup?.id === item.id
                                                    );
                                                })()}
                                                showActions={item.assistant.id === lastAssistantId}
                                                copiedPlanId={copiedPlanId}
                                                collapsedSteps={collapsedSteps}
                                                onTogglePlan={togglePlan}
                                                onToggleStep={toggleStep}
                                                onCopyPlan={handleCopyPlan}
                                                onContentUpdate={handleContentUpdate}
                                                isLastSummary={(() => {
                                                    const isLastPlan =
                                                        autoExpandedPlanId === item.id;
                                                    const wasUserToggled =
                                                        userToggledPlansRef.current.has(item.id);
                                                    const isCollapsed =
                                                        collapsedPlans[item.id] === false;

                                                    if (wasUserToggled && isCollapsed) {
                                                        return false;
                                                    }

                                                    return isLastPlan;
                                                })()}
                                            />
                                        </div>
                                    )}
                                </div>
                            </div>
                        );
                    })}
                </div>
            </div>

            <div ref={bottomRef} className="h-4" />
        </div>
    );
};

export default JourneyTimeline;
