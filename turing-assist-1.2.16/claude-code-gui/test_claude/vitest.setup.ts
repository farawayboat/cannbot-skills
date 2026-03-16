import { vi } from 'vitest';

const mockVscode = {
  window: {
    showInformationMessage: () => {},
    showErrorMessage: () => {},
    showWarningMessage: () => {},
    createWebviewPanel: () => {},
    registerWebviewViewProvider: () => {},
    createOutputChannel: () => ({
      appendLine: () => {},
      append: () => {},
      clear: () => {},
      show: () => {},
      hide: () => {},
      dispose: () => {},
    }),
  },
  commands: {
    registerCommand: () => {},
    executeCommand: () => {},
  },
  workspace: {
    getConfiguration: () => ({
      get: () => {},
      update: () => {},
      has: () => {},
      inspect: () => {},
    }),
    workspaceFolders: [],
    onDidChangeConfiguration: () => {},
  },
  Uri: {
    file: (path: string) => ({ fsPath: path, path }),
    parse: (uri: string) => ({ fsPath: uri, path: uri }),
    joinPath: (...args: unknown[]) => ({
      fsPath: args.join('/'),
      path: args.join('/'),
    }),
  },
  ExtensionContext: () => {},
  ViewColumn: {
    One: 1,
    Two: 2,
    Three: 3,
  },
  StatusBarAlignment: {
    Left: 1,
    Right: 2,
  },
  EventEmitter: () => ({
    event: () => {},
    fire: () => {},
    dispose: () => {},
  }),
  Disposable: {
    from: () => {},
  },
};

vi.mock('vscode', () => mockVscode);