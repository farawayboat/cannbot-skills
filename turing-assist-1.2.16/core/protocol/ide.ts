import type {
  DocumentSymbol,
  FileStatsMap,
  FileType,
  IDE,
  IdeInfo,
  IdeSettings,
  IndexTag,
  Location,
  Problem,
  Range,
  RangeInFile,
  SignatureHelp,
  TerminalOptions,
  Thread,
} from "../";
import { ControlPlaneSessionInfo } from "../control-plane/AuthTypes";

export interface GetGhTokenArgs {
  force?: boolean;
}

export type ToIdeFromWebviewOrCoreProtocol = {
  // Methods from IDE type
  getIdeInfo: [undefined, IdeInfo];
  getWorkspaceDirs: [undefined, string[]];
  writeFile: [{ path: string; contents: string }, void];
  removeFile: [{ path: string }, void];
  showVirtualFile: [{ name: string; content: string }, void];
  openFile: [{ path: string }, void];
  openUrl: [string, void];
  runCommand: [{ command: string; options?: TerminalOptions }, void];
  getSearchResults: [{ query: string; maxResults?: number }, string];
  getFileResults: [{ pattern: string; maxResults?: number }, string[]];
  subprocess: [{ command: string; cwd?: string }, [string, string]];
  saveFile: [{ filepath: string }, void];
  fileExists: [{ filepath: string }, boolean];
  readFile: [{ filepath: string }, string];
  getProblems: [{ filepath: string }, Problem[]];
  getOpenFiles: [undefined, string[]];
  getCurrentFile: [
    undefined,
    (
      | undefined
      | {
          isUntitled: boolean;
          path: string;
          contents: string;
        }
    ),
  ];
  getPinnedFiles: [undefined, string[]];
  showLines: [{ filepath: string; startLine: number; endLine: number }, void];
  readRangeInFile: [{ filepath: string; range: Range }, string];
  getDiff: [{ includeUnstaged: boolean }, string[]];
  getTerminalContents: [undefined, string];
  getDebugLocals: [{ threadIndex: number }, string];
  getTopLevelCallStackSources: [
    { threadIndex: number; stackDepth: number },
    string[],
  ];
  getAvailableThreads: [undefined, Thread[]];
  isTelemetryEnabled: [undefined, boolean];
  isWorkspaceRemote: [undefined, boolean];
  getUniqueId: [undefined, string];
  getTags: [string, IndexTag[]];
  readSecrets: [{ keys: string[] }, Record<string, string>];
  writeSecrets: [{ secrets: Record<string, string> }, void];
  // end methods from IDE type

  getIdeSettings: [undefined, IdeSettings];

  // Git
  getBranch: [{ dir: string }, string];
  getRepoName: [{ dir: string }, string | undefined];

  showToast: [
    Parameters<IDE["showToast"]>,
    Awaited<ReturnType<IDE["showToast"]>>,
  ];
  getGitRootPath: [{ dir: string }, string | undefined];
  listDir: [{ dir: string }, [string, FileType][]];
  getFileStats: [{ files: string[] }, FileStatsMap];

  gotoDefinition: [{ location: Location }, RangeInFile[]];
  gotoTypeDefinition: [{ location: Location }, RangeInFile[]];
  getSignatureHelp: [{ location: Location }, SignatureHelp | null];
  getReferences: [{ location: Location }, RangeInFile[]];
  getDocumentSymbols: [{ textDocumentIdentifier: string }, DocumentSymbol[]];

  getControlPlaneSessionInfo: [
    { silent: boolean; useOnboarding: boolean },
    ControlPlaneSessionInfo | undefined,
  ];
  logoutOfControlPlane: [undefined, void];
  reportError: [any, void];
  closeSidebar: [undefined, void];
  // Skills
  "skills/list": [undefined, { skills: any[] }];
  "skills/setEnabled": [{ id: string; enabled: boolean }, { success: boolean }];
  "skills/delete": [{ id: string; enabled: boolean }, { success: boolean }];
  "skills/create": [{ name: string; description: string }, { success: boolean }];
  "skills/uploadZip": [{ fileName: string; fileData: string }, { success: boolean; error?: string }];
  "skills/pickAndUploadZip": [undefined, { success: boolean; error?: string; skillName?: string }];
  // Token Usage and Quota Management
  "stats/getTokenUsage": [undefined, any];
  "stats/resetTokenUsage": [undefined, { success: boolean }];
  "stats/addTokenUsage": [{ tokens: number; model?: string; provider?: string }, { success: boolean }];
  "stats/getTokensPerDay": [undefined, { day: string; promptTokens: number; generatedTokens: number }[]];
  "stats/getTokensPerDayBuiltIn": [undefined, { day: string; promptTokens: number; generatedTokens: number }[]];
  "stats/getTokensPerModel": [undefined, { modelTitle: string; modelName: string; provider: string; promptTokens: number; generatedTokens: number; isBuiltIn: number }[]];
  "stats/getTokensPerDayByModelType": [undefined, { day: string; builtInTokens: number; personalTokens: number; promptTokens: number; generatedTokens: number }[]];
  "stats/getTodayBuiltInTokens": [undefined, number];
  "stats/getTokensPerModelWithBuiltInFlag": [undefined, { modelTitle: string; modelName: string; provider: string; promptTokens: number; generatedTokens: number; isBuiltIn: number }[]];
};

export type ToWebviewOrCoreFromIdeProtocol = {
  didChangeActiveTextEditor: [{ filepath: string }, void];
};