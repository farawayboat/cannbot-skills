import { create } from "zustand";
import { createJSONStorage, persist } from "zustand/middleware";

export type SkillStatus = "loaded" | "error";

export interface SkillMetadata {
    id: string;
    name: string;
    description?: string;
    author?: string;
    version?: string;
    category?: string;
    requires?: string[];
    keywords?: string[];
}

export interface SkillConfig {
    metadata: SkillMetadata;
    enabled: boolean;
    error?: string;
    fileSize?: number;
    uploadedAt?: number;
    isBuiltIn?: boolean;
}

export interface SkillsState {
    skills: SkillConfig[];
    selectedSkillId: string | null;
    isLoading: boolean;
    uploadProgress: number;
}

export interface SkillsActions {
    upsertSkill: (skill: SkillConfig) => void;
    deleteSkill: (id: string) => void;
    toggleSkill: (id: string) => void;
    setSelectedSkill: (id: string | null) => void;
    getSkillById: (id: string) => SkillConfig | undefined;
    getEnabledSkills: () => SkillConfig[];
    setLoading: (isLoading: boolean) => void;
    setUploadProgress: (progress: number) => void;
    setSkillError: (id: string, error?: string) => void;
    importSkills: (configs: SkillConfig[]) => void;
    clearSkills: () => void;
}

export type SkillsStore = SkillsState & SkillsActions;

const initialState: SkillsState = {
    skills: [],
    selectedSkillId: null,
    isLoading: false,
    uploadProgress: 0,
};

const createSkillConfig = (metadata: SkillMetadata, enabled: boolean = true): SkillConfig => ({
    metadata,
    enabled,
    uploadedAt: Date.now(),
});

export const useSkillsStore = create<SkillsStore>()(
    persist(
        (set, get) => ({
            ...initialState,

            upsertSkill: (skill) =>
                set((state) => {
                    const existingIndex = state.skills.findIndex(
                        (s) => s.metadata.id === skill.metadata.id,
                    );
                    if (existingIndex >= 0) {
                        const updatedSkills = [...state.skills];
                        const existingSkill = state.skills[existingIndex];
                        // Only preserve uploadedAt from existing skill
                        // isBuiltIn should come from the new skill data (extension is source of truth)
                        updatedSkills[existingIndex] = {
                            ...skill,
                            uploadedAt: skill.uploadedAt ?? existingSkill.uploadedAt,
                            // Explicitly use isBuiltIn from new skill if defined, otherwise keep existing
                            isBuiltIn: skill.isBuiltIn !== undefined ? skill.isBuiltIn : existingSkill.isBuiltIn,
                        };
                        return { skills: updatedSkills };
                    }

                    return { skills: [...state.skills, skill] };
                }),

            deleteSkill: (id) =>
                set((state) => ({
                    skills: state.skills.filter((skill) => skill.metadata.id !== id),
                    selectedSkillId: state.selectedSkillId === id ? null : state.selectedSkillId,
                })),

            toggleSkill: (id) =>
                set((state) => ({
                    skills: state.skills.map((skill) =>
                        skill.metadata.id === id
                            ? { ...skill, enabled: !skill.enabled, error: undefined }
                            : skill,
                    ),
                })),

            setSelectedSkill: (id) => set({ selectedSkillId: id }),

            getSkillById: (id) => {
                const state = get();
                return state.skills.find((skill) => skill.metadata.id === id);
            },

            getEnabledSkills: () => {
                const state = get();
                return state.skills.filter((skill) => skill.enabled);
            },

            setLoading: (isLoading) => set({ isLoading }),

            setUploadProgress: (uploadProgress) => set({ uploadProgress }),

            setSkillError: (id, error) =>
                set((state) => ({
                    skills: state.skills.map((skill) =>
                        skill.metadata.id === id ? { ...skill, error } : skill,
                    ),
                })),

            importSkills: (configs) =>
                set((state) => {
                    const existingIds = new Set(state.skills.map((s) => s.metadata.id));
                    const newSkills = configs.filter(
                        (config) => !existingIds.has(config.metadata.id),
                    );
                    return {
                        skills: [...state.skills, ...newSkills],
                    };
                }),

            clearSkills: () =>
                set({
                    skills: [],
                    selectedSkillId: null,
                }),
        }),
        {
            name: "claude-flow-skills-store",
            storage: createJSONStorage(() => localStorage),
            partialize: (state) => ({
                skills: state.skills.map((skill) => ({
                    ...skill,
                    error: undefined,
                })),
                selectedSkillId: state.selectedSkillId,
            }),
        },
    ),
);

export const selectSkills = (state: SkillsStore) => state.skills;

export const selectEnabledSkills = (state: SkillsStore) =>
    state.skills.filter((s) => s.enabled);

export const selectSelectedSkill = (state: SkillsStore) =>
    state.skills.find((s) => s.metadata.id === state.selectedSkillId);

export const selectSkillById = (id: string) => (state: SkillsStore) =>
    state.skills.find((s) => s.metadata.id === id);

export const selectSkillCount = (state: SkillsStore) => ({
    total: state.skills.length,
    enabled: state.skills.filter((s) => s.enabled).length,
    disabled: state.skills.filter((s) => !s.enabled).length,
});

export const selectSkillsWithErrors = (state: SkillsStore) =>
    state.skills.filter((s) => s.error);
