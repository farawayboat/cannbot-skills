/**
 * User Label Helper
 *
 * 统一获取和发送用户标签的工具函数
 *
 * @module webview/utils/userLabelHelper
 */

import * as vscode from "vscode";

/**
 * 获取用户标签
 * 首先尝试从 session 获取，如果没有获取到则从 SharedStateManager 获取
 */
export async function getUserLabel(): Promise<string | undefined> {
    let userLabel: string | undefined;

    // 首先尝试从 session 获取
    try {
        const sessionInfo = (await vscode.commands.executeCommand(
            "cann-assist.getSessionInfo",
        )) as any;

        if (sessionInfo?.account?.label) {
            userLabel = sessionInfo.account.label;
            console.log("[UserLabelHelper] User label from sessionInfo:", userLabel);
        }
    } catch (e) {
        console.warn("[UserLabelHelper] Failed to get session info:", e);
    }

    // 如果 session 没有获取到，尝试从 SharedStateManager 获取
    if (!userLabel) {
        try {
            const loginInfo = (await vscode.commands.executeCommand(
                "cann-assist.getLoginInfo",
            )) as any;
            if (loginInfo?.username) {
                userLabel = loginInfo.username;
                console.log("[UserLabelHelper] User label from SharedStateManager:", userLabel);
            }
        } catch (e) {
            console.warn("[UserLabelHelper] Failed to get login info from SharedStateManager:", e);
        }
    }

    return userLabel;
}

/**
 * 发送用户标签到前端的消息接口
 */
export interface MessageSender {
    postMessage: (message: unknown) => void;
}

/**
 * 获取用户标签并发送到前端
 */
export async function fetchAndSendUserLabel(sender: MessageSender): Promise<void> {
    try {
        const userLabel = await getUserLabel();

        if (userLabel) {
            sender.postMessage({
                type: "accountInfo",
                account: {
                    label: userLabel,
                },
            });
            console.log("[UserLabelHelper] User label sent:", userLabel);
        } else {
            console.log("[UserLabelHelper] No user label found");
        }
    } catch (e) {
        console.warn("[UserLabelHelper] Failed to send user label:", e);
    }
}
