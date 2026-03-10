/**
 * OpenCode Chat Question Flow
 *
 * 问题询问流程组件 - 替换输入区域显示
 * 从 Palot apps/desktop/src/renderer/components/chat/chat-question.tsx 适配
 *
 * @module components/OpenCode/ChatQuestion
 */

import React, { memo, useCallback, useEffect, useRef, useState } from "react";
import {
    ArrowRight,
    Loader2,
    MessageCircleQuestion,
    Send,
    SkipForward,
    Zap,
} from "lucide-react";
import { cn } from "../../../shared/utils/cn";

// ============================================================================
// Types
// ============================================================================

export interface QuestionOption {
    label: string;
    description?: string;
}

export interface QuestionInfo {
    /** 问题内容 */
    question: string;
    /** 选项列表 */
    options?: QuestionOption[];
    /** 是否多选 */
    multiple?: boolean;
    /** 是否允许自定义输入 */
    custom?: boolean;
}

export interface QuestionRequest {
    /** 请求 ID */
    id: string;
    /** 问题列表 */
    questions: QuestionInfo[];
    /** 关联的工具调用 ID */
    toolCallId?: string;
}

/** 答案类型：每个问题的答案是一个字符串数组 */
export type QuestionAnswer = string[];

interface ChatQuestionFlowProps {
    /** 所有待处理的问题请求 */
    questions: QuestionRequest[];
    /** 回复问题回调 */
    onReply: (requestId: string, answers: QuestionAnswer[]) => Promise<void>;
    /** 跳过问题回调 */
    onReject: (requestId: string) => Promise<void>;
    /** 是否禁用 */
    disabled?: boolean;
    /** 是否来自子 Agent */
    isFromSubAgent?: boolean;
}

// ============================================================================
// Helpers
// ============================================================================

/** 构建最终答案数组 */
function buildAnswers(
    questions: QuestionInfo[],
    selections: Map<number, Set<string>>,
    customTexts: Map<number, string>,
): QuestionAnswer[] {
    return questions.map((_, idx) => {
        const selected = Array.from(selections.get(idx) ?? []);
        const custom = (customTexts.get(idx) ?? "").trim();
        if (custom) selected.push(custom);
        return selected;
    });
}

/** 检查单个问题是否已回答 */
function isQuestionAnswered(
    index: number,
    selections: Map<number, Set<string>>,
    customTexts: Map<number, string>,
): boolean {
    const selected = selections.get(index);
    const custom = (customTexts.get(index) ?? "").trim();
    return (selected && selected.size > 0) || custom.length > 0;
}

// ============================================================================
// Sub-component: single question renderer
// ============================================================================

interface QuestionSectionProps {
    info: QuestionInfo;
    index: number;
    selected: Set<string>;
    customText: string;
    onToggle: (index: number, label: string) => void;
    onCustomChange: (index: number, value: string) => void;
    onSubmitCustom?: () => void;
    disabled: boolean;
}

