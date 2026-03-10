# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

# Claude Code GUI - Development Guide

## Project Overview

Claude Code GUI is a VS Code extension that provides a visual interface for the Claude Code CLI. It allows users to observe Claude's thought process, tool usage, and code modifications in real-time within VS Code.

If you've ever wanted to **see the work, not just the answer**, this is for you.

## Architecture

### Main Components

- **Extension Host** (`/src/extension`) - VS Code extension backend that interfaces with Claude CLI
- **Webview UI** (`/src/webview`) - React frontend that renders Claude's output in real-time
- **Shared Utilities** (`/src/shared`) - Constants and utilities shared between extension and webview
- **Services** - Core functionality for conversation management, permissions, MCP, and usage tracking

### State Management

The application uses Zustand stores for state management:
- `chatStore` - Manages chat messages, tokens, and processing state
- `settingsStore` - Handles model selection, thinking modes, and WSL settings
- `uiStore` - Manages UI state like modals and notifications
- `permissionStore` - Handles tool permission approvals
- `conversationStore` - Manages conversation history
- `mcpStore` - Manages MCP server connections
- `usageStore` - Tracks usage statistics

### Internationalization (i18n)

The application supports multiple languages through a custom i18n system:
- **Translation System** (`/src/shared/i18n`) - Core i18n utilities and locale management
  - `i18n.ts` - Main i18n class with `t()`, `setLocale()`, `getLocale()` functions
  - `locales/` - Translation files for each supported language (currently: `zh-CN`)
  - Default locale: `zh-CN` (Chinese Simplified)
  - Supported locales: `en`, `zh-CN`
- **React Integration** (`/src/webview/hooks/useTranslation.ts`) - React hook for accessing translations
  - Use `useTranslation()` hook in components to get `t`, `locale`, and `changeLocale`
- **UI Strings**' (`/`src/shared/constants/ui-strings.ts`) - Fallback constants for untranslated strings
  - Currently contains Chinese translations for all UI elements
  - Will be migrated to the i18n system

### Key Features

- Journey Timeline UI showing Claude's reasoning and tool usage
- Tool intelligence with per-tool duration and token counts
- Diff-first edits with inline diffs, open-in-VS Code diff, and one-click revert
- Live progress with `TodoWrite` steps rendered into a task panel
- Usage cockpit with header meter and detailed modal for session and weekly usage
- Permission control with allow/deny tool requests, Plan mode (read-only), AUTO mode (skip prompts)
- MCP hub with preseeded servers (Chrome, Context7, Sequential Thinking, Memory, Puppeteer, Fetch, Filesystem)
- Conversation history with automatic saving, search, restore, and delete
- Sidebar + editor panel options to open the chat where you like

## Development Commands

### Prerequisites
```bash
npm install -g @anthropic-ai/claude-code
claude auth login
```

Requires VS Code 1.94+. The extension expects `claude` on your PATH.

### Setup
```bash
git clone https://github.com/MaheshKok/claude-code-gui-vscode.git
cd claude-code-gui-vscode
npm install
```

### Building
```bash
npm run build              # Build both extension and webview
npm run build:extension    # Build extension only
npm run build:webview      # Build webview only
```

### Development
```bash
npm run dev                # Watch mode for both extension and webview (uses Bun)
npm run watch:extension    # Watch extension only
npm run watch:webview      # Watch webview only
```

> `npm run dev` uses Bun for the watch scripts. Install Bun or run the individual `watch:*` scripts.

### Testing & Quality
```bash
npm run test               # Run tests
npm run test:watch         # Run tests in watch mode
npm run test:coverage      # Run tests with coverage
npm run lint               # Run ESLint
npm run lint:fix           # Fix lint issues
npm run typecheck          # TypeScript type checking
```

### Packaging
```bash
npm run package            # Create .vsix extension package
npm run publish            # Publish extension
```

### Additional Commands
```bash
npm run format             # Format code with Prettier
npm run clean              # Remove dist and out directories
npm run test:e2e           # Run end-to-end tests
```

## Project Structure

