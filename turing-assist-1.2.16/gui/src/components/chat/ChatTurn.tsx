import { JSONContent } from "@tiptap/react";
import { InputModifiers } from "core";
import { isOnPremSession } from "core/control-plane/AuthTypes";
import React, { memo, useCallback } from "react";
import styled from "styled-components";
import { useAuth } from "../../context/Auth";
import { AssistantMessage } from "./AssistantMessage";
import { ChatMessage } from "./ChatMessage";

const TurnContainer = styled.div`
  display: flex;
  flex-direction: column;
  gap: 16px;
  padding: 8px 0;
  border-bottom: 1px solid rgba(255, 255, 255, 0.05);

  &:last-child {
    border-bottom: none;
  }
`;

interface ChatTurnProps {
  item: any;
  index: number;
  isLast: boolean;
  userLabel?: string;
  assistantLabel?: string;
  onResend?: (editorState: JSONContent, modifiers: InputModifiers) => void;
  mode?: string;
}

export const ChatTurn: React.FC<ChatTurnProps> = memo(
  ({ item, index, isLast, userLabel, assistantLabel = "CANNBot AI", onResend, mode }) => {
    const isUser = item.message?.role === "user";
    const isAssistant = item.message?.role === "assistant";
    const { session } = useAuth();
    
    const displayUserLabel = userLabel || (session && !isOnPremSession(session) ? session.account?.label : undefined) || "你";

    const handleResend = useCallback(() => {
      if (onResend && item.editorState) {
        onResend(item.editorState, { useCodebase: false, noContext: false });
      }
    }, [onResend, item.editorState]);

    return (
      <TurnContainer className="chat-turn">
        {isUser && (
          <ChatMessage
            role="user"
            label={displayUserLabel}
            content={item.message.content}
            timestamp={item.message.timestamp}
            showTimestamp={false}
          />
        )}

        {isAssistant && (
          <AssistantMessage
            item={item}
            index={index}
            isLast={isLast}
            userLabel={assistantLabel}
            mode={mode}
          />
        )}
      </TurnContainer>
    );
  }
);

ChatTurn.displayName = "ChatTurn";

export default ChatTurn;