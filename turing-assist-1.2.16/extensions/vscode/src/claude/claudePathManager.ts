/**
 * Claude Path Manager
 *
 * Manages the in-memory storage of the Claude executable path.
 * This provides a unified storage location that can be accessed by both
 * the main extension and the claude-code-gui subproject.
 *
 * The path is determined by:
 * 1. Auto-scan on startup (using 'where' or 'which')
 * 2. User manual configuration from the frontend settings
 *
 * @module claudePathManager
 */

import * as vscode from "vscode";
import { exec } from "child_process";
import { promisify } from "util";

const execAsync = promisify(exec);

/**
 * Claude Path Manager Class
 */
export class ClaudePathManager {
  private static instance: ClaudePathManager;
  private claudePath: string | null = null;
  private context: vscode.ExtensionContext;

  private constructor(context: vscode.ExtensionContext) {
    this.context = context;
    // Try to load from globalState first
    this.claudePath = this.context.globalState.get<string | null>("claudePath", null);
  }

  /**
   * Get the singleton instance
   */
  public static getInstance(context: vscode.ExtensionContext): ClaudePathManager {
    if (!ClaudePathManager.instance) {
      ClaudePathManager.instance = new ClaudePathManager(context);
    }
    return ClaudePathManager.instance;
  }

  /**
   * Get the current Claude path
   * @returns The Claude path, or null if not set
   */
  public getPath(): string | null {
    return this.claudePath;
  }

  /**
   * Set the Claude path
   * @param path - The path to set
   */
  public async setPath(path: string): Promise<void> {
    this.claudePath = path;
    await this.context.globalState.update("claudePath", path);
    console.log(`[ClaudePathManager] Claude path updated: ${path}`);
  }

  /**
   * Scan for Claude in system PATH
   * @returns The found path, or null if not found
   */
  public async scanFromSystem(): Promise<string | null> {
    try {
      let command: string;

      if (process.platform === "win32") {
        command = "where claude.cmd";
      } else {
        command = "which claude";
      }

      const { stdout } = await execAsync(command, {
        timeout: 5000,
      });

      const lines = stdout.trim().split("\n");
      const foundPath = lines[0]?.trim();

      if (foundPath) {
        console.log(`[ClaudePathManager] Found Claude at: ${foundPath}`);
        return foundPath;
      }
    } catch (error) {
      console.warn(`[ClaudePathManager] Failed to scan for Claude:`, error);
    }

    return null;
  }

  /**
   * Get or scan for Claude path
   * First tries to get the stored path, if none exists, scans the system
   * @returns The Claude path, or default if not found
   */
  public async getOrScanPath(): Promise<string> {
    // If we already have a path, return it
    if (this.claudePath) {
      return this.claudePath;
    }

    // Try to scan from system
    const scannedPath = await this.scanFromSystem();
    if (scannedPath) {
      await this.setPath(scannedPath);
      return scannedPath;
    }

    // Return default based on platform
    const defaultPath = process.platform === "win32" ? "claude.cmd" : "claude";
    console.log(`[ClaudePathManager] Using default path: ${defaultPath}`);
    return defaultPath;
  }

  /**
   * Clear the stored path (useful for testing)
   */
  public async clearPath(): Promise<void> {
    this.claudePath = null;
    await this.context.globalState.update("claudePath", undefined);
  }

  /**
   * Get the default Claude path based on platform
   * @returns The default Claude executable path for the current platform
   */
  public static getDefaultPath(): string {
    return process.platform === "win32" ? "claude.cmd" : "claude";
  }
}

/**
 * Get the Claude path manager instance
 * @param context - The extension context
 * @returns The ClaudePathManager instance
 */
export function getClaudePathManager(context: vscode.ExtensionContext): ClaudePathManager {
  return ClaudePathManager.getInstance(context);
}