function QuestionSection({
    info,
    index,
    selected,
    customText,
    onToggle,
    onCustomChange,
    onSubmitCustom,
    disabled,
}: QuestionSectionProps) {
    const isMultiple = info.multiple === true;
    const allowCustom = info.custom !== false;

    return (
        <fieldset aria-label={info.question} className="border-none p-0 m-0">
            {/* 选项 */}
            <div className="space-y-0.5 px-3 pt-2 pb-1">
                {info.options?.map((option) => {
                    const isSelected = selected.has(option.label);

                    return (
                        <button
                            key={option.label}
                            type="button"
                            aria-pressed={isSelected}
                            onClick={() => onToggle(index, option.label)}
                            disabled={disabled}
                            className={cn(
                                "flex w-full items-start gap-2 rounded-md px-2 py-1.5 text-left text-sm transition-colors",
                                isSelected ? "bg-muted" : "hover:bg-muted/50",
                                disabled && "cursor-not-allowed opacity-50",
                            )}
                        >
                            {/* Radio / checkbox indicator */}
                            <span
                                className={cn(
                                    "mt-1 flex size-3.5 shrink-0 items-center justify-center border transition-colors",
                                    isMultiple ? "rounded" : "rounded-full",
                                    isSelected
                                        ? "border-foreground bg-foreground"
                                        : "border-muted-foreground/40",
                                )}
                                aria-hidden="true"
                            >
                                {isSelected && (
                                    <svg
                                        viewBox="0 0 12 12"
                                        className="size-2 fill-current text-background"
                                        aria-hidden="true"
                                    >
                                        {isMultiple ? (
                                            <path
                                                d="M10 3L4.5 8.5L2 6"
                                                fill="none"
                                                stroke="currentColor"
                                                strokeWidth="2"
                                                strokeLinecap="round"
                                                strokeLinejoin="round"
                                            />
                                        ) : (
                                            <circle cx="6" cy="6" r="3" />
                                        )}
                                    </svg>
                                )}
                            </span>

                            {/* Label + description */}
                            <span className="min-w-0 flex-1">
                                <span className="text-foreground">{option.label}</span>
                                {option.description && (
                                    <span className="block text-muted-foreground text-xs mt-0.5 line-clamp-2">
                                        {option.description}
                                    </span>
                                )}
                            </span>
                        </button>
                    );
                })}
            </div>

            {/* 自定义输入 */}
            {allowCustom && (
                <div className="px-3 pb-2 pt-1">
                    <input
                        id={`question-custom-${index}`}
                        type="text"
                        value={customText}
                        onChange={(e) => onCustomChange(index, e.target.value)}
                        onKeyDown={(e) => {
                            if (e.key === "Enter" && !e.shiftKey) {
                                e.preventDefault();
                                onSubmitCustom?.();
                            }
                        }}
                        placeholder="输入自定义答案..."
                        disabled={disabled}
                        className="w-full rounded-md border border-border bg-background px-2.5 py-1.5 text-sm text-foreground placeholder:text-muted-foreground/50 transition-colors focus:border-muted-foreground focus:outline-none disabled:cursor-not-allowed disabled:opacity-50"
                    />
                </div>
            )}
        </fieldset>
    );
}

// ============================================================================
// Progress dots
// ============================================================================

function StepDots({
    total,
    current,
    answered,
}: {
    total: number;
    current: number;
    answered: Set<number>;
}) {
    if (total <= 1) return null;
    const dots = [];
    for (let i = 0; i < total; i++) {
        dots.push(
            <span
                key={`dot-${i}-of-${total}`}
                className={cn(
                    "size-1.5 rounded-full transition-colors",
                    i === current
                        ? "bg-foreground"
                        : answered.has(i)
                          ? "bg-foreground/40"
                          : "bg-muted-foreground/25",
                )}
                aria-hidden="true"
            />,
        );
    }
    return (
        <span className="flex items-center gap-1" aria-hidden="true">
            {dots}
        </span>
    );
}

// ============================================================================
// Main component: question flow (replaces chat input entirely)
// ============================================================================

export const ChatQuestionFlow = memo(function ChatQuestionFlow({
    questions,
    onReply,
    onReject,
    disabled = false,
    isFromSubAgent = false,
}: ChatQuestionFlowProps) {
    // 当前处理的问题请求（队列中的第一个）
    const currentRequest = questions[0];
    if (!currentRequest) return null;

    return (
        <QuestionRequestStepper
            key={currentRequest.id}
            request={currentRequest}
            totalRequests={questions.length}
            onReply={onReply}
            onReject={onReject}
            disabled={disabled}
            isFromSubAgent={isFromSubAgent}
        />
    );
});

// ============================================================================
// Inner component: handles stepping through QuestionInfos in one request
// ============================================================================

interface QuestionRequestStepperProps {
    request: QuestionRequest;
    totalRequests: number;
    onReply: (requestId: string, answers: QuestionAnswer[]) => Promise<void>;
    onReject: (requestId: string) => Promise<void>;
    disabled: boolean;
    isFromSubAgent?: boolean;
}

