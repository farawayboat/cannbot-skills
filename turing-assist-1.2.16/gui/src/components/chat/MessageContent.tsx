import type { MessageContent as CoreMessageContent } from "core";
import { renderChatMessage } from "core/util/messageContent";
import React from "react";
import { vscForeground } from "..";

interface MessageContentProps {
  content: CoreMessageContent;
  className?: string;
}

export const MessageContent: React.FC<MessageContentProps> = ({
  content,
  className = "",
}) => {
  const renderedContent = renderChatMessage({
    role: "user",
    content: content,
  } as any);

  return (
    <div
      className={`message-content prose prose-invert max-w-none ${className}`}
      style={{ color: vscForeground }}
      dangerouslySetInnerHTML={{ __html: renderedContent }}
    />
  );
};

export default MessageContent;