```
src/
├── extension/          # VS Code extension backend
│   ├── providers/      # Content providers
│   ├── services/       # Core services
│   └── utils/          # Extension utilities
├── webview/            # React frontend
│   ├── api/            # API utilities
│   ├── components/     # React components
│   ├── hooks/          # React hooks (includes useTranslation)
│   ├── stores/         # Zustand stores
│   ├── types/          # TypeScript types
│   └── utils/          # Frontend utilities
├── shared/             # Shared constants and utilities
│   ├── constants/      # UI strings and enums
│   └── i18n/           # Internationalization system
│       ├── i18n.ts     # Core i18n utilities
│       └── locales/    # Translation files (zh-CN, en)
└── test/               # Test files
```

## Important Configuration

### Model Settings
- Default model: `claude-sonnet-4-5-20250929`
- Available models: Sonnet 4.5, Opus 4.5, Haiku 4.5
- Configurable via VS Code settings

Available configurations in VS Code settings under `Claude Code GUI`:
- `claudeCodeGui.claude.model` - Default Claude model (default: `claude-sonnet-4-5-20250929`)
- `claudeCodeGui.thinking.enabled` - Enable thinking mode (default: `false`)
- `claudeCodeGui.thinking.showProcess` - Show thinking process (default: `true`)
- `claudeCodeGui.permissions.yoloMode` - Skip permission checks (default: `false`)
- `claudeCodeGui.chat.maxHistorySize` - Max conversations in history (default: `100`)
- `claudeCodeGui.chat.streamResponses` - Stream responses (default: `true`)
- `claudeCodeGui.wsl.enabled` - Enable WSL integration (default: `false`)

### Performance Settings
- Process pooling for Claude CLI instances (pool size: 3 by default)
- Context window management with configurable rounds (default: 5 rounds)
- Multi-level caching (L1: 50 items, L2: 200MB, L3: 500 items)
- Session management with configurable timeouts
- Token limits: 180,000 max context tokens (out of Claude's 200K limit)
- Concurrent session management (max 10 concurrent sessions)

### Key VS Code Commands
- `Claude Code: Open Claude Code GUI` (Default: Cmd+Shift+C / Ctrl+Shift+C)
- `Claude Code: New Conversation` (Default: Cmd+Shift+N / Ctrl+Shift+N)
- `Claude Code: Send Selection to Claude` (Default: Cmd+Shift+S / Ctrl+Shift+S)
- `Claude Code: Explain Code with Claude`
- `Claude Code: Refactor Code with Claude`
- `Claude Code: Generate Tests with Claude`
- `Claude Code: Fix Error with Claude`

## Key Workflows

### Extension-CLI Communication
1. Extension spawns `claude` with `--output-format stream-json`
2. CLI events stream into the webview via `postMessage`
3. React UI renders streaming output, tool cards, diffs, usage, and history

### State Flow
1. User sends message via UI
2. Extension processes and sends to Claude CLI
3. Events stream back to webview
4. Stores update and UI re-renders

### MCP Server Integration
The extension includes a hub for MCP servers:
- Chrome, Context7, Sequential Thinking, Memory, Puppeteer, Fetch, Filesystem servers
- Toggle/add/remove MCP servers directly from the UI
- Pre-configured servers for enhanced functionality

## Testing Strategy

- Unit tests with Vitest
- Component tests for React UI elements
- End-to-end tests with VS Code test framework
- Type checking with strict TypeScript
- Linting with ESLint and Prettier

## Development Notes

- TypeScript for all code
- ESLint + Prettier formatting
- Tests for new features
- Descriptive commit messages
- The codebase includes experimental features marked with "(experimental)" in settings

### Adding New Translations

When adding new UI strings:
1. Add the translation key to `src/shared/i18n/locales/zh-CN.ts` (and other locale files)
2. Use the `useTranslation()` hook in React components to access translations
3. Example usage:
   ```tsx
   import { useTranslation } from "@webview/hooks/useTranslation";

   function MyComponent() {
       const { t } = useTranslation();
       return <button>{t("UI_LABELS.SAVE")}</button>;
   }
   ```
4. For dynamic text with parameters:
   ```tsx
   t("NOTIFICATIONS.NEEDS_PERMISSION", { toolName: "Bash" })
   ```