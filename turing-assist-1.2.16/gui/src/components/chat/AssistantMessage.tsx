import React, { memo } from "react";
import styled from "styled-components";
import { defaultBorderRadius, lightGray } from "..";
import { useAppSelector } from "../../redux/hooks";
import { selectSelectedChatModel } from "../../redux/slices/configSlice";
import StepContainer from "../StepContainer";
import { MessageHeader } from "./MessageHeader";

const AssistantContainer = styled.div`
  display: flex;
  flex-direction: column;
  gap: 8px;
  padding: 12px 16px;
  border-radius: ${defaultBorderRadius};
  max-width: 90%;
  background-color: rgba(0, 0, 0, 0.2);
  border: 1px solid rgba(255, 255, 255, 0.08);
  transition: all 0.2s ease;

  &:hover {
    background-color: rgba(0, 0, 0, 0.25);
    border-color: rgba(255, 255, 255, 0.12);
  }
`;

const AssistantFooter = styled.div`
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

interface AssistantMessageProps {
  item: any;
  index: number;
  isLast: boolean;
  userLabel?: string;
  mode?: string;
}

export const AssistantMessage: React.FC<AssistantMessageProps> = memo(
  ({ item, index, isLast, userLabel = "CANNBot AI", mode }) => {
    const timestamp = item.message?.timestamp;
    const selectedModel = useAppSelector(selectSelectedChatModel);
    const modelTitle = selectedModel?.title || selectedModel?.model || "";

    return (
      <AssistantContainer className="assistant-message">
        <MessageHeader
          role="assistant"
          label={userLabel}
          timestamp={timestamp}
          showTimestamp={true}
          mode={mode}
          model={modelTitle}
        />
        
        <StepContainer
          index={index}
          isLast={isLast}
          item={item}
        />

        {timestamp && (
          <AssistantFooter>
            <Timestamp>
              {new Date(timestamp).toLocaleTimeString("zh-CN", {
                hour: "2-digit",
                minute: "2-digit",
              })}
            </Timestamp>
          </AssistantFooter>
        )}
      </AssistantContainer>
    );
  }
);

AssistantMessage.displayName = "AssistantMessage";

export default AssistantMessage;