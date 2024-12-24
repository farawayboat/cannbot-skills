import { commands, workspace, window } from 'vscode';
import { platform } from 'node:os';
import { join } from 'path';
import { existsSync } from 'fs';
import * as os from 'os';

let platformInfo = '';
let defaultPath = '';
let configPath = workspace.getConfiguration('UTGen').get('installationPath');

if (platform() === 'linux') {
  platformInfo = 'Linux';
  defaultPath = '~/UTGen';
} else if (platform().indexOf('win') !== -1) {
  platformInfo = 'Windows';
  if (existsSync('D:\\')) {
    defaultPath = 'D:\\UTGen';
  } else {
    defaultPath = join(os.homedir(), '.UTGen');
  }
} else {
  platformInfo = platform();
  window.showErrorMessage('Platform not supported.');
}

function getRealPath(pathname: any = '') {
  if (pathname.startsWith('~')) {
    const userProfile = process.env.HOME || process.env.USERPROFILE;
    if (!userProfile) {
      return pathname;
    }
    return join(userProfile, pathname.slice(1, pathname.length));
  } else {
    return pathname;
  }
}

function refreshConfiguration() {
  configPath = workspace.getConfiguration('UTGen').get('installationPath');
  if (!configPath) {
    configPath = defaultPath;
    workspace.getConfiguration('UTGen').update('installationPath', defaultPath, true);
  }
  configuration.configPath = configPath;
  configuration.realPath = getRealPath(configuration.configPath);
}

export const configuration = {
  platformInfo,
  configPath,
  realPath: getRealPath(configPath),
  defaultPath: getRealPath(defaultPath),
  refresh: refreshConfiguration,
}

export async function getInstallationPath() {
  return new Promise((resolve) => {
    commands.executeCommand('UTGen.getInstallationPath', (configuration: any) => {
      const { realPath, defaultPath, platform } = configuration;
      const configFolder = platform === 'Linux' && realPath.includes('\\')
        ? defaultPath : realPath || defaultPath;
      resolve(configFolder);
    })
  })
}

export function getInstallationPathSync() {
  const { realPath, defaultPath, platformInfo } = configuration;
  const configFolder = platformInfo === 'Linux' && realPath.includes('\\')
    ? defaultPath : realPath || defaultPath;
  return configFolder;
}