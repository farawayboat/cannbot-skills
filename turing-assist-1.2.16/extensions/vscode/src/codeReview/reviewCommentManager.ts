import { Telemetry } from 'core/util/posthog';
import * as fs from 'fs';
import * as path from 'path';
import * as vscode from 'vscode';
import { getAllCommentsWebviewContent } from './reviewCommentWebview';
import { logger } from "./utils/outputLogger";
import { ReviewComment } from './utils/reviewCommentInterfaces';
import { findLatestReviewFile, generateId, getDecorationColorByStatus } from './utils/reviewCommentUtils';

export class ReviewCommentManager {
    private static instance: ReviewCommentManager | null = null;
    
    private fileReviewMap: Map<string, string> = new Map();
    private webviewPanels: Map<string, vscode.WebviewPanel> = new Map();
    private commentDecorations: Map<string, vscode.TextEditorDecorationType[]> = new Map();
    private pendingComments: Map<string, ReviewComment[]> = new Map();
    private selectionListener: vscode.Disposable | undefined;
    private currentEditorPath: string | null = null;
    
    private constructor() {
    }
    
    public static getInstance(): ReviewCommentManager {
        if (!ReviewCommentManager.instance) {
            ReviewCommentManager.instance = new ReviewCommentManager();
        }
        return ReviewCommentManager.instance;
    }
    
    private loadCommentsFromJsonFile(jsonFilePath: string): ReviewComment[] {
        try {
            if (!fs.existsSync(jsonFilePath)) {
                return [];
            }

            const jsonContent = fs.readFileSync(jsonFilePath, 'utf-8');
            const rawData = JSON.parse(jsonContent);
            
            if (!Array.isArray(rawData)) {
                return [];
            }
            
            let hasChanges = false;
            const commentsWithId: ReviewComment[] = [];
            
            for (const comment of rawData) {
                const hasId = comment.id !== undefined;
                const hasStatus = comment.status !== undefined;
                
                const id = hasId ? comment.id : generateId();
                
                let status: 'accepted' | 'rejected' | 'pending' = 'pending';
                if (hasStatus && (comment.status === 'accepted' || comment.status === 'rejected' || comment.status === 'pending')) {
                    status = comment.status;
                }
                
                const reviewComment: ReviewComment = {
                    line: parseInt(comment.line) || comment.line,
                    review_comment: comment.review_comment,
                    severity: comment.severity,
                    categories: comment.categories,
                    id: id,
                    status: status
                };
                
                commentsWithId.push(reviewComment);
                
                if (!hasId || !hasStatus || (hasStatus && comment.status !== status)) {
                    hasChanges = true;
                    const index = rawData.indexOf(comment);
                    if (index !== -1) {
                        rawData[index] = {
                            ...comment,
                            id: id,
                            status: status
                        };
                    }
                }
            }
            
            if (hasChanges) {
                fs.writeFileSync(jsonFilePath, JSON.stringify(rawData, null, 2), 'utf-8');
                console.log(`已更新JSON文件，添加了ID和状态字段: ${jsonFilePath}`);
            }
            
            return commentsWithId;
        } catch (error) {
            console.error('从JSON文件加载评论失败:', error);
            return [];
        }
    }
    
    private updateJsonFileStatus(jsonFilePath: string, commentId: string, status: 'accepted' | 'rejected'): void {
        try {
            if (!fs.existsSync(jsonFilePath)) {
                return;
            }

            const jsonContent = fs.readFileSync(jsonFilePath, 'utf-8');
            const rawData = JSON.parse(jsonContent);
            
            if (Array.isArray(rawData)) {
                let foundIndex = -1;
                for (let i = 0; i < rawData.length; i++) {
                    const comment = rawData[i];
                    if (comment.id === commentId) {
                        foundIndex = i;
                        break;
                    }
                }
                
                if (foundIndex !== -1) {
                    rawData[foundIndex] = {
                        ...rawData[foundIndex],
                        status: status
                    };
                    
                    fs.writeFileSync(jsonFilePath, JSON.stringify(rawData, null, 2), 'utf-8');
                    console.log(`更新JSON文件: ${jsonFilePath}, 评论ID: ${commentId}, 状态: ${status}`);
                } else {
                    console.warn(`未在JSON文件中找到匹配的评论: 评论ID: ${commentId}`);
                }
            }
        } catch (error) {
            console.error('更新JSON文件状态失败:', error);
        }
    }

