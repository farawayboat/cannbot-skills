import { ModelDescription, Tool } from "core";
import { getSystemPrompt } from "core/util/prompt";

export const NO_TOOL_WARNING =
  "\n\nTHE USER HAS NOT PROVIDED ANY TOOLS, DO NOT ATTEMPT TO USE ANY TOOLS. STOP AND LET THE USER KNOW THAT THERE ARE NO TOOLS AVAILABLE. The user can provide tools by enabling them in the Tool Policies section of the notch (wrench icon)";

export function getBaseSystemMessage(
  messageMode: string,
  model: ModelDescription,
  activeTools?: Tool[],
): string {
  let baseMessage: string;

  // Use the detailed system prompts from prompt.ts
  if (messageMode === "agent") {
    baseMessage = model.baseAgentSystemMessage ?? getSystemPrompt('agent');
  } else if (messageMode === "plan") {
    baseMessage = model.basePlanSystemMessage ?? getSystemPrompt('plan');
  } else {
    baseMessage = model.baseChatSystemMessage ?? getSystemPrompt('chat');
  }

  // Add no-tools warning for agent/plan modes when no tools are available
  if (messageMode !== "chat" && (!activeTools || activeTools.length === 0)) {
    baseMessage += NO_TOOL_WARNING;
  }

  return baseMessage;
}