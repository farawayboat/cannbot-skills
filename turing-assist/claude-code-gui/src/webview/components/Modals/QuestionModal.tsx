import React, { useState, useCallback } from "react";
import { Modal } from "./Modal";

export interface QuestionOption {
    label: string;
    description?: string;
}

export interface Question {
    header: string;
    question: string;
    options: QuestionOption[];
    multiSelect?: boolean;
}

export interface QuestionModalProps {
    isOpen: boolean;
    onClose: () => void;
    questions: Question[];
    requestId: string;
    onSubmit: (requestId: string, selectedOptions: string[]) => void;
    onDeny: (requestId: string) => void;
}

export const QuestionModal: React.FC<QuestionModalProps> = ({
    isOpen,
    onClose,
    questions,
    requestId,
    onSubmit,
    onDeny,
}) => {
    // Track selected options for each question
    const [selectedOptions, setSelectedOptions] = useState<Record<number, Set<string>>>(() => {
        const initial: Record<number, Set<string>> = {};
        questions.forEach((_, index) => {
            initial[index] = new Set<string>();
        });
        return initial;
    });

    const handleOptionToggle = useCallback(
        (questionIndex: number, optionLabel: string, multiSelect: boolean) => {
            setSelectedOptions((prev) => {
                const newSelected = { ...prev };
                const questionSelected = new Set(prev[questionIndex]);

                if (multiSelect) {
                    // Toggle option for multi-select
                    if (questionSelected.has(optionLabel)) {
                        questionSelected.delete(optionLabel);
                    } else {
                        questionSelected.add(optionLabel);
                    }
                } else {
                    // Single select - clear others and set this one
                    questionSelected.clear();
                    questionSelected.add(optionLabel);
                }

                newSelected[questionIndex] = questionSelected;
                return newSelected;
            });
        },
        [],
    );

    const handleSubmit = useCallback(() => {
        const selectedValues = Object.values(selectedOptions)
            .map((set) => Array.from(set))
            .flat();

        if (selectedValues.length > 0) {
            onSubmit(requestId, selectedValues);
            onClose();
        }
    }, [selectedOptions, requestId, onSubmit, onClose]);

    const handleClose = useCallback(() => {
        setSelectedOptions(() => {
            const initial: Record<number, Set<string>> = {};
            questions.forEach((_, index) => {
                initial[index] = new Set<string>();
            });
            return initial;
        });
        onClose();
    }, [questions, onClose]);

    const handleDeny = useCallback(() => {
        onDeny(requestId);
        onClose();
    }, [requestId, onDeny, onClose]);

    // Check if all questions have at least one option selected
    const isSubmitDisabled = Object.values(selectedOptions).every((set) => set.size === 0);

    if (!questions || questions.length === 0) return null;

    return (
        <Modal
            isOpen={isOpen}
            onClose={handleClose}
            title="Question"
            width="md"
            closeOnBackdrop={false}
            className="border-l-4 border-l-[var(--vscode-progressBar-background)]"
        >
            <div className="space-y-4">
                {questions.map((question, questionIndex) => (
                    <div
                        key={questionIndex}
                        className="space-y-3"
                    >
                        {/* Question Header */}
                        {question.header && (
                            <p className="font-medium text-[var(--vscode-foreground)]">
                                {question.header}
                            </p>
                        )}

                        {/* Question Text */}
                        {question.question && (
                            <p className="text-sm text-[var(--vscode-descriptionForeground)]">
                                {question.question}
                            </p>
                        )}

                        {/* Options */}
                        <div className="space-y-1.5">
                            {question.options.map((option, optionIndex) => {
                                const isSelected = selectedOptions[questionIndex]?.has(option.label);
                                const isMultiSelect = question.multiSelect ?? false;

                                return (
                                    <button
                                        key={optionIndex}
                                        onClick={() =>
                                            handleOptionToggle(
                                                questionIndex,
                                                option.label,
                                                isMultiSelect,
                                            )
                                        }
                                        className={`w-full text-left px-3 py-2.5 rounded-lg transition-all duration-200 ${
                                            isSelected
                                                ? "bg-white/[0.08] text-white"
                                                : "bg-transparent hover:bg-white/[0.03] text-white/70"
                                        }`}
                                    >
                                        <div className="flex items-start gap-3">
                                            {/* Checkbox/Radio indicator */}
                                            <div className="flex-shrink-0 mt-0.5">
                                                {isMultiSelect ? (
                                                    <div
                                                        className={`w-4 h-4 rounded border flex items-center justify-center transition-colors ${
                                                            isSelected
                                                                ? "bg-orange-500 border-orange-500"
                                                                : "border-white/30"
                                                        }`}
                                                    >
                                                        {isSelected && (
                                                            <svg
                                                                xmlns="http://www.w3.org/2000/svg"
                                                                width="12"
                                                                height="12"
                                                                viewBox="0 0 24 24"
                                                                fill="none"
                                                                stroke="white"
                                                                strokeWidth="3"
                                                                strokeLinecap="round"
                                                                strokeLinejoin="round"
                                                            >
                                                                <polyline points="20 6 9 17 4 12" />
                                                            </svg>
                                                        )}
                                                    </div>
                                                ) : (
                                                    <div
                                                        className={`w-4 h-4 rounded-full border flex items-center justify-center transition-colors ${
                                                            isSelected
                                                                ? "border-orange-500"
                                                                : "border-white/30"
                                                        }`}
                                                    >
                                                        {isSelected && (
                                                            <div className="w-2 h-2 rounded-full bg-orange-500" />
                                                        )}
                                                    </div>
                                                )}
                                            </div>

                                            {/* Option content */}
                                            <div className="flex-1">
                                                <p className={`font-medium ${isSelected ? "text-white" : "text-white/80"}`}>
                                                    {option.label}
                                                </p>
                                                {option.description && (
                                                    <p className={`text-xs mt-0.5 ${isSelected ? "text-white/60" : "text-white/40"}`}>
                                                        {option.description}
                                                    </p>
                                                )}
                                            </div>
                                        </div>
                                    </button>
                                );
                            })}
                        </div>

                        {/* Multi-select hint */}
                        {question.multiSelect && (
                            <p className="text-xs text-white/40">
                                Select one or more options
                            </p>
                        )}
                    </div>
                ))}

                {/* Actions */}
                <div className="flex items-center gap-2 pt-2">
                    <button
                        onClick={handleSubmit}
                        disabled={isSubmitDisabled}
                        className="flex-1 px-3 py-2 text-sm font-medium rounded-lg bg-orange-500/80 hover:bg-orange-500 text-white transition-all disabled:opacity-50 disabled:cursor-not-allowed"
                    >
                        Submit
                    </button>

                    <button
                        onClick={handleDeny}
                        className="flex-1 px-3 py-2 text-sm font-medium rounded-lg bg-white/[0.05] hover:bg-white/[0.08] text-white/70 hover:text-white transition-all"
                    >
                        Cancel
                    </button>
                </div>
            </div>
        </Modal>
    );
};

export default QuestionModal;
