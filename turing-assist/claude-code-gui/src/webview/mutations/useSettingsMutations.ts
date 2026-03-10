import { useMutation, useOptimisticMutation } from "./useMutation";
import {
    useSettingsStore,
    type SettingsState,
    ClaudeModel,
    CodeBlockTheme,
} from "../stores/settingsStore";
import type { UpdateModelVariables, UpdateWSLVariables, MutationResult } from "./types";

type UISettingsUpdate = Partial<
    Pick<
        SettingsState,
        "fontSize" | "compactMode" | "showAvatars" | "showTimestamps" | "codeBlockTheme"
    >
>;

type ContextSettingsUpdate = Partial<
    Pick<SettingsState, "includeFileContext" | "includeWorkspaceInfo" | "maxContextLines">
>;

export function useUpdateModel(): MutationResult<void, UpdateModelVariables, Error> {
    const setSelectedModel = useSettingsStore((state) => state.setSelectedModel);
    const selectedModel = useSettingsStore((state) => state.selectedModel);

    return useOptimisticMutation<void, UpdateModelVariables, ClaudeModel>({
        mutationFn: async () => {},
        getSnapshot: () => selectedModel,
        optimisticUpdate: (variables) => {
            setSelectedModel(variables.model as ClaudeModel);
        },
        rollback: (previousModel) => {
            setSelectedModel(previousModel);
        },
        onSuccess: (_data, variables) => {
            console.log("[useUpdateModel] Model updated to:", variables.model);
        },
    });
}

export function useUpdateWSL(): MutationResult<void, UpdateWSLVariables, Error> {
    const updateWSL = useSettingsStore((state) => state.updateWSL);
    const wsl = useSettingsStore((state) => state.wsl);

    return useOptimisticMutation<void, UpdateWSLVariables, typeof wsl>({
        mutationFn: async () => {},
        getSnapshot: () => ({ ...wsl }),
        optimisticUpdate: (variables) => {
            updateWSL(variables);
        },
        rollback: (previousWSL) => {
            useSettingsStore.setState({ wsl: previousWSL });
        },
        onSuccess: () => {
            console.log("[useUpdateWSL] WSL settings updated");
        },
    });
}

export function useUpdateUISettings(): MutationResult<void, UISettingsUpdate, Error> {
    const updateUISettings = useSettingsStore((state) => state.updateUISettings);
    const fontSize = useSettingsStore((state) => state.fontSize);
    const compactMode = useSettingsStore((state) => state.compactMode);
    const showAvatars = useSettingsStore((state) => state.showAvatars);
    const showTimestamps = useSettingsStore((state) => state.showTimestamps);
    const codeBlockTheme = useSettingsStore((state) => state.codeBlockTheme);

    type UISnapshot = {
        fontSize: number;
        compactMode: boolean;
        showAvatars: boolean;
        showTimestamps: boolean;
        codeBlockTheme: CodeBlockTheme;
    };

    return useOptimisticMutation<void, UISettingsUpdate, UISnapshot>({
        mutationFn: async () => {},
        getSnapshot: () => ({
            fontSize,
            compactMode,
            showAvatars,
            showTimestamps,
            codeBlockTheme,
        }),
        optimisticUpdate: (variables) => {
            updateUISettings(variables);
        },
        rollback: (snapshot) => {
            useSettingsStore.setState(snapshot);
        },
    });
}

export function useUpdateContextSettings(): MutationResult<void, ContextSettingsUpdate, Error> {
    const updateContextSettings = useSettingsStore((state) => state.updateContextSettings);
    const includeFileContext = useSettingsStore((state) => state.includeFileContext);
    const includeWorkspaceInfo = useSettingsStore((state) => state.includeWorkspaceInfo);
    const maxContextLines = useSettingsStore((state) => state.maxContextLines);

    type ContextSnapshot = {
        includeFileContext: boolean;
        includeWorkspaceInfo: boolean;
        maxContextLines: number;
    };

    return useOptimisticMutation<void, ContextSettingsUpdate, ContextSnapshot>({
        mutationFn: async () => {},
        getSnapshot: () => ({
            includeFileContext,
            includeWorkspaceInfo,
            maxContextLines,
        }),
        optimisticUpdate: (variables) => {
            updateContextSettings(variables);
        },
        rollback: (snapshot) => {
            useSettingsStore.setState(snapshot);
        },
    });
}

export function useResetSettings(): MutationResult<void, void, Error> {
    const resetToDefaults = useSettingsStore((state) => state.resetToDefaults);

    return useMutation<void, void, Error>({
        mutationFn: async () => {
            resetToDefaults();
        },
        onSuccess: () => {
            console.log("[useResetSettings] Settings reset to defaults");
        },
    });
}

export function useTogglePlanMode(): MutationResult<void, void, Error> {
    const togglePlanMode = useSettingsStore((state) => state.togglePlanMode);
    const planMode = useSettingsStore((state) => state.planMode);

    return useOptimisticMutation<void, void, boolean>({
        mutationFn: async () => {},
        getSnapshot: () => planMode,
        optimisticUpdate: () => {
            togglePlanMode();
        },
        rollback: (previousValue) => {
            useSettingsStore.setState({ planMode: previousValue });
        },
    });
}

export function useToggleYoloMode(): MutationResult<void, void, Error> {
    const toggleYoloMode = useSettingsStore((state) => state.toggleYoloMode);
    const yoloMode = useSettingsStore((state) => state.yoloMode);

    return useOptimisticMutation<void, void, boolean>({
        mutationFn: async () => {},
        getSnapshot: () => yoloMode,
        optimisticUpdate: () => {
            toggleYoloMode();
        },
        rollback: (previousValue) => {
            useSettingsStore.setState({ yoloMode: previousValue });
        },
    });
}