    public registerEditorActivationHandler(): void {
        vscode.window.onDidChangeActiveTextEditor((editor) => {
            if (editor && editor.document.uri.scheme === 'file') {
                this.refreshReviewForEditor(editor);
            }
        });
        
        this.selectionListener = vscode.window.onDidChangeTextEditorSelection((event) => {
            this.handleCursorMovement(event.textEditor, event.selections[0].active.line + 1);
        });
    }
    
    private handleCursorMovement(editor: vscode.TextEditor, line: number): void {
        const filePath = editor.document.uri.fsPath;
        
        if (filePath !== this.currentEditorPath) {
            return;
        }

        const jsonFilePath = this.fileReviewMap.get(filePath);
        if (!jsonFilePath) {
            return;
        }

        const comments = this.pendingComments.get(jsonFilePath);
        if (!comments) {
            return;
        }
        
        const comment = comments.find(c => c.line === line);
        if (comment) {
            this.highlightCommentInWebview(jsonFilePath, comment.id);
        }
    }
    
    private highlightCommentInWebview(jsonFilePath: string, commentId: string): void {
        const panel = this.webviewPanels.get(jsonFilePath);
        if (panel) {
            panel.webview.postMessage({
                command: 'highlightComment',
                commentId: commentId
            });
            if (!panel.visible) {
                panel.reveal(vscode.ViewColumn.Two, false);
            }
        }
    }
    
    private refreshReviewForEditor(editor: vscode.TextEditor): void {
        const filePath = editor.document.uri.fsPath;
        
        if (filePath !== this.currentEditorPath) {
            return;
        }
        
        const reviewFilePath = this.fileReviewMap.get(filePath);
        if (reviewFilePath && fs.existsSync(reviewFilePath)) {
            this.showReviewDecorations(editor, reviewFilePath, false);
        }
    }

    public showReviewInEditor(
        editor: vscode.TextEditor, 
        jsonFilePath: string,
        showNotification: boolean = true
    ): void {
        try {
            const editorFilePath = editor.document.uri.fsPath;
            
            const existingPanel = this.webviewPanels.get(jsonFilePath);
            if (existingPanel && this.currentEditorPath === editorFilePath) {
                existingPanel.reveal(vscode.ViewColumn.Two, false);
                if (showNotification) {
                    vscode.window.showInformationMessage(`已显示检视意见`);
                }
                return;
            }
            
            if (this.currentEditorPath) {
                this.clearReviewForFile(this.currentEditorPath);
            }

            this.commentDecorations.forEach((decorations) => {
                decorations.forEach(decorationType => decorationType.dispose());
            });
            this.commentDecorations.clear();
            
            // this.clearAllReviews();
            this.currentEditorPath = editorFilePath;
            
            if (!fs.existsSync(jsonFilePath)) {
                if (showNotification) {
                    vscode.window.showErrorMessage(`文件不存在: ${jsonFilePath}`);
                }
                this.currentEditorPath = null;
                return;
            }

            const commentsWithId: ReviewComment[] = this.loadCommentsFromJsonFile(jsonFilePath);
            
            if (commentsWithId.length === 0) {
                if (showNotification) {
                    vscode.window.showInformationMessage('该文件暂无检视意见');
                }
                return;
            }

            this.fileReviewMap.set(editorFilePath, jsonFilePath);
            this.pendingComments.set(jsonFilePath, commentsWithId);
            
            for (const comment of commentsWithId) {
                this.createCommentDecoration(editor, comment);
            }
            
            this.showAllCommentsWebview(jsonFilePath, commentsWithId, editorFilePath);
            
            if (showNotification) {
                const pendingCount = commentsWithId.filter(c => c.status === 'pending').length;
                vscode.window.showInformationMessage(`已显示 ${commentsWithId.length} 条检视意见 (${pendingCount} 条待处理)`);
            }
        } catch (error) {
            console.error('显示检视意见失败:', error);
            if (showNotification) {
                vscode.window.showErrorMessage('显示检视意见失败: ' + (error as Error).message);
            }
            this.currentEditorPath = null;
        }
    }

    private showReviewDecorations(
        editor: vscode.TextEditor, 
        jsonFilePath: string,
        showNotification: boolean = false
    ): void {
        try {
            if (!fs.existsSync(jsonFilePath)) {
                return;
            }

            const commentsWithId: ReviewComment[] = this.loadCommentsFromJsonFile(jsonFilePath);
            
            if (commentsWithId.length === 0) {
                return;
            }

            this.fileReviewMap.set(editor.document.uri.fsPath, jsonFilePath);
            this.pendingComments.set(jsonFilePath, commentsWithId);
            
            for (const comment of commentsWithId) {
                this.createCommentDecoration(editor, comment);
            }
        } catch (error) {
            console.error('显示检视装饰器失败:', error);
        }
    }

