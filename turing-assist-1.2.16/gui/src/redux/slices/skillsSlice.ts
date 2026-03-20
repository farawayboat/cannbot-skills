import { createSlice, PayloadAction } from "@reduxjs/toolkit";
import { SkillsState, SkillStatus } from "../../types/skills";

export const INITIAL_SKILLS_STATE: SkillsState = {
  skills: [],
  loading: false,
  error: undefined,
};

export const skillsSlice = createSlice({
  name: "skills",
  initialState: INITIAL_SKILLS_STATE,
  reducers: {
    setSkills: (state, { payload }: PayloadAction<SkillStatus[]>) => {
      state.skills = payload;
    },
    updateSkill: (
      state,
      { payload }: PayloadAction<{ id: string; updates: Partial<SkillStatus> }>,
    ) => {
      const index = state.skills.findIndex((s) => s.id === payload.id);
      if (index !== -1) {
        state.skills[index] = { ...state.skills[index], ...payload.updates };
      }
    },
    removeSkill: (state, { payload }: PayloadAction<string>) => {
      state.skills = state.skills.filter((s) => s.id !== payload);
    },
    setSkillsLoading: (state, { payload }: PayloadAction<boolean>) => {
      state.loading = payload;
    },
    setSkillsError: (state, { payload }: PayloadAction<string | undefined>) => {
      state.error = payload;
    },
  },
});

export const { setSkills, updateSkill, removeSkill, setSkillsLoading, setSkillsError } =
  skillsSlice.actions;

export default skillsSlice.reducer;