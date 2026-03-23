import { ChatBubbleLeftRightIcon, CommandLineIcon, SparklesIcon, UserIcon } from "@heroicons/react/24/outline";
import React from "react";
import { lightGray, vscForeground } from "..";

export type MessageRole = "user" | "assistant" | "system";

interface MessageHeaderProps {
  role: MessageRole;
  label: string;
  timestamp?: number;
  showTimestamp?: boolean;
  mode?: string;
  model?: string;
}

export const MessageHeader: React.FC<MessageHeaderProps> = ({
  role,
  label,
  timestamp,
  showTimestamp = false,
  mode,
  model,
}) => {
  const isUser = role === "user";
  const isSystem = role === "system";

  const formatTimestamp = (ts: number): string => {
    const date = new Date(ts);
    const now = new Date();
    const diff = now.getTime() - date.getTime();

    if (diff < 60000) {
      return "刚刚";
    }
    if (diff < 3600000) {
      return `${Math.floor(diff / 60000)} 分钟前`;
    }
    if (date.toDateString() === now.toDateString()) {
      return date.toLocaleTimeString("zh-CN", { hour: "2-digit", minute: "2-digit" });
    }
    return date.toLocaleDateString("zh-CN", { month: "short", day: "numeric" });
  };

  const getModeIcon = () => {
    switch (mode) {
      case "agent":
        return <CommandLineIcon className="w-3 h-3" />;
      case "chat":
        return <ChatBubbleLeftRightIcon className="w-3 h-3" />;
      case "plan":
        return <CommandLineIcon className="w-3 h-3" />;
      default:
        return null;
    }
  };

  const getModeLabel = () => {
    switch (mode) {
      case "agent":
        return "Agent";
      case "chat":
        return "Chat";
      case "plan":
        return "Plan";
      default:
        return "";
    }
  };

  return (
    <div className="flex items-center gap-2 mb-2">
      <div
        className={`flex items-center justify-center w-6 h-6 rounded-lg ${
          isUser
            ? "bg-blue-500/20 text-blue-400"
            : isSystem
            ? "bg-yellow-500/20 text-yellow-400"
            : "bg-purple-500/20 text-purple-400"
        }`}
      >
        {isUser ? (
          <UserIcon className="w-3.5 h-3.5" />
        ) : (
          <SparklesIcon className="w-3.5 h-3.5" />
        )}
      </div>

      <span className="text-sm font-medium" style={{ color: vscForeground }}>
        {label}
      </span>

      {mode && !isUser && (
        <span className="flex items-center gap-1 px-1.5 py-0.5 rounded text-[10px] font-medium bg-blue-500/10 text-blue-400">
          {getModeIcon()}
          {getModeLabel()}
        </span>
      )}

      {model && !isUser && (
        <span className="flex items-center gap-1 px-1.5 py-0.5 rounded text-[10px] font-medium bg-green-500/10 text-green-400">
          <CommandLineIcon className="w-3 h-3" />
          {model}
        </span>
      )}

      {showTimestamp && timestamp && !isUser && (
        <span className="text-xs" style={{ color: lightGray }}>
          {formatTimestamp(timestamp)}
        </span>
      )}
    </div>
  );
};

export default MessageHeader;