    private clearAllStateForFile(filePath: string, jsonFilePath: string): void {
        this.clearDecorationsForFile(filePath);
        
        const panel = this.webviewPanels.get(jsonFilePath);
        if (panel) {
            panel.dispose();
        }
        
        this.pendingComments.delete(jsonFilePath);
        this.fileReviewMap.delete(filePath);

        if (this.currentEditorPath === filePath) {
            this.currentEditorPath = null;
        }
    }

    private createCommentDecoration(editor: vscode.TextEditor, comment: ReviewComment): void {
        const lineNumber = comment.line - 1;
        
        if (lineNumber < 0 || lineNumber >= editor.document.lineCount) {
            console.warn(`行号 ${comment.line} 超出范围`);
            return;
        }

        const key = `${editor.document.uri.fsPath}_${comment.id}`;
        const existingDecorations = this.commentDecorations.get(key);
        if (existingDecorations) {
            existingDecorations.forEach(decorationType => decorationType.dispose());
        }

        const highlightColor = getDecorationColorByStatus(comment.status);
        const lineDecorationType = vscode.window.createTextEditorDecorationType({
            backgroundColor: highlightColor,
            border: `1px solid ${highlightColor.replace('0.1', '0.3')}`,
            borderRadius: '3px',
            isWholeLine: true,
            overviewRulerColor: highlightColor,
            overviewRulerLane: vscode.OverviewRulerLane.Left
        });

        const lineRange = editor.document.lineAt(lineNumber).range;
        const range = new vscode.Range(lineRange.start, lineRange.end);

        editor.setDecorations(lineDecorationType, [{
            range: range,
        }]);

        this.commentDecorations.set(key, [lineDecorationType]);
    }

    private showAllCommentsWebview(
        jsonFilePath: string, 
        comments: ReviewComment[], 
        sourceFilePath: string,
        highlightCommentId?: string
    ): void {
        const jsonFileName = path.basename(jsonFilePath, '.json');
        
        let panel: any = this.webviewPanels.get(jsonFilePath);
        if (panel) {
            panel.webview.html = getAllCommentsWebviewContent(
                jsonFileName, 
                comments, 
                sourceFilePath, 
                highlightCommentId
            );
            panel.reveal(vscode.ViewColumn.Two, false);
        } else {
            panel = vscode.window.createWebviewPanel(
                'reviewComments',
                `📋 代码检视意见`,
                vscode.ViewColumn.Two,
                {
                    enableScripts: true,
                    retainContextWhenHidden: true
                }
            );

            panel.webview.html = getAllCommentsWebviewContent(
                jsonFileName, 
                comments, 
                sourceFilePath, 
                highlightCommentId
            );
            
            panel.webview.onDidReceiveMessage(
                async (message: any) => {
                    switch (message.command) {
                        case 'accept':
                            await this.handleCommentAction(message.commentId, 'accept', sourceFilePath, jsonFilePath);
                            this.updateWebviewAfterAction(jsonFilePath, message.commentId, sourceFilePath, 'accepted');
                            Telemetry.capture(
                                "codeReview", 
                                {
                                    reviewReqCount: 0,
                                    allCommentCount: 0,
                                    accepted: 1,
                                    rejected: 0,
                                }, 
                                true
                            );
                            break;
                        case 'reject':
                            await this.handleCommentAction(message.commentId, 'reject', sourceFilePath, jsonFilePath);
                            this.updateWebviewAfterAction(jsonFilePath, message.commentId, sourceFilePath, 'rejected');
                            Telemetry.capture(
                                "codeReview", 
                                {
                                    reviewReqCount: 0,
                                    allCommentCount: 0,
                                    accepted: 0,
                                    rejected: 1,
                                }, 
                                true
                            );
                            break;
                        case 'close':
                            this.clearAllStateForFile(sourceFilePath, jsonFilePath);
                            this.currentEditorPath = null;
                            break;
                        case 'gotoLine':
                            this.gotoLineInEditor(sourceFilePath, message.line);
                            break;
                        case 'loaded':
                            if (message.highlightCommentId) {
                                panel.webview.postMessage({
                                    command: 'scrollToComment',
                                    commentId: message.highlightCommentId
                                });
                            }
                            break;
                    }
                },
                undefined,
                []
            );

            panel.onDidDispose(() => {
                this.clearAllStateForFile(sourceFilePath, jsonFilePath);
                this.commentDecorations.forEach((decorations, key) => {
                    if (key.startsWith(sourceFilePath)) {
                        decorations.forEach(decorationType => decorationType.dispose());
                        this.commentDecorations.delete(key);
                    }
                });
                this.webviewPanels.delete(jsonFilePath);
                this.pendingComments.delete(jsonFilePath);
                this.fileReviewMap.delete(sourceFilePath);
                this.currentEditorPath = null;
            });

            this.webviewPanels.set(jsonFilePath, panel);
            panel.reveal(vscode.ViewColumn.Two, false);
        }

        
    }

