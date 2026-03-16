// 日志存储

import { join } from 'path';
import { getInstallationPathSync } from '../../utils/configuration';


const log4js = require('log4js');

const configFolder: string = getInstallationPathSync();
const levels = {
    trace: log4js.levels.TRACE, // 固定常量
    debug: log4js.levels.DEBUG,
    info: log4js.levels.INFO,
    warn: log4js.levels.WARN,
    error: log4js.levels.ERROR,
    fatal: log4js.levels.FATAL,
};
try {
    log4js.configure({
        // 设置追加器
        appenders: {
            console: { type: 'stdout' }, // 追加器1
            info: {
                // 追加器2
                type: 'dateFile',
                filename: join(configFolder, 'ut-logs/all-logs.log'),
                maxLogSize: 1024 * 1024 * 5, // 10MB单个文件
                compress: true, // 是否压缩文件
                backups: 10, // 保留的备份文件数量
                numBackups: 7, // 保留7天的日志
                keepFileExt: true, // 滚动时默认保留文件扩展名
            },
            error: {
                // 追加器3
                type: 'dateFile',
                filename: join(configFolder, 'ut-logs/error.log'),
                pattern: 'yyyy-MM-dd.log',
                alwaysIncludePattern: true, // 设置文件名为 filename + pattern
                maxLogSize: 1024 * 1024 * 5, // 10MB单个文件
                compress: true, // 是否压缩文件
                backups: 10, // 保留的备份文件数量
                numBackups: 7, // 保留7天的日志
                keepFileExt: true, // 滚动时默认保留文件扩展名
            },
        },
        // 指定哪些追加器可以输出来
        categories: {
            default: { appenders: ['console'], level: 'debug' },
            info: {
                appenders: ['info', 'console'],
                level: 'info',
            },
            error: {
                appenders: ['error', 'console'],
                level: 'error',                
            },
        },
    });
} catch (error) {
    console.log(error);
}

/**
 * 日志输出， level为debug
 * @param {string} content
 */
export function debug (content: any) {
    let logger = log4js.getLogger();
    logger.level = levels.debug;
    logger.debug(content);
}

/**
 * 日志输出， level为error
 * @param {string} logStr
 */
export function error(logStr: any) {
    let logger = log4js.getLogger('error');
    logger.level = levels.info;
    logger.error(logStr);
}

/**
 * 日志输出， level为info
 * @param {string} logStr
 */
export function info(logStr: any) {
    let logger = log4js.getLogger('info');
    logger.level = levels.info;
    logger.info(logStr);
}