const QuestionRequestStepper = memo(function QuestionRequestStepper({
    request,
    totalRequests,
    onReply,
    onReject,
    disabled,
    isFromSubAgent = false,
}: QuestionRequestStepperProps) {
    const questions = request.questions;
    const totalSteps = questions.length;

    const [currentStep, setCurrentStep] = useState(0);
    const [selections, setSelections] = useState<Map<number, Set<string>>>(() => new Map());
    const [customTexts, setCustomTexts] = useState<Map<number, string>>(() => new Map());
    const [submitting, setSubmitting] = useState(false);
    const cardRef = useRef<HTMLElement>(null);

    const currentQuestion = questions[currentStep];
    const isLastStep = currentStep === totalSteps - 1;
    const currentAnswered = isQuestionAnswered(currentStep, selections, customTexts);

    // 跟踪哪些步骤已回答
    const answeredSteps = new Set<number>();
    for (let i = 0; i < totalSteps; i++) {
        if (isQuestionAnswered(i, selections, customTexts)) {
            answeredSteps.add(i);
        }
    }

    // --- 切换选项 ---
    const handleToggle = useCallback(
        (questionIndex: number, label: string) => {
            setSelections((prev) => {
                const next = new Map(prev);
                const current = new Set(next.get(questionIndex) ?? []);
                const info = questions[questionIndex];
                const isMultiple = info?.multiple === true;

                if (current.has(label)) {
                    current.delete(label);
                } else {
                    if (!isMultiple) {
                        current.clear();
                    }
                    current.add(label);
                }

                next.set(questionIndex, current);
                return next;
            });
        },
        [questions],
    );

    // --- 自定义文本变更 ---
    const handleCustomChange = useCallback((questionIndex: number, value: string) => {
        setCustomTexts((prev) => {
            const next = new Map(prev);
            next.set(questionIndex, value);
            return next;
        });
    }, []);

    // --- 下一步 ---
    const handleNext = useCallback(() => {
        if (!currentAnswered || disabled || submitting) return;
        if (!isLastStep) {
            setCurrentStep((s) => s + 1);
        }
    }, [currentAnswered, disabled, submitting, isLastStep]);

    // --- 提交所有答案 ---
    const handleSubmit = useCallback(async () => {
        if (disabled || submitting) return;
        if (isLastStep && !currentAnswered) return;
        setSubmitting(true);
        try {
            const answers = buildAnswers(questions, selections, customTexts);
            await onReply(request.id, answers);
        } finally {
            setSubmitting(false);
        }
    }, [disabled, submitting, isLastStep, currentAnswered, questions, selections, customTexts, onReply, request.id]);

    // 组合处理：下一步或提交
    const handleAdvance = useCallback(() => {
        if (isLastStep) {
            handleSubmit();
        } else {
            handleNext();
        }
    }, [isLastStep, handleSubmit, handleNext]);

    // --- 跳过整个请求 ---
    const handleSkip = useCallback(async () => {
        if (disabled || submitting) return;
        setSubmitting(true);
        try {
            await onReject(request.id);
        } finally {
            setSubmitting(false);
        }
    }, [disabled, submitting, onReject, request.id]);

    // --- 返回上一步 ---
    const handleBack = useCallback(() => {
        if (currentStep > 0) setCurrentStep((s) => s - 1);
    }, [currentStep]);

    // --- 键盘快捷键 ---
    useEffect(() => {
        function handleKeyDown(e: KeyboardEvent) {
            // 允许从自定义输入框按 Enter 继续
            if (e.target instanceof HTMLInputElement && e.target.id?.startsWith("question-custom-")) {
                return; // 由 onSubmitCustom 处理
            }

            if (e.key === "Enter" && !e.shiftKey && currentAnswered) {
                e.preventDefault();
                handleAdvance();
            } else if (e.key === "Escape") {
                e.preventDefault();
                handleSkip();
            }
        }

        document.addEventListener("keydown", handleKeyDown);
        return () => document.removeEventListener("keydown", handleKeyDown);
    }, [currentAnswered, handleAdvance, handleSkip]);

    // --- 自动聚焦 ---
    useEffect(() => {
        const timer = requestAnimationFrame(() => {
            const customInput = document.getElementById(
                `question-custom-${currentStep}`,
            ) as HTMLInputElement | null;
            if (customInput) {
                customInput.focus();
            } else {
                cardRef.current?.focus();
            }
        });
        return () => cancelAnimationFrame(timer);
    }, [currentStep]);

    if (!currentQuestion) return null;

    return (
        <section
            ref={cardRef}
            tabIndex={-1}
            aria-label="Agent question"
            className="animate-in fade-in slide-in-from-bottom-2 rounded-xl border border-border bg-card outline-none duration-300"
        >
            {/* Sub-agent indicator */}
            {isFromSubAgent && (
                <div className="flex items-center gap-1 px-3 pt-2 text-[11px] text-muted-foreground/70">
                    <Zap className="size-3 shrink-0" aria-hidden="true" />
                    <span>Sub-agent asking a question</span>
                </div>
            )}
            {/* Header */}
            <div className="flex items-center gap-2 px-3 py-2 text-sm">
                <MessageCircleQuestion
                    className="size-4 shrink-0 text-muted-foreground"
                    aria-hidden="true"
                />
                <span className="flex-1 text-foreground">{currentQuestion.question}</span>
                {totalRequests > 1 && (
                    <span className="shrink-0 text-[11px] text-muted-foreground">
                        +{totalRequests - 1} more
                    </span>
                )}
            </div>

            {/* Question content */}
            <div className="border-t border-border">
                <QuestionSection
                    info={currentQuestion}
                    index={currentStep}
                    selected={selections.get(currentStep) ?? new Set()}
                    customText={customTexts.get(currentStep) ?? ""}
                    onToggle={handleToggle}
                    onCustomChange={handleCustomChange}
                    onSubmitCustom={currentAnswered ? handleAdvance : undefined}
                    disabled={disabled || submitting}
                />
            </div>

            {/* Footer with navigation */}
            <div className="flex items-center gap-2 border-t border-border px-3 py-2">
                {/* Left side: back + step dots */}
                <div className="flex flex-1 items-center gap-2">
                    {currentStep > 0 && (
                        <button
                            type="button"
                            onClick={handleBack}
                            disabled={disabled || submitting}
                            className="text-xs text-muted-foreground transition-colors hover:text-foreground disabled:cursor-not-allowed disabled:opacity-50"
                        >
                            返回
                        </button>
                    )}
                    <StepDots total={totalSteps} current={currentStep} answered={answeredSteps} />
                </div>

                {/* Right side: skip + action button */}
                <button
                    type="button"
                    onClick={handleSkip}
                    disabled={disabled || submitting}
                    className="flex items-center gap-1 text-xs text-muted-foreground transition-colors hover:text-foreground disabled:cursor-not-allowed disabled:opacity-50"
                    aria-label="Skip question"
                >
                    <SkipForward className="size-3" aria-hidden="true" />
                    跳过
                </button>
                {isLastStep ? (
                    <button
                        type="button"
                        onClick={handleSubmit}
                        disabled={!currentAnswered || disabled || submitting}
                        className={cn(
                            "flex items-center gap-1 px-3 py-1.5 rounded-md text-xs font-medium",
                            "bg-primary text-primary-foreground",
                            "hover:bg-primary/90",
                            "disabled:opacity-50 disabled:cursor-not-allowed",
                            "transition-colors",
                        )}
                        aria-label="Send answer"
                    >
                        {submitting ? (
                            <Loader2 className="size-3 animate-spin" aria-hidden="true" />
                        ) : (
                            <Send className="size-3" aria-hidden="true" />
                        )}
                        发送
                    </button>
                ) : (
                    <button
                        type="button"
                        onClick={handleNext}
                        disabled={!currentAnswered || disabled || submitting}
                        className={cn(
                            "flex items-center gap-1 px-3 py-1.5 rounded-md text-xs font-medium",
                            "bg-secondary text-secondary-foreground",
                            "hover:bg-secondary/80",
                            "disabled:opacity-50 disabled:cursor-not-allowed",
                            "transition-colors",
                        )}
                        aria-label="Next question"
                    >
                        下一步
                        <ArrowRight className="size-3" aria-hidden="true" />
                    </button>
                )}
            </div>
        </section>
    );
});

// ============================================================================
// Legacy export for backward compatibility
// ============================================================================

export const ChatQuestion = ChatQuestionFlow;

export default ChatQuestionFlow;
