
export interface SkillStatus {
  id: string;
  name: string;
  description: string;
  path: string;
  files: string[];
  enabled: boolean;
  status: "loaded" | "error" | "disabled";
  error?: string;
  source: "workspace" | "global" | "claude";
  metadata?: {
    author?: string;
    version?: string;
    license?: string;
  };
}

export interface SkillsState {
  skills: SkillStatus[];
  loading: boolean;
  error?: string;
}

export interface SkillListResponse {
  skills: SkillStatus[];
}

export interface SkillToggleRequest {
  id: string;
  enabled: boolean;
}

export interface SkillDeleteRequest {
  id: string;
}

export interface SkillCreateRequest {
  name: string;
  description: string;
}