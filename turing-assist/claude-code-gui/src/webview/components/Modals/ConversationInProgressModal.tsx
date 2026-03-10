import React from "react";
import { Modal } from "./Modal";

export interface ConversationInProgressModalProps {
    isOpen: boolean;
    onClose: () => void;
    actionType: "new_chat" | "open_history";
}

export const ConversationInProgressModal: React.FC<ConversationInProgressModalProps> = ({
    isOpen,
    onClose,
    actionType,
}) => {
    const getActionText = (): string => {
        return actionType === "new_chat" ? "start a new chat" : "open chat history";
    };

    return (
        <Modal
            isOpen={isOpen}
            onClose={onClose}
            title="Active Conversation"
            width="md"
            closeOnBackdrop={false}
            className="border-l-4 border-l-[var(--vscode-editorWarning-foreground)]"
        >
            <div className="space-y-4">
                <div className="flex items-start gap-3 p-3 rounded-md bg-[var(--vscode-inputValidation-warningBackground)] border border-[var(--vscode-inputValidation-warningBorder)]">
                    <svg
                        xmlns="http://www.w3.org/2000/svg"
                        width="20"
                        height="20"
                        viewBox="0 0 24 24"
                        fill="none"
                        stroke="var(--vscode-editorWarning-foreground)"
                        strokeWidth="2"
                        strokeLinecap="round"
                        strokeLinejoin="round"
                        className="flex-shrink-0 mt-0.5"
                    >
                        <path d="M10.29 3.86L1.82 18a2 2 0 0 0 1.71 3h16.94a2 2 0 0 0 1.71-3L13.71 3.86a2 2 0 0 0-3.42 0z" />
                        <line x1="12" y1="9" x2="12" y2="13" />
                        <line x1="12" y1="17" x2="12.01" y2="17" />
                    </svg>
                    <div className="text-sm">
                        <p className="font-medium text-[var(--vscode-editorWarning-foreground)]">
                            Active Conversation in Progress
                        </p>
                        <p className="mt-2 text-[var(--vscode-descriptionForeground)]">
                            You have an active conversation in progress. Please terminate the
                            current conversation before you can {getActionText()}.
                        </p>
                        <p className="mt-2 text-[var(--vscode-descriptionForeground)]">
                            <strong>How to terminate:</strong> Wait for the current conversation
                            to complete, or use the stop button if available.
                        </p>
                    </div>
                </div>

                <div className="flex items-center justify-end pt-2">
                    <button onClick={onClose} className="btn flex-1">
                        I Understand
                    </button>
                </div>
            </div>
        </Modal>
    );
};

export default ConversationInProgressModal;