    private async gotoLineInEditor(filePath: string, line: number): Promise<void> {
        try {
            let document: vscode.TextDocument;
            const existingDocuments = vscode.workspace.textDocuments.filter(
                doc => doc.uri.fsPath === filePath
            );
            
            if (existingDocuments.length > 0) {
                document = existingDocuments[0];
            } else {
                document = await vscode.workspace.openTextDocument(filePath);
            }
            
            const editor = await vscode.window.showTextDocument(
                document, 
                { preview: false, viewColumn: vscode.ViewColumn.One }
            );
            
            const position = new vscode.Position(line - 1, 0);
            editor.selection = new vscode.Selection(position, position);
            editor.revealRange(
                new vscode.Range(position, position),
                vscode.TextEditorRevealType.InCenter
            );
            
            const decorationType = vscode.window.createTextEditorDecorationType({
                backgroundColor: 'rgba(255, 255, 0, 0.1)',
                isWholeLine: true
            });
            
            editor.setDecorations(decorationType, [{
                range: new vscode.Range(position, position)
            }]);
            
            setTimeout(() => {
                decorationType.dispose();
            }, 500);
            
        } catch (error) {
            console.error('跳转到指定行失败:', error);
            vscode.window.showErrorMessage(`跳转到第 ${line} 行失败: ${(error as Error).message}`);
        }
    }

    private async handleCommentAction(
        commentId: string, 
        action: 'accept' | 'reject', 
        sourceFilePath: string,
        jsonFilePath: string
    ): Promise<void> {
        try {
            const comments = this.pendingComments.get(jsonFilePath);
            if (comments) {
                const comment = comments.find(c => c.id === commentId);
                if (comment) {
                    const key = `${sourceFilePath}_${commentId}`;
                    const decorationTypes = this.commentDecorations.get(key);
                    if (decorationTypes) {
                        decorationTypes.forEach(decorationType => decorationType.dispose());
                        this.commentDecorations.delete(key);
                    }

                    const actionText = action === 'accept' ? '接受' : '拒绝';
                    vscode.window.showInformationMessage(
                        `已${actionText}第 ${comment.line} 行的检视意见`
                    );

                    // logger.info(`文件: ${sourceFilePath}, 行号: ${comment.line}, 操作: ${action}`);
                    
                    this.updateJsonFileStatus(jsonFilePath, commentId, action === 'accept' ? 'accepted' : 'rejected');
                    
                    await this.saveCommentAction(comment, action, sourceFilePath);
                }
            }
        } catch (error) {
            console.error('处理评论操作失败:', error);
            vscode.window.showErrorMessage(`操作失败: ${(error as Error).message}`);
        }
    }

    private updateWebviewAfterAction(
        jsonFilePath: string, 
        commentId: string, 
        sourceFilePath: string,
        status: 'accepted' | 'rejected'
    ): void {
        const panel = this.webviewPanels.get(jsonFilePath);
        if (!panel) return;

        const comments = this.pendingComments.get(jsonFilePath);
        if (comments) {
            const updatedComments = comments.map(comment => {
                if (comment.id === commentId) {
                    return { ...comment, status };
                }
                return comment;
            }) as ReviewComment[];
            
            this.pendingComments.set(jsonFilePath, updatedComments);
            
            const editor = vscode.window.activeTextEditor;
            if (editor && editor.document.uri.fsPath === sourceFilePath) {
                const comment = updatedComments.find(c => c.id === commentId);
                if (comment) {
                    this.createCommentDecoration(editor, comment);
                }
            }
            
            const jsonFileName = path.basename(jsonFilePath, '.json');
            panel.webview.html = getAllCommentsWebviewContent(jsonFileName, updatedComments, sourceFilePath);
            
            const allProcessed = updatedComments.every(c => c.status === 'accepted' || c.status === 'rejected');
            if (allProcessed) {
                vscode.window.showInformationMessage('所有检视意见已处理完成');
            }
        }
    }

