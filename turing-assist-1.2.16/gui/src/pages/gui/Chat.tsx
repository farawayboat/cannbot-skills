import { ChatBubbleOvalLeftIcon } from "@heroicons/react/24/outline";
import { Editor, JSONContent } from "@tiptap/react";
import { ChatHistoryItem, InputModifiers } from "core";
import { DEFAULT_QUOTA } from "core/config/default";
import { getCachedObsConfig, getServerConfigJson } from "core/config/getServerConfigJson";
import { renderChatMessage } from "core/util/messageContent";
import {
  useCallback,
  useContext,
  useEffect,
  useMemo,
  useRef,
  useState,
} from "react";
import { ErrorBoundary } from "react-error-boundary";
import { useTranslation } from "react-i18next";
import styled from "styled-components";
import { Button, lightGray } from "../../components";
import { useFindWidget } from "../../components/find/FindWidget";
import TimelineItem from "../../components/gui/TimelineItem";
import ThinkingBlockPeek from "../../components/mainInput/belowMainInput/ThinkingBlockPeek";
import ContinueInputBox from "../../components/mainInput/ContinueInputBox";
import StepContainer from "../../components/StepContainer";
import { TabBar } from "../../components/TabBar/TabBar";
import { IdeMessengerContext } from "../../context/IdeMessenger";
import { useWebviewListener } from "../../hooks/useWebviewListener";
import { useAppDispatch, useAppSelector } from "../../redux/hooks";
import {
  selectDoneApplyStates,
  selectPendingToolCalls,
} from "../../redux/selectors/selectToolCalls";
import { selectCurrentOrg } from "../../redux/slices/profilesSlice";
import {
  cancelToolCall,
  ChatHistoryItemWithMessageId,
  newSession,
  setMainEditorContentTrigger,
  updateToolCallOutput
} from "../../redux/slices/sessionSlice";
import { setDialogMessage, setShowDialog } from "../../redux/slices/uiSlice";
import { streamEditThunk } from "../../redux/thunks/edit";
import { streamResponseThunk } from "../../redux/thunks/streamResponse";
import { isJetBrains, isMetaEquivalentKeyPressed } from "../../util";
import { ToolCallDiv } from "./ToolCallDiv";

import { useStore } from "react-redux";
import { useNavigate } from "react-router-dom";
import { BackgroundModeView } from "../../components/BackgroundMode/BackgroundModeView";
import FeedbackDialog from "../../components/dialogs/FeedbackDialog";
import { loadSkills } from "../../redux/thunks/skillsThunks";

import { FatalErrorIndicator } from "../../components/config/FatalErrorNotice";
import { SkillPickerDialog } from "../../components/dialogs/SkillPickerDialog";
import InlineErrorMessage from "../../components/mainInput/InlineErrorMessage";
import { resolveEditorContent } from "../../components/mainInput/TipTapEditor/utils/resolveEditorContent";
import { RootState } from "../../redux/store";
import { cancelStream } from "../../redux/thunks/cancelStream";
import { getLocalStorage, setLocalStorage } from "../../util/localStorage";
import { EmptyChatBody } from "./EmptyChatBody";
import { ExploreDialogWatcher } from "./ExploreDialogWatcher";
import { useAutoScroll } from "./useAutoScroll";

// Helper function to find the index of the latest conversation summary
function findLatestSummaryIndex(history: ChatHistoryItem[]): number {
  for (let i = history.length - 1; i >= 0; i--) {
    if (history[i].conversationSummary) {
      return i;
    }
  }
  return -1; // No summary found
}

const StepsDiv = styled.div`
  position: relative;
  background-color: var(--cannassist-background, var(--vscode-editor-background));
  min-height: 0;
  flex: 1;
  display: flex;
  flex-direction: column;
  overflow-x: hidden;

  & > * {
    position: relative;
    flex-shrink: 0;
  }

  .thread-message {
    margin: 0 0 0 1px;
  }

  .login-container {
    flex: 1;
    display: flex;
    align-items: center;
    justify-content: center;
    min-height: 0;
  }
`;

export const MAIN_EDITOR_INPUT_ID = "main-editor-input";

