import { ReviewComment } from './utils/reviewCommentInterfaces';

function getEmbeddedHtmlTemplate(): string {
    return `<!DOCTYPE html>
<html lang="zh-CN">
<head>
    <meta charset="UTF-8">
    <meta name="viewport" content="width=device-width, initial-scale=1.0">
    <title>检视意见</title>
    <style>
        body {
            padding: 20px;
            font-family: var(--vscode-font-family);
            color: var(--vscode-editor-foreground);
            background-color: var(--vscode-editor-background);
            overflow-x: hidden;
        }
        
        .header {
            display: flex;
            justify-content: space-between;
            align-items: center;
            margin-bottom: 20px;
            padding-bottom: 15px;
            border-bottom: 2px solid var(--vscode-panel-border);
        }
        
        .title {
            font-size: 20px;
            font-weight: bold;
            color: var(--vscode-textLink-foreground);
        }
        
        .stats {
            background-color: var(--vscode-badge-background);
            color: var(--vscode-badge-foreground);
            padding: 8px 15px;
            border-radius: 4px;
            font-size: 14px;
            display: flex;
            gap: 10px;
        }
        
        .stat-item {
            display: flex;
            align-items: center;
            gap: 4px;
        }
        
        .stat-count {
            font-weight: bold;
        }
        
        .comment-block {
            background-color: rgba(232, 230, 229, 0.02);
            border: 1px solid rgba(144, 238, 144, 0.3);
            border-radius: 6px;
            padding: 15px;
            margin-bottom: 20px;
            transition: all 0.3s ease;
            cursor: default;
        }
        
        .comment-block.accepted,
        .comment-block.rejected {
            background-color: rgba(128, 128, 128, 0.05);
            border-color: rgba(128, 128, 128, 0.3);
        }
        
        .comment-block.highlighted-comment {
            background-color: rgba(255, 255, 0, 0.05);
            border: 2px solid #ffcc00;
            animation: pulse 2s infinite;
        }
        
        @keyframes pulse {
            0% { border-color: #ffcc00; }
            50% { border-color: #ff9900; }
            100% { border-color: #ffcc00; }
        }
        
        .comment-header {
            display: flex;
            justify-content: space-between;
            align-items: center;
            margin-bottom: 12px;
            padding-bottom: 8px;
            border-bottom: 1px solid rgba(144, 238, 144, 0.2);
        }

        .comment-block.accepted .comment-header,
        .comment-block.rejected .comment-header {
            border-bottom: 1px solid rgba(128, 128, 128, 0.2);
        }
        
        .comment-title {
            font-size: 16px;
            font-weight: bold;
            color: var(--vscode-textLink-foreground);
            cursor: pointer;
            display: flex;
            align-items: center;
            gap: 8px;
        }

        .comment-block.accepted .comment-title,
        .comment-block.rejected .comment-title {
            color: #888888;
        }
        
        .goto-icon {
            font-size: 12px;
            opacity: 0.7;
            transition: opacity 0.2s;
        }
        
        .status-badge {
            padding: 2px 8px;
            border-radius: 3px;
            font-size: 12px;
            font-weight: bold;
            margin-left: 8px;
        }
        
        .status-badge.accepted,
        .status-badge.rejected {
            background-color: rgba(128, 128, 128, 0.2);
            color: #888888;
        }
        
        .line-number {
            background-color: var(--vscode-badge-background);
            color: var(--vscode-badge-foreground);
            padding: 2px 10px;
            border-radius: 3px;
            font-size: 12px;
            font-weight: bold;
        }

        .comment-block.accepted .line-number,
        .comment-block.rejected .line-number {
            background-color: rgba(128, 128, 128, 0.2);
            color: #888888;
        }
        
        .comment-meta {
            display: flex;
            gap: 10px;
            margin-bottom: 10px;
        }
        
        .severity {
            padding: 2px 8px;
            border-radius: 3px;
            font-size: 12px;
            font-weight: bold;
        }
        
        .severity-致命 {
            background-color: rgba(255, 0, 0, 0.2);
            color: #dc3545;
        }
        
        .severity-严重 {
            background-color: rgba(255, 165, 0, 0.2);
            color: #fd7e14;
        }
        
        .severity-一般 {
            background-color: rgba(0, 123, 255, 0.2);
            color: #007bff;
        }
        
        .category {
            background-color: rgba(108, 117, 125, 0.2);
            color: #6c757d;
            padding: 2px 8px;
            border-radius: 3px;
            font-size: 12px;
        }

        .comment-block.accepted .severity,
        .comment-block.accepted .category,
        .comment-block.rejected .severity,
        .comment-block.rejected .category {
            background-color: rgba(128, 128, 128, 0.2);
            color: #888888;
        }
        
        .comment-content {
            line-height: 1.5;
            font-family: var(--vscode-editor-font-family);
            margin-bottom: 15px;
            padding: 10px;
            background-color: rgba(144, 238, 144, 0.05);
            border-radius: 4px;
            border-left: 3px solid rgba(144, 238, 144, 0.5);
        }

        .comment-block.accepted .comment-content,
        .comment-block.rejected .comment-content {
            background-color: rgba(128, 128, 128, 0.05);
            border-left-color: rgba(128, 128, 128, 0.3);
            color: #888888;
        }
        
        .button-container {
            display: flex;
            justify-content: flex-end;
            gap: 10px;
        }
        
        .action-button {
            padding: 8px 16px;
            border: none;
            border-radius: 3px;
            cursor: pointer;
            font-weight: bold;
            font-size: 13px;
            transition: all 0.2s;
            min-width: 80px;
        }
        
        .action-button:hover {
            transform: translateY(-1px);
            box-shadow: 0 2px 5px rgba(0, 0, 0, 0.2);
        }
        
        .accept-button {
            background-color: #28a745;
            color: white;
        }
        
        .reject-button {
            background-color: #dc3545;
            color: white;
        }
        
        .no-comments {
            text-align: center;
            padding: 40px;
            color: var(--vscode-foreground);
            font-style: italic;
        }
        
        .global-actions {
            display: flex;
            justify-content: center;
            gap: 15px;
            margin-top: 30px;
            padding-top: 20px;
            border-top: 1px solid var(--vscode-panel-border);
        }
        
        .global-action-button {
            padding: 10px 20px;
            border: none;
            border-radius: 4px;
            cursor: pointer;
            font-weight: bold;
            font-size: 14px;
        }
        
        .accept-all-button {
            background-color: #28a745;
            color: white;
        }
        
        .reject-all-button {
            background-color: #dc3545;
            color: white;
        }
    </style>
</head>
<body>
    <div class="header">
        <div class="title">
            检视意见 ({{jsonFileName}})
        </div>
        <div class="stats">
            <div class="stat-item">
                <span>总计:</span>
                <span class="stat-count">{{totalComments}}</span>
            </div>
            <div class="stat-item">
                <span>待处理:</span>
                <span class="stat-count">{{pendingCount}}</span>
            </div>
            <div class="stat-item">
                <span>已接受:</span>
                <span class="stat-count">{{acceptedCount}}</span>
            </div>
            <div class="stat-item">
                <span>已拒绝:</span>
                <span class="stat-count">{{rejectedCount}}</span>
            </div>
        </div>
    </div>
    
    {{commentsHtml}}
    
    <script>
        const vscode = acquireVsCodeApi();
        
        window.addEventListener('DOMContentLoaded', () => {
            const urlParams = new URLSearchParams(window.location.search);
            const highlightCommentId = urlParams.get('highlight');
            
            vscode.postMessage({ 
                command: 'loaded',
                highlightCommentId: highlightCommentId
            });
            
            if (highlightCommentId) {
                setTimeout(() => {
                    scrollToComment(highlightCommentId);
                }, 200);
            }
        });
        
        function handleAccept(commentId, event) {
            if (event) event.stopPropagation();
            vscode.postMessage({ 
                command: 'accept', 
                commentId: commentId 
            });
        }
        
        function handleReject(commentId, event) {
            if (event) event.stopPropagation();
            vscode.postMessage({ 
                command: 'reject', 
                commentId: commentId 
            });
        }
        
        function handleGotoLine(line) {
            vscode.postMessage({ 
                command: 'gotoLine', 
                line: line 
            });
        }
        
        function handleClose() {
            vscode.postMessage({ command: 'close' });
        }
        
        function scrollToComment(commentId) {
            const commentElement = document.getElementById('comment-' + commentId);
            if (commentElement) {
                commentElement.scrollIntoView({ behavior: 'smooth', block: 'center' });
                commentElement.classList.add('highlighted-comment');
                setTimeout(() => {
                    commentElement.classList.remove('highlighted-comment');
                }, 500);
            }
        }
        
        window.addEventListener('message', event => {
            const message = event.data;
            switch (message.command) {
                case 'scrollToComment':
                case 'highlightComment':
                    scrollToComment(message.commentId);
                    break;
            }
        });
    </script>
</body>
</html>`;
}

