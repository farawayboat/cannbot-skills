import * as os from 'os';
import * as vscode from "vscode";

export class WeCodeExs {
  public static extensionPath: string;
  public static isLinux: boolean = false;
  public static isArm64: boolean = false;
  public static context: vscode.ExtensionContext;
  public static currentUser: string;
  public static views: any[] = [];
  public static outputChannel: any;

  public static async InitWeCode(context: vscode.ExtensionContext) {
    this.context = context;
    this.extensionPath = context.extensionPath;
    this.currentUser = os.userInfo().username;
    if (os.platform() === 'linux') {
      this.isLinux = true;
      this.isArm64 = os.arch().toLowerCase() === 'arm64';
    }
    this.outputChannel = vscode.window.createOutputChannel('docCheck');
  }
}

export class ContextHandlers {
  static getContext(key: string) {
    vscode.commands.executeCommand('getContext', key);
  }

  static setContext(key: string, value: any) {
    vscode.commands.executeCommand('setContext', key, value);
  }
}