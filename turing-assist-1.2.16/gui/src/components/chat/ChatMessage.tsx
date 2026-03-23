import React, { memo } from "react";
import styled from "styled-components";
import { defaultBorderRadius, lightGray } from "..";
import { MessageContent } from "./MessageContent";
import { MessageHeader, MessageRole } from "./MessageHeader";

const MessageContainer = styled.div<{ role: MessageRole }>`
  display: flex;
  flex-direction: column;
  gap: 8px;
  padding: 12px 16px;
  border-radius: ${defaultBorderRadius};
  max-width: 90%;
  background-color: ${(props) =>
    props.role === "user"
      ? "rgba(0, 0, 0, 0.3)"
      : "rgba(0, 0, 0, 0.2)"};
  border: 1px solid ${(props) =>
    props.role === "user"
      ? "rgba(255, 255, 255, 0.1)"
      : "rgba(255, 255, 255, 0.08)"};
  margin-left: ${(props) => (props.role === "user" ? "auto" : "0")};
  margin-right: ${(props) => (props.role === "user" ? "0" : "auto")};
  transition: all 0.2s ease;

  &:hover {
    border-color: ${(props) =>
      props.role === "user"
        ? "rgba(255, 255, 255, 0.15)"
        : "rgba(255, 255, 255, 0.12)"};
  }
`;

interface ChatMessageProps {
  role: MessageRole;
  label: string;
  content: string | any;
  timestamp?: number;
  showTimestamp?: boolean;
  className?: string;
}

const MessageFooter = styled.div`
  display: flex;
  align-items: center;
  gap: 8px;
  padding-top: 8px;
  border-top: 1px solid rgba(255, 255, 255, 0.05);
`;

const Timestamp = styled.span`
  font-size: 10px;
  color: ${lightGray};
`;

export const ChatMessage: React.FC<ChatMessageProps> = memo(
  ({ role, label, content, timestamp, showTimestamp = false, className = "" }) => {
    const formatTimestamp = (ts?: number) => {
      if (!ts) return "";
      return new Date(ts).toLocaleTimeString("zh-CN", {
        hour: "2-digit",
        minute: "2-digit",
      });
    };

    return (
      <MessageContainer role={role} className={`chat-message ${className}`}>
        <MessageHeader
          role={role}
          label={label}
          timestamp={timestamp}
          showTimestamp={showTimestamp}
        />
        <MessageContent content={content} />
        {timestamp && (
          <MessageFooter>
            <Timestamp>{formatTimestamp(timestamp)}</Timestamp>
          </MessageFooter>
        )}
      </MessageContainer>
    );
  }
);

ChatMessage.displayName = "ChatMessage";

export default ChatMessage;