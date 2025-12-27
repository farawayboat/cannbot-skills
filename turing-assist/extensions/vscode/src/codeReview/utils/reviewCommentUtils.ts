import * as fs from 'fs';
import * as path from 'path';
import * as vscode from 'vscode';

export function generateId(): string {
    return Date.now().toString(36) + Math.random().toString(36).substr(2);
}

export function getDecorationColorByStatus(status?: string): string {
    switch (status) {
        case 'accepted':
            return 'rgba(0, 230, 0, 0.05)';
        case 'rejected':
            return 'rgba(230, 0, 0, 0.05)';
        default:
            const config = vscode.workspace.getConfiguration('codeReview');
            return config.get<string>('highlightColor', 'rgba(235, 235, 144, 0.05)');
    }
}

export function findLatestReviewFile(baseFileName: string, savedPath: string): string | null {
    try {
        if (!fs.existsSync(savedPath)) {
            return null;
        }
        
        const files = fs.readdirSync(savedPath);
        
        const escapedBaseName = baseFileName.replace(/[.*+?^${}()|[\]\\]/g, '\\$&');
        const pattern = new RegExp(`^${escapedBaseName}_\\d+\\.json$`);
        const matchingFiles = files.filter(file => pattern.test(file));
        
        if (matchingFiles.length === 0) {
            return null;
        }
        
        const filesWithTime = matchingFiles.map(file => {
            const match = file.match(/_(\d+)\.json$/);
            const timestamp = match ? parseInt(match[1], 10) : 0;
            return {
                filename: file,
                timestamp,
                fullPath: path.join(savedPath, file)
            };
        });
        
        filesWithTime.sort((a, b) => b.timestamp - a.timestamp);
        
        return filesWithTime[0].fullPath;
        
    } catch (error) {
        console.error('查找检视文件失败:', error);
        return null;
    }
}