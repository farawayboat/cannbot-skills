/**
 * OpenCode Connection Settings Modal
 *
 * OpenCode 服务器连接配置界面
 * 用户可以配置服务器 URL、认证信息等
 *
 * @module components/Modals/OpenCodeConnectionModal
 */

import React, { useState, useEffect } from "react";
import { X, Server, Lock, Check, AlertCircle } from "lucide-react";
import { SessionMode } from "../../../shared/types/session";
import { cn } from "../../../shared/utils/cn";

// ============================================================================
// Types
// ============================================================================

export interface ConnectionConfig {
    url: string;
    authRequired: boolean;
    username?: string;
    password?: string;
}

export interface OpenCodeConnectionModalProps {
    /** 是否显示 */
    isOpen: boolean;
    /** 关闭回调 */
    onClose: () => void;
    /** 保存配置回调 */
    onSave: (config: ConnectionConfig) => void;
    /** 当前配置 */
    currentConfig?: ConnectionConfig;
    /** 测试连接回调 */
    onTest?: (config: ConnectionConfig) => Promise<boolean>;
}

// ============================================================================
// Sub-Components
// ============================================================================

interface InputFieldProps {
    label: string;
    type?: string;
    value: string;
    onChange: (value: string) => void;
    placeholder?: string;
    disabled?: boolean;
    error?: string;
    required?: boolean;
}

const InputField: React.FC<InputFieldProps> = ({
    label,
    type = "text",
    value,
    onChange,
    placeholder,
    disabled = false,
    error,
    required = false,
}) => {
    return (
        <div>
            <label className="block text-sm font-medium mb-1.5">
                {label}
                {required && <span className="text-red-500 ml-1">*</span>}
            </label>
            <input
                type={type}
                value={value}
                onChange={(e) => onChange(e.target.value)}
                placeholder={placeholder}
                disabled={disabled}
                className={cn(
                    "w-full px-3 py-2 rounded-lg",
                    "bg-background",
                    "border border-input",
                    "text-sm text-foreground",
                    "focus:outline-none focus:ring-2 focus:ring-ring",
                    "disabled:opacity-50 disabled:cursor-not-allowed",
                    error && "border-red-500",
                )}
            />
            {error && (
                <div className="flex items-center gap-1 mt-1 text-xs text-red-500">
                    <AlertCircle className="w-3 h-3" />
                    <span>{error}</span>
                </div>
            )}
        </div>
    );
};

// ============================================================================
// Main Component
// ============================================================================