function fallbackRender({ error, resetErrorBoundary }: any) {
  // Call resetErrorBoundary() to reset the error boundary and retry the render.

  return (
    <div
      role="alert"
      className="px-2"
      style={{ backgroundColor: "var(--vscode-editor-background, var(--vscode-panel-background, #ffffff))" }}
    >
      <p>Something went wrong:</p>
      <pre style={{ color: "red" }}>{error.message}</pre>
      <pre style={{ color: lightGray }}>{error.stack}</pre>

      <div className="text-center">
        <Button onClick={resetErrorBoundary}>Restart</Button>
      </div>
    </div>
  );
}

export function Chat() {
  const { t } = useTranslation();
  const dispatch = useAppDispatch();
  const ideMessenger = useContext(IdeMessengerContext);
  const reduxStore = useStore<RootState>();
  const showSessionTabs = useAppSelector(
    (store) => store.config.config.ui?.showSessionTabs,
  );
  const isStreaming = useAppSelector((state) => state.session.isStreaming);
  const [stepsOpen] = useState<(boolean | undefined)[]>([]);
  const [isCreatingAgent, setIsCreatingAgent] = useState(false);
  const [skillsDialogOpen, setSkillsDialogOpen] = useState(false);
  const mainTextInputRef = useRef<HTMLInputElement>(null);
  const stepsDivRef = useRef<HTMLDivElement>(null);
  const tabsRef = useRef<HTMLDivElement>(null);
  const history = useAppSelector((state) => state.session.history);
  const showChatScrollbar = useAppSelector(
    (state) => state.config.config.ui?.showChatScrollbar,
  );
  const codeToEdit = useAppSelector((state) => state.editModeState.codeToEdit);
  const isInEdit = useAppSelector((store) => store.session.isInEdit);

  const lastSessionId = useAppSelector((state) => state.session.lastSessionId);
  const navigate = useNavigate();
  const allSessionMetadata = useAppSelector(
    (state) => state.session.allSessionMetadata,
  );
  const hasDismissedExploreDialog = useAppSelector(
    (state) => state.ui.hasDismissedExploreDialog,
  );
  const mode = useAppSelector((state) => state.session.mode);
  const currentOrg = useAppSelector(selectCurrentOrg);
  const skillsState = useAppSelector((state) => state.skills);
  const jetbrains = useMemo(() => {
    return isJetBrains();
  }, []);

  useAutoScroll(stepsDivRef, history);

  // Load skills on component mount
  useEffect(() => {
    console.log("[Chat] Component mounted, loading skills");
    dispatch(loadSkills());
  }, [dispatch]);

  // 加载OBS配置并保存quota到localStorage
  useEffect(() => {
    const loadQuota = async () => {
      try {
        await getServerConfigJson();
        const cached = getCachedObsConfig();
        if (cached?.quota) {
          localStorage.setItem("daily_quota", String(cached.quota));
          console.log("[Chat] quota已保存到localStorage:", cached.quota);
        }
      } catch (error) {
        console.error("[Chat] 加载quota失败:", error);
      }
    };
    loadQuota();
  }, []);

  useEffect(() => {
    // Cmd + Backspace to delete current step
    const listener = (e: KeyboardEvent) => {
      if (
        e.key === "Backspace" &&
        (jetbrains ? e.altKey : isMetaEquivalentKeyPressed(e)) &&
        !e.shiftKey
      ) {
        void dispatch(cancelStream());
      }
    };
    window.addEventListener("keydown", listener);

    return () => {
      window.removeEventListener("keydown", listener);
    };
  }, [isStreaming, jetbrains, isInEdit]);

  const { widget, highlights } = useFindWidget(
    stepsDivRef,
    tabsRef,
    isStreaming,
  );

  const sendInput = useCallback(
    async (
      editorState: JSONContent,
      modifiers: InputModifiers,
      index?: number,
      editorToClearOnSend?: Editor,
    ) => {
      // 检查localStorage中的userInfo是否有效
      const userInfo = localStorage.getItem("userInfo");
      
      if (userInfo === "undefined") {
        console.log("[Chat] User not logged in, redirecting to login page");
        navigate("/login", { replace: true });
        return;
      }
      
      // 已登录，继续发送消息
      console.log("[Chat] User is logged in, continuing with message send");
      
      const stateSnapshot = reduxStore.getState();

      const latestPendingToolCalls = selectPendingToolCalls(stateSnapshot);
      const latestPendingApplyStates = selectDoneApplyStates(stateSnapshot);
      const isCurrentlyInEdit = stateSnapshot.session.isInEdit;
      const codeToEditSnapshot = stateSnapshot.editModeState.codeToEdit;
      const selectedModelByRole =
        stateSnapshot.config.config.selectedModelByRole;
      const currentMode = stateSnapshot.session.mode;

      const model = isCurrentlyInEdit
        ? (selectedModelByRole.edit ?? selectedModelByRole.chat)
        : selectedModelByRole.chat;

      if (!model) {
        return;
      }

      const isPersonalModel = !model.isBuiltIn;
      console.log("[Chat] Current model:", model.title, "isBuiltIn:", model.isBuiltIn, "isPersonalModel:", isPersonalModel);

      if (!isPersonalModel) {
        const quotaStr = localStorage.getItem("daily_quota");
        const quota = quotaStr ? parseInt(quotaStr, 10) : DEFAULT_QUOTA;

        if (quota > 0) {
          try {
            console.log("[Chat] Requesting stats/getTokensPerDayBuiltIn for quota check");
            const result = await ideMessenger.request("stats/getTokensPerDayBuiltIn", undefined);
            console.log("[Chat] stats/getTokensPerDayBuiltIn result:", result);
            if (result.status === "success" && Array.isArray(result.content)) {
              const today = new Date().toISOString().split('T')[0];
              const todayData = result.content.find((day: any) => day.day === today);
              const usedTokens = todayData
                ? todayData.generatedTokens + todayData.promptTokens
                : 0;
              console.log("[Chat] Today's built-in model tokens:", usedTokens);

              if (usedTokens >= quota) {
                dispatch(setDialogMessage(
                  <div className="p-4 text-center">
                    <p className="text-lg font-semibold mb-2">今日配额不足</p>
                    <p className="text-sm text-gray-400">
                      内置模型已使用 {usedTokens.toLocaleString()} / {quota.toLocaleString()} tokens
                    </p>
                    <p className="text-sm text-gray-400 mt-1">
                      请明天再继续使用，或使用个人模型
                    </p>
                  </div>
                ));
                dispatch(setShowDialog(true));
                return;
              }
            } else {
              console.error("[Chat] stats/getTokensPerDayBuiltIn returned unexpected result:", result);
            }
          } catch (e) {
            console.error("[Chat] 配额检查失败:", e);
            console.warn("[Chat] 配额检查失败，跳过配额验证继续发送");
          }
        }
      } else {
        console.log("[Chat] Using personal model, skipping quota check");
      }

      // Handle slash commands
      const textContent = editorState.content?.[0]?.content?.[0]?.text || "";
      const trimmedContent = textContent.trim();
      if (trimmedContent.startsWith("/")) {
        const spaceIndex = trimmedContent.indexOf(" ");
        const cmdName = spaceIndex === -1 ? trimmedContent.slice(1) : trimmedContent.slice(1, spaceIndex);
        
        if (cmdName === "skills") {
          // Open skills dialog
          setSkillsDialogOpen(true);
          if (editorToClearOnSend) {
            editorToClearOnSend.commands.clearContent();
          }
          return;
        }
      }

      // Handle background mode specially
      if (currentMode === "background" && !isCurrentlyInEdit) {
        // Background mode triggers agent creation instead of chat
        const currentOrg = selectCurrentOrg(stateSnapshot);
        const organizationId =
          currentOrg?.id !== "personal" ? currentOrg?.id : undefined;

        setIsCreatingAgent(true);

        // Create agent and track loading state
        void (async () => {
          try {
            // Resolve context items from editor content (same as normal chat)
            const defaultContextProviders =
              stateSnapshot.config.config.experimental?.defaultContext ?? [];

            // Merge skills into slash commands
            const configSlashCommands = stateSnapshot.config.config.slashCommands;
            const skillsAsSlashCommands = skillsState.skills
              .filter(skill => skill.enabled)
              .map(skill => ({
                name: skill.name,
                description: skill.description,
                source: "json-custom-command" as const,
                isLegacy: false,
              }));
            const availableSlashCommands = [...configSlashCommands, ...skillsAsSlashCommands];

            const { selectedContextItems, selectedCode, content, legacyCommandWithInput } =
              await resolveEditorContent({
                editorState,
                modifiers,
                ideMessenger,
                defaultContextProviders,
                availableSlashCommands,
                dispatch,
                getState: () => reduxStore.getState(),
              });

            await ideMessenger.request("createBackgroundAgent", {
              content,
              contextItems: selectedContextItems,
              selectedCode,
              organizationId,
            });

            // Clear input only after successful API call
            if (editorToClearOnSend) {
              editorToClearOnSend.commands.clearContent();
            }

            setIsCreatingAgent(false);
          } catch (error) {
            console.error("Failed to create background agent:", error);
            setIsCreatingAgent(false);
          }
        })();

        return;
      }

      // Cancel all pending tool calls
      latestPendingToolCalls.forEach((toolCallState) => {
        dispatch(
          cancelToolCall({
            toolCallId: toolCallState.toolCallId,
          }),
        );
      });

      // Reject all pending apply states

      // Reject all pending apply states
      latestPendingApplyStates.forEach((applyState) => {
        if (applyState.status !== "closed") {
          ideMessenger.post("rejectDiff", applyState);
        }
      });

      if (isCurrentlyInEdit && codeToEditSnapshot.length === 0) {
        return;
      }

      if (isCurrentlyInEdit) {
        void dispatch(
          streamEditThunk({
            editorState,
            codeToEdit: codeToEditSnapshot,
          }),
        );
      } else {
        void dispatch(streamResponseThunk({ editorState, modifiers, index }));

        if (editorToClearOnSend) {
          editorToClearOnSend.commands.clearContent();
        }
      }

      // Increment localstorage counter for popup
      const currentCount = getLocalStorage("mainTextEntryCounter");
      if (currentCount) {
        setLocalStorage("mainTextEntryCounter", currentCount + 1);
        if (currentCount === 300) {
          dispatch(setDialogMessage(<FeedbackDialog />));
          dispatch(setShowDialog(true));
        }
      } else {
        setLocalStorage("mainTextEntryCounter", 1);
      }
    },
    [dispatch, ideMessenger, reduxStore, setIsCreatingAgent, setSkillsDialogOpen, skillsState],
  );

  useWebviewListener(
    "newSession",
    async () => {
      // unwrapResult(response) // errors if session creation failed
      mainTextInputRef.current?.focus?.();
    },
    [mainTextInputRef],
  );

  // Handle partial tool call output for streaming updates
  useWebviewListener(
    "toolCallPartialOutput",
    async (data) => {
      // Update tool call output in Redux store
      dispatch(
        updateToolCallOutput({
          toolCallId: data.toolCallId,
          contextItems: data.contextItems,
        }),
      );
    },
    [dispatch],
  );

  const isLastUserInput = useCallback(
    (index: number): boolean => {
      return !history
        .slice(index + 1)
        .some((entry) => entry.message.role === "user");
    },
    [history],
  );

  const renderChatHistoryItem = useCallback(
    (item: ChatHistoryItemWithMessageId, index: number) => {
      const {
        message,
        editorState,
        contextItems,
        appliedRules,
        toolCallStates,
      } = item;

      // Calculate once for the entire function
      const latestSummaryIndex = findLatestSummaryIndex(history);
      const isBeforeLatestSummary =
        latestSummaryIndex !== -1 && index < latestSummaryIndex;

      if (message.role === "user") {
        return (
          <ContinueInputBox
            onEnter={(editorState, modifiers) =>
              sendInput(editorState, modifiers, index)
            }
            isLastUserInput={isLastUserInput(index)}
            isMainInput={false}
            editorState={editorState ?? item.message.content}
            contextItems={contextItems}
            appliedRules={appliedRules}
            inputId={message.id}
          />
        );
      }

      if (message.role === "tool") {
        return null;
      }

      if (message.role === "assistant") {
        return (
          <>
            {/* Always render assistant content through normal path */}
            <div className="thread-message">
              <TimelineItem
                item={item}
                iconElement={
                  <ChatBubbleOvalLeftIcon width="16px" height="16px" />
                }
                open={
                  typeof stepsOpen[index] === "undefined"
                    ? true
                    : stepsOpen[index]!
                }
                onToggle={() => {}}
              >
                <StepContainer
                  index={index}
                  isLast={index === history.length - 1}
                  item={item}
                  latestSummaryIndex={latestSummaryIndex}
                />
              </TimelineItem>
            </div>

            {toolCallStates && (
              <ToolCallDiv
                toolCallStates={toolCallStates}
                historyIndex={index}
              />
            )}
          </>
        );
      }

      if (message.role === "thinking") {
        return (
          <div className={isBeforeLatestSummary ? "opacity-50" : ""}>
            <ThinkingBlockPeek
              content={renderChatMessage(message)}
              redactedThinking={message.redactedThinking}
              index={index}
              prevItem={index > 0 ? history[index - 1] : null}
              inProgress={index === history.length - 1 && isStreaming}
              signature={message.signature}
            />
          </div>
        );
      }

      // Default case - regular assistant message
      return (
        <div className="thread-message">
          <TimelineItem
            item={item}
            iconElement={<ChatBubbleOvalLeftIcon width="16px" height="16px" />}
            open={
              typeof stepsOpen[index] === "undefined" ? true : stepsOpen[index]!
            }
            onToggle={() => {}}
          >
            <StepContainer
              index={index}
              isLast={index === history.length - 1}
              item={item}
              latestSummaryIndex={latestSummaryIndex}
            />
          </TimelineItem>
        </div>
      );
    },
    [sendInput, isLastUserInput, history, stepsOpen, isStreaming],
  );

  const showScrollbar = showChatScrollbar ?? window.innerHeight > 5000;

  return (
    <>
      {!!showSessionTabs && !isInEdit && <TabBar ref={tabsRef} />}
      {widget}

      <StepsDiv
        ref={stepsDivRef}
        className={`pt-[8px] ${history.length > 0 ? `overflow-y-scroll ${showScrollbar ? "thin-scrollbar" : "no-scrollbar"}` : "overflow-hidden"}`}
      >
        {highlights}
        {history
          .filter((item) => item.message.role !== "system")
          .map((item, index: number) => (
            <div
              key={item.message.id}
              style={{
                minHeight: index === history.length - 1 ? "200px" : 0,
                flexShrink: 0,
              }}
            >
              <ErrorBoundary
                FallbackComponent={fallbackRender}
                onReset={() => {
                  dispatch(newSession());
                }}
              >
                {renderChatHistoryItem(item, index)}
              </ErrorBoundary>
              {index === history.length - 1 && <InlineErrorMessage />}
            </div>
          ))}
        {history.length === 0 && mode !== "background" && (
          <EmptyChatBody showOnboardingCard={false} />
        )}
      </StepsDiv>
      <div className={"relative"}>
        <ContinueInputBox
          isMainInput
          isLastUserInput={false}
          onEnter={(editorState, modifiers, editor) =>
            sendInput(editorState, modifiers, undefined, editor)
          }
          inputId={MAIN_EDITOR_INPUT_ID}
          onSkillsOpen={() => setSkillsDialogOpen(true)}
          hideConfigButtons={true}
        />

        {/* <CliInstallBanner
          sessionCount={allSessionMetadata.length}
          sessionThreshold={3}
          permanentDismissal={true}
        /> */}

        <div
          style={{
            pointerEvents: isStreaming ? "none" : "auto",
          }}
        >
          <div className="flex flex-row items-center justify-between pb-1 pl-0.5 pr-2">
            {/* <div className="xs:inline hidden">
              {history.length === 0 && lastSessionId && !isInEdit && (
                <NewSessionButton
                  onClick={async () => {
                    await dispatch(loadLastSession());
                  }}
                  className="flex items-center gap-2"
                >
                  <ArrowLeftIcon className="h-3 w-3" />
                  <span className="text-xs">{t("tabs.lastSession")}</span>
                </NewSessionButton>
              )}
            </div> */}
          </div>
          <FatalErrorIndicator />
          {!hasDismissedExploreDialog && <ExploreDialogWatcher />}
          {mode === "background" && (
            <BackgroundModeView isCreatingAgent={isCreatingAgent} />
          )}
        </div>
      </div>

      <SkillPickerDialog
        open={skillsDialogOpen}
        onOpenChange={setSkillsDialogOpen}
        skills={skillsState.skills}
        onSelect={(skillName: string) => {
          dispatch(setMainEditorContentTrigger({
            type: "doc",
            content: [{ type: "text", text: `/${skillName}` }],
          }));
        }}
      />
    </>
  );
}