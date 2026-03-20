import { createAsyncThunk } from "@reduxjs/toolkit";
import {
  removeSkill,
  setSkills,
  setSkillsError,
  setSkillsLoading,
  updateSkill,
} from "../slices/skillsSlice";

export const loadSkills = createAsyncThunk(
  "skills/loadSkills",
  async (_, { dispatch, extra }) => {
    console.log("[loadSkills] Starting to load skills");
    const ideMessenger = (extra as { ideMessenger: any }).ideMessenger;
    
    try {
      dispatch(setSkillsLoading(true));
      console.log("[loadSkills] Calling skills/list API");
      const result = await ideMessenger.request("skills/list", {});
      console.log("[loadSkills] API response:", result);
      console.log("[loadSkills] Content from response:", result.content);
      const skills = result.content?.skills ?? [];
      console.log("[loadSkills] Skills from response:", skills);
      dispatch(setSkills(skills));
      console.log("[loadSkills] Skills dispatched to store");
    } catch (error) {
      console.error("[loadSkills] Error loading skills:", error);
      dispatch(setSkillsError(error instanceof Error ? error.message : "Failed to load skills"));
    } finally {
      dispatch(setSkillsLoading(false));
    }
  },
);

export const toggleSkill = createAsyncThunk(
  "skills/toggleSkill",
  async ({ id, enabled }: { id: string; enabled: boolean }, { dispatch, extra }) => {
    const ideMessenger = (extra as { ideMessenger: any }).ideMessenger;
    
    try {
      await ideMessenger.request("skills/setEnabled", { id, enabled });
      // Reload skills to get updated paths
      await dispatch(loadSkills());
    } catch (error) {
      dispatch(setSkillsError(error instanceof Error ? error.message : "Failed to toggle skill"));
    }
  },
);

export const deleteSkill = createAsyncThunk(
  "skills/deleteSkill",
  async ({ id, enabled }: { id: string; enabled: boolean }, { dispatch, extra }) => {
    const ideMessenger = (extra as { ideMessenger: any }).ideMessenger;
    
    try {
      await ideMessenger.request("skills/delete", { id, enabled });
      dispatch(removeSkill(id));
    } catch (error) {
      dispatch(setSkillsError(error instanceof Error ? error.message : "Failed to delete skill"));
    }
  },
);

export const createSkill = createAsyncThunk(
  "skills/createSkill",
  async ({ name, description }: { name: string; description: string }, { dispatch, extra }) => {
    const ideMessenger = (extra as { ideMessenger: any }).ideMessenger;
    
    try {
      await ideMessenger.request("skills/create", { name, description });
      await dispatch(loadSkills());
    } catch (error) {
      dispatch(setSkillsError(error instanceof Error ? error.message : "Failed to create skill"));
    }
  },
);