export const OpenCodeConnectionModal: React.FC<OpenCodeConnectionModalProps> = ({
    isOpen,
    onClose,
    onSave,
    currentConfig,
    onTest,
}) => {
    const [config, setConfig] = useState<ConnectionConfig>({
        url: currentConfig?.url || "http://localhost:3100",
        authRequired: currentConfig?.authRequired || false,
        username: currentConfig?.username || "",
        password: currentConfig?.password || "",
    });

    const [errors, setErrors] = useState<Record<string, string>>({});
    const [isTesting, setIsTesting] = useState(false);
    const [testResult, setTestResult] = useState<{ success: boolean; message?: string } | null>(null);

    // 重置状态当对话框打开时
    useEffect(() => {
        if (isOpen && currentConfig) {
            setConfig(currentConfig);
        }
    }, [isOpen, currentConfig]);

    const validateConfig = (): boolean => {
        const newErrors: Record<string, string> = {};

        if (!config.url.trim()) {
            newErrors.url = "服务器 URL 不能为空";
        } else {
            try {
                new URL(config.url);
            } catch {
                newErrors.url = "请输入有效的 URL";
            }
        }

        if (config.authRequired) {
            if (!config.username?.trim()) {
                newErrors.username = "用户名不能为空";
            }
            if (!config.password?.trim()) {
                newErrors.password = "密码不能为空";
            }
        }

        setErrors(newErrors);
        return Object.keys(newErrors).length === 0;
    };

    const handleTest = async () => {
        if (!validateConfig()) {
            return;
        }

        if (!onTest) {
            return;
        }

        setIsTesting(true);
        setTestResult(null);

        try {
            const success = await onTest(config);
            setTestResult({
                success,
                message: success ? "连接成功！" : "连接失败，请检查配置",
            });
        } catch (error) {
            setTestResult({
                success: false,
                message: error instanceof Error ? error.message : "连接测试失败",
            });
        } finally {
            setIsTesting(false);
        }
    };

    const handleSave = () => {
        if (!validateConfig()) {
            return;
        }

        onSave(config);
        onClose();
        setTestResult(null);
    };

    const handleBackdropClick = (e: React.MouseEvent<HTMLDivElement>) => {
        if (e.target === e.currentTarget) {
            onClose();
            setTestResult(null);
        }
    };

    // 处理键盘事件
    useEffect(() => {
        const handleEscape = (e: KeyboardEvent) => {
            if (e.key === "Escape" && isOpen) {
                onClose();
                setTestResult(null);
            }
        };

        window.addEventListener("keydown", handleEscape);
        return () => window.removeEventListener("keydown", handleEscape);
    }, [isOpen, onClose]);

    if (!isOpen) return null;

    return (
        <div
            onClick={handleBackdropClick}
            className={cn(
                "fixed inset-0 z-50 flex items-center justify-center p-4",
                "bg-black/50 backdrop-blur-sm",
            )}
        >
            <div
                className={cn(
                    "w-full max-w-md bg-background rounded-2xl shadow-xl",
                    "border border-border",
                    "animate-in fade-in-0 zoom-in-95 duration-200",
                )}
            >
                {/* 头部 */}
                <div className="flex items-center justify-between p-6 border-b border-border">
                    <div className="flex items-center gap-2">
                        <div className="p-2 rounded-lg bg-primary/10">
                            <Server className="w-5 h-5 text-primary" />
                        </div>
                        <div>
                            <h2 className="text-lg font-semibold">OpenCode 服务器配置</h2>
                            <p className="text-xs text-muted-foreground">配置 OpenCode 服务器连接</p>
                        </div>
                    </div>
                    <button
                        onClick={() => {
                            onClose();
                            setTestResult(null);
                        }}
                        className={cn(
                            "p-2 rounded-lg",
                            "hover:bg-muted",
                            "transition-colors",
                        )}
                    >
                        <X className="w-5 h-5 text-muted-foreground" />
                    </button>
                </div>

                {/* 内容 */}
                <div className="p-6 space-y-4">
                    <InputField
                        label="服务器 URL"
                        value={config.url}
                        onChange={(value) => setConfig({ ...config, url: value })}
                        placeholder="http://localhost:3100"
                        error={errors.url}
                        required
                    />

                    <div className="flex items-center gap-2">
                        <input
                            type="checkbox"
                            id="authRequired"
                            checked={config.authRequired}
                            onChange={(e) => setConfig({ ...config, authRequired: e.target.checked })}
                            className="w-4 h-4 rounded border-input"
                        />
                        <label htmlFor="authRequired" className="text-sm cursor-pointer select-none">
                            需要认证
                        </label>
                    </div>

                    {config.authRequired && (
                        <div className="space-y-3 pl-4 border-l-2 border-border">
                            <InputField
                                label="用户名"
                                value={config.username || ""}
                                onChange={(value) => setConfig({ ...config, username: value })}
                                placeholder="输入用户名"
                                error={errors.username}
                                required
                            />
                            <InputField
                                label="密码"
                                type="password"
                                value={config.password || ""}
                                onChange={(value) => setConfig({ ...config, password: value })}
                                placeholder="输入密码"
                                error={errors.password}
                                required
                            />
                        </div>
                    )}

                    {testResult && (
                        <div
                            className={cn(
                                "flex items-center gap-2 p-3 rounded-lg text-sm",
                                testResult.success
                                    ? "bg-green-500/10 text-green-600"
                                    : "bg-red-500/10 text-red-600",
                            )}
                        >
                            {testResult.success ? (
                                <Check className="w-4 h-4" />
                            ) : (
                                <AlertCircle className="w-4 h-4" />
                            )}
                            <span>{testResult.message}</span>
                        </div>
                    )}
                </div>

                {/* 底部按钮 */}
                <div className="flex items-center justify-between p-6 border-t border-border">
                    <div className="text-xs text-muted-foreground">
                        确保 OpenCode 服务器正在运行
                    </div>
                    <div className="flex items-center gap-2">
                        {onTest && (
                            <button
                                onClick={handleTest}
                                disabled={isTesting}
                                className={cn(
                                    "px-4 py-2 rounded-lg text-sm font-medium",
                                    "bg-muted text-muted-foreground",
                                    "hover:bg-muted/80",
                                    "disabled:opacity-50 disabled:cursor-not-allowed",
                                    "transition-colors",
                                )}
                            >
                                {isTesting ? "测试中..." : "测试连接"}
                            </button>
                        )}
                        <button
                            onClick={() => {
                                onClose();
                                setTestResult(null);
                            }}
                            className={cn(
                                "px-4 py-2 rounded-lg text-sm font-medium",
                                "bg-muted text-muted-foreground",
                                "hover:bg-muted/80",
                                "transition-colors",
                            )}
                        >
                            取消
                        </button>
                        <button
                            onClick={handleSave}
                            className={cn(
                                "px-4 py-2 rounded-lg text-sm font-medium",
                                "bg-primary text-primary-foreground",
                                "hover:bg-primary/90",
                                "transition-colors",
                            )}
                        >
                            保存
                        </button>
                    </div>
                </div>
            </div>
        </div>
    );
};

export default OpenCodeConnectionModal;
