/**
 * Extension entry point - re-exports from extension.ts
 */
export {
    activate,
    deactivate,
    getDiffContent,
    storeDiffContent,
    setSecretStorageGetter,
    setClaudePathGetter,
} from "./extension";