    private async saveCommentAction(
        comment: ReviewComment, 
        action: 'accept' | 'reject', 
        filePath: string
    ): Promise<void> {
        const config = vscode.workspace.getConfiguration('codeReview');
        const autoSaveActions = config.get<boolean>('autoSaveActions', true);
        
        if (!autoSaveActions) {
            return;
        }

        const actionRecord = {
            commentId: comment.id,
            line: comment.line,
            action: action,
            timestamp: new Date().toISOString(),
            filePath: filePath,
            comment: comment.review_comment.substring(0, 200)
        };

        const workspaceFolders = vscode.workspace.workspaceFolders;
        if (workspaceFolders) {
            const workspacePath = workspaceFolders[0].uri.fsPath;
            const reviewActionsPath = path.join(workspacePath, '.vscode', 'review-actions.json');
            
            const dirPath = path.dirname(reviewActionsPath);
            if (!fs.existsSync(dirPath)) {
                fs.mkdirSync(dirPath, { recursive: true });
            }

            let actions: any[] = [];
            if (fs.existsSync(reviewActionsPath)) {
                try {
                    const content = await fs.promises.readFile(reviewActionsPath, 'utf-8');
                    actions = JSON.parse(content);
                } catch (error) {
                    console.error('读取操作记录失败:', error);
                }
            }

            actions.push(actionRecord);

            await fs.promises.writeFile(
                reviewActionsPath, 
                JSON.stringify(actions, null, 2),
                'utf-8'
            );
        }
    }

    private clearDecorationsForFile(filePath: string): void {
        for (const [key, decorationTypes] of this.commentDecorations.entries()) {
            if (key.startsWith(filePath)) {
                decorationTypes.forEach(decorationType => decorationType.dispose());
                this.commentDecorations.delete(key);
            }
        }
    }

    public showReviewDisplay(editor: vscode.TextEditor, uri: vscode.Uri): void {
        try {
            const editorFilePath = editor.document.fileName;
            const uriFilePath = uri.fsPath;

            logger.info(`📄 显示检视意见...`);

            const editorFileName = path.basename(editorFilePath);
            const baseFileName = editorFileName.replace(".", "-");
            const savedPath = path.resolve(path.dirname(editorFilePath), "out");

            const latestReviewFile = findLatestReviewFile(baseFileName, savedPath);

            if (latestReviewFile) {
                this.showReviewInEditor(editor, latestReviewFile, true);
            } else {
                vscode.window.showInformationMessage('该文件暂无检视意见，请先进行检视!');
            }
            
        } catch (error) {
            console.error('显示检视意见失败:', error);
            vscode.window.showErrorMessage('显示检视意见失败');
        }
    }

    // public clearReviewForFile(filePath: string): void {
    //     const jsonFilePath = this.fileReviewMap.get(filePath);
    //     if (jsonFilePath) {
    //         this.clearAllStateForFile(filePath, jsonFilePath);
    //         this.currentEditorPath = null;
    //     }
    // }

    public clearReviewForFile(filePath: string): void {
        const jsonFilePath = this.fileReviewMap.get(filePath);
        if (jsonFilePath) {
            this.clearAllStateForFile(filePath, jsonFilePath);
        }
        
        this.commentDecorations.forEach((decorations, key) => {
            if (key.startsWith(filePath)) {
                decorations.forEach(decorationType => decorationType.dispose());
                this.commentDecorations.delete(key);
            }
        });
    }
    
    public clearAllReviews(): void {
        if (this.selectionListener) {
            this.selectionListener.dispose();
            this.selectionListener = undefined;
        }

        this.commentDecorations.forEach((decorations) => {
            decorations.forEach(decorationType => decorationType.dispose());
        });
        this.commentDecorations.clear();

        this.webviewPanels.forEach((panel) => {
            panel.dispose();
        });
        this.webviewPanels.clear();

        this.fileReviewMap.clear();
        this.pendingComments.clear();
        this.currentEditorPath = null;
        
        // for (const [filePath, jsonFilePath] of this.fileReviewMap.entries()) {
        //     this.clearAllStateForFile(filePath, jsonFilePath);
        // }
        
        // this.fileReviewMap.clear();
        // this.pendingComments.clear();
        // this.webviewPanels.clear();
        // this.commentDecorations.clear();
        // this.currentEditorPath = null;
    }
    
    public getFilesWithReviews(): string[] {
        return Array.from(this.fileReviewMap.keys());
    }
}