function generateCommentHtml(comment: ReviewComment, highlightCommentId?: string): string {
    const isHighlighted = comment.id === highlightCommentId;
    const highlightClass = isHighlighted ? 'highlighted-comment' : '';
    
    let statusBadge = '';
    let actionButtons = '';
    
    if (comment.status === 'accepted') {
        statusBadge = '<span class="status-badge accepted">✅ 已接受</span>';
    } else if (comment.status === 'rejected') {
        statusBadge = '<span class="status-badge rejected">❌ 已拒绝</span>';
    } else {
        actionButtons = `
        <div class="button-container">
            <button class="action-button accept-button" onclick="handleAccept('${comment.id}', event)">
                接受
            </button>
            <button class="action-button reject-button" onclick="handleReject('${comment.id}', event)">
                拒绝
            </button>
        </div>
        `;
    }
    
    let additionalInfo = '';
    if (comment.severity || comment.categories) {
        additionalInfo = '<div class="comment-meta">';
        if (comment.severity) {
            additionalInfo += `<span class="severity severity-${comment.severity.toLowerCase()}">${comment.severity}</span>`;
        }
        if (comment.categories) {
            additionalInfo += `<span class="category">${comment.categories}</span>`;
        }
        additionalInfo += '</div>';
    }
    
    return `
    <div class="comment-block ${highlightClass} ${comment.status}" data-comment-id="${comment.id}" id="comment-${comment.id}">
        <div class="comment-header">
            <div class="comment-title" onclick="handleGotoLine(${comment.line})">
                第 ${comment.line} 行
                <span class="goto-icon" title="跳转到代码行">↗</span>
                ${statusBadge}
            </div>
            <div class="line-number">${comment.line}</div>
        </div>
        
        ${additionalInfo}
        
        <div class="comment-content">
            ${comment.review_comment.replace(/\n/g, '<br>')}
        </div>
        
        ${actionButtons}
    </div>
    `;
}

export function getAllCommentsWebviewContent(
    jsonFileName: string, 
    comments: ReviewComment[], 
    sourceFilePath: string,
    highlightCommentId?: string
): string {
    const sortedComments = [...comments].sort((a, b) => a.line - b.line);
    
    const commentsHtml = sortedComments.length > 0 
        ? sortedComments.map(comment => generateCommentHtml(comment, highlightCommentId)).join('')
        : '<div class="no-comments">暂无检视意见</div>';
    
    const totalComments = sortedComments.length;
    const pendingCount = sortedComments.filter(c => c.status === 'pending').length;
    const acceptedCount = sortedComments.filter(c => c.status === 'accepted').length;
    const rejectedCount = sortedComments.filter(c => c.status === 'rejected').length;
    
    let html = getEmbeddedHtmlTemplate();
    
    html = html.replace('{{jsonFileName}}', jsonFileName);
    html = html.replace('{{totalComments}}', totalComments.toString());
    html = html.replace('{{pendingCount}}', pendingCount.toString());
    html = html.replace('{{acceptedCount}}', acceptedCount.toString());
    html = html.replace('{{rejectedCount}}', rejectedCount.toString());
    html = html.replace('{{commentsHtml}}', commentsHtml);
    
    return html;
}