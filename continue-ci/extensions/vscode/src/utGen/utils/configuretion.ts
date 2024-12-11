import * as vscode from "vscode";
import { join } from 'path';
import { platform } from 'os';

let platformInfo = ''
let defaultPath = '';
let realPath = getRealPath();

if (platform() === 'linux') {
    platformInfo = 'Linux';
    defaultPath = '~/UTGen';
} else if (platform().indexOf('win') !== -1) {
    platformInfo = 'Windows';
    defaultPath = 'D:\\UTGen';
} else {
    platformInfo = platform();
    vscode.window.showErrorMessage('Platform not supported.');
}

function getRealPath(pathname: any = '') {
    if (pathname.startsWith('~')) {
        // 将字符串首部的 ~ 替换为用户主目录
        const userProfile = process.env.HOME || process.env.USERRPROFILE;
        if (!userProfile) {
            return pathname;
        }
        return join(userProfile, pathname.slice(1, pathname.length));
    }
    return pathname;
}

export function getInstallationPathSync() {
    const configFolder = platformInfo === 'linux' && realPath.includes('\\') ? defaultPath : realPath || defaultPath;
    return configFolder;
}