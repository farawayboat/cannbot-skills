# Claude Code GUI - Agent Development Guide

## Build, Lint, and Test Commands

### Build Commands
- **Build entire extension**: `npm run build`
- **Build extension only**: `npm run build:extension`
- **Build webview only**: `npm run build:webview`
- **Watch mode (simple)**: `npm run dev` or `bun run watch:simple`
- **Watch extension only**: `bun run watch:extension`
- **Watch webview only**: `bun run watch:webview`

### Testing Commands
- **Run all tests**: `npm test` or `npm run test`
- **Run tests in watch mode**: `npm run test:watch`
- **Run tests with coverage**: `npm run test:coverage`
- **Run E2E tests**: `npm run test:e2e`
- **Run single test file**: `npx vitest run src/test/components/Message.test.tsx`
- **Run tests matching pattern**: `npx vitest run --reporter=verbose -t "Message Component"`

### Linting and Formatting
- **Lint code**: `npm run lint`
- **Lint and fix**: `npm run lint:fix`
- **Format code**: `npm run format`
- **Type checking**: `npm run typecheck`

## Code Style Guidelines

### TypeScript and React Patterns

#### File Structure and Organization
- **Extension code**: `src/extension/` - VSCode extension logic
- **Webview code**: `src/webview/` - React application components
- **Shared code**: `src/shared/` - Constants, types, and utilities used by both
- **Test files**: `src/test/` - Unit tests for webview components
- **E2E tests**: `src/tests/e2e/` - End-to-end extension tests

#### Imports and Dependencies
- Use **absolute imports** with path aliases:
  - `@/*` → `src/*`
  - `@extension/*` → `src/extension/*`
  - `@webview/*` → `src/webview/*`
  - `@shared/*` → `src/shared/*`
  - `@components/*` → `src/webview/components/*`
  - `@hooks/*` → `src/webview/hooks/*`
  - `@utils/*` → `src/shared/utils/*`
  - `@types/*` → `src/shared/types/*`

- **Import order**:
  1. External libraries (React, zustand, etc.)
  2. VSCode API (`vscode`)
  3. Path aliased imports (`@/`, `@extension/`, etc.)
  4. Relative imports (`./`, `../`)

- **Avoid default exports** for components and hooks; prefer named exports
- **Group related constants** in `src/shared/constants/` modules
- **Use barrel files** (`index.ts`) for module organization

#### Naming Conventions
- **Variables and functions**: `camelCase`
- **Constants**: `UPPER_SNAKE_CASE`
- **Classes**: `PascalCase`
- **Interfaces**: `PascalCase` with `I` prefix optional (prefer descriptive names)
- **Types**: `PascalCase`
- **Enums**: `PascalCase`
- **React components**: `PascalCase`
- **Custom hooks**: `usePascalCase`
- **Test files**: `[ComponentName].test.tsx` or `[functionName].test.ts`

#### Type Safety
- **Enable strict TypeScript**: `"strict": true` in `tsconfig.json`
- **Use explicit types** over `any` (warned by ESLint)
- **Leverage shared constants** for enum-like values instead of magic strings
- **Define interfaces** for complex object structures
- **Use discriminated unions** for message types and state management
- **Type guard functions** for runtime type checking

### Error Handling Patterns

#### Try-Catch Structure
- **Always catch specific errors** when possible
- **Log errors with context** using structured logging
- **Provide user-friendly error messages** in UI
- **Handle permission errors** gracefully with fallbacks
- **Use error boundaries** for React component errors

```typescript
try {
    // Operation that might fail
    const result = await someAsyncOperation();
    return result;
} catch (error) {
    console.error("[Context] Failed operation:", error);
    // Handle specific error types
    if (error instanceof PermissionError) {
        // Handle permission error
    }
    // Provide fallback or re-throw
    throw new Error(`Operation failed: ${error.message}`);
}
```

#### Error Boundaries
- **Wrap components** that might throw in `ErrorBoundary`
- **Display user-friendly error messages** with action buttons
- **Log detailed error information** for debugging
- **Provide recovery options** when possible

### State Management (Zustand)

#### Store Structure
- **Separate stores** for different concerns:
  - `chatStore` - Message history and conversation state
  - `settingsStore` - User preferences and configuration
  - `uiStore` - UI state (modals, notifications, etc.)
  - `permissionStore` - Permission requests and approvals
  - `conversationStore` - Conversation history and metadata
  - `mcpStore` - MCP server configurations
  - `usageStore` - Usage data and rate limits

#### Best Practices
- **Use middleware** like `persist` for localStorage persistence
- **Define selectors** for performance optimization
- **Batch state updates** when possible
- **Use immer-style updates** for nested objects
- **Separate actions** from state in store definitions

