import * as fs from 'fs';
import { WeCodeEx } from './wecodeEx';
import * as child_process from 'child_process';
const sha256 = require('js-sha256');


export function mkdirRecursive(diretory: string): void {
    if (!fs.existsSync(diretory)) {
        fs.mkdirSync(diretory, { recursive: true });
    }
}

/**
 * 给目录添加权限
 * @param absDirPath 目标目录路劲
 * @param rightLevel 赋权级别， 默认+x
 */
export function chmodDir(absDirPath: string, rightLevel: string = '755') {
    if (!WeCodeEx.isLinux || !fs.existsSync(absDirPath)) {
        return ;
    }
    child_process.execSync(`chmod -R ${rightLevel} ${absDirPath}`);
}

export async function getHash(fileData: string): Promise<string> {
    const hash = sha256(fileData);
    return hash;
}