### Testing Guidelines

#### Test Structure
- **Unit tests** in `src/test/` directory
- **E2E tests** in `src/tests/e2e/` directory
- **Test setup** in `src/tests/setup.ts`
- **Vitest configuration** in `vitest.config.ts`

#### Testing Patterns
- **Mock VSCode API** using `vi.mock("vscode")`
- **Mock child components** using `vi.mock()`
- **Use Testing Library** for React component testing
- **Test edge cases** and error conditions
- **Achieve 95%+ coverage** for critical components
- **Test async operations** with proper awaits

### VSCode Extension Specifics

#### Extension Architecture
- **Main extension entry**: `src/extension/extension.ts`
- **Webview providers**: `PanelProvider` (editor) and `WebviewProvider` (sidebar)
- **Service classes**: Separate services for Claude, Conversation, Permission, MCP, Usage
- **Message handlers**: Centralized message handling in `handlers/` directory

#### VSCode API Usage
- **Use workspace state** for session persistence: `context.workspaceState`
- **Use global state** for user preferences: `context.globalState`
- **Register disposables** properly to prevent memory leaks
- **Handle configuration changes** with `onDidChangeConfiguration`
- **Use output channels** for debugging and user feedback

### Webview React Application

#### Component Structure
- **Root App**: `src/webview/App.tsx`
- **Main containers**: `ChatContainer`, `Header`, `StatusBar`
- **Message components**: `Message`, `JourneyTimeline`, `ToolUseCard`, `ToolResultCard`
- **Modal components**: Various modals in `components/Modals/`
- **Utility components**: `CodeBlock`, `CollapsibleSection`, `ErrorBoundary`

#### Hooks Pattern
- **Custom hooks** for specific functionality:
  - `useAppCallbacks` - Main application callbacks
  - `useAppState` - Combined state from multiple stores
  - `useMessageHandlers` - Message processing logic
  - `usePermissions` - Permission request handling
  - `useVSCode` - VSCode API communication

#### CSS and Styling
- **Tailwind CSS** for utility-first styling
- **Global styles** in `src/webview/styles/globals.css`
- **VSCode theme integration** using CSS variables
- **Responsive design** with breakpoint classes
- **Dark/light mode support** via VSCode theme detection

### Constants and Configuration

#### Shared Constants
- **Message types**: `MessageType` enum in `src/shared/constants/`
- **Tool names**: `ToolName` enum for built-in tools
- **Permission statuses**: `PermissionStatus` enum
- **Claude models**: `ClaudeModel` enum with display names
- **Thinking intensities**: `ThinkingIntensity` enum
- **Configuration keys**: `CONFIG_KEYS` for VSCode settings

#### Default Values
- **WSL configuration**: `DEFAULT_WSL_CONFIG`
- **UI settings**: `DEFAULT_UI_SETTINGS`
- **Chat settings**: `DEFAULT_CHAT_SETTINGS`
- **Permission settings**: `DEFAULT_PERMISSION_SETTINGS`
- **Thinking settings**: `DEFAULT_THINKING_SETTINGS`

### Security Guidelines

#### Permission Handling
- **Explicit user approval** required for destructive operations
- **AUTO mode** must be explicitly enabled by user
- **Auto-approve patterns** only for safe operations (Read, Glob, Grep, LSP, TodoRead)
- **Command pattern matching** for Bash auto-approval

#### Input Validation
- **Validate file paths** against allowed patterns
- **Sanitize HTML content** before rendering
- **Escape user input** in markdown processing
- **Validate JSON inputs** with schema checking

### Contribution Guidelines

#### Git Workflow
- **Feature branches** for new functionality
- **Descriptive commit messages** following conventional commits
- **Pull requests** with clear descriptions and screenshots
- **Tests required** for new features

#### Code Quality
- **ESLint + Prettier** formatting enforced
- **TypeScript strict mode** enabled
- **95%+ test coverage** for critical paths
- **Documentation** for complex logic

## Key Architectural Decisions

### Dual Architecture
- **Extension host** handles VSCode integration and system operations
- **Webview** handles UI rendering and user interaction
- **Message passing** via `postMessage` for communication
- **Shared state** synchronized between both sides

### Service-Oriented Design
- **Separation of concerns** with dedicated service classes
- **Single responsibility** principle for each service
- **Loose coupling** between services via interfaces
- **Easy testing** with mockable service dependencies

### Reactive State Management
- **Zustand stores** for predictable state management
- **Persistence middleware** for localStorage integration
- **Selectors** for optimized component re-renders
- **Actions** for encapsulated state mutations

This guide ensures consistent, maintainable, and high-quality code contributions to the Claude Code GUI extension.