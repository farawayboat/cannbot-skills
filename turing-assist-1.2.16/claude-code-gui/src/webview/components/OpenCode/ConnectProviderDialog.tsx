/**
 * Connect Provider Dialog
 *
 * Provider 连接对话框，通过 /connect 命令打开
 * 支持选择 provider、输入 API key 或 OAuth 授权
 *
 * @module components/OpenCode/ConnectProviderDialog
 */

import {
    Cloud,
    Key,
    Loader2,
    RefreshCw,
    Search,
    ExternalLink,
    CheckCircle,
    XCircle,
    Sparkles,
} from "lucide-react";
import React, {
    memo,
    useCallback,
    useEffect,
    useMemo,
    useRef,
    useState,
} from "react";
import { cn } from "../../../shared/utils/cn";
import { useOpenCodeStore } from "../../stores/opencodeStore";
import {
    Dialog,
    DialogContent,
    DialogDescription,
    DialogHeader,
    DialogTitle,
} from "../../ui/dialog";

// ============================================================================
// Types
// ============================================================================

type ProviderSource = "env" | "api" | "oauth" | "custom" | "config";

interface ProviderInfo {
    id: string;
    name: string;
    models: Record<string, { name: string; capabilities?: { reasoning?: boolean } }>;
    /** 认证来源（仅在已连接时有值） */
    source?: ProviderSource;
}

/** A field in the provider configuration form */
interface ProviderField {
    /** Unique key -- used as the config option key or "apiKey" for auth.set */
    key: string;
    /** Display label */
    label: string;
    /** Placeholder text */
    placeholder: string;
    /** Whether this is a secret (password input) */
    secret?: boolean;
    /** Whether this field is required */
    required?: boolean;
    /** How to persist this value */
    persist: "auth" | "config";
    /** Help text shown below the field */
    help?: string;
}

/** Configuration for a provider that can be set up via a form */
interface ConfigurableProvider {
    /** Provider ID */
    id: string;
    /** Form fields in display order */
    fields: ProviderField[];
}

// ============================================================================
// Message Types for OAuth/API Authentication
// ============================================================================

/** Base message type for provider authentication events */
interface ProviderAuthMessageBase {
    type: string;
    providerId: string;
}

/** API Key 认证结果消息 */
interface ProviderAuthSetMessage extends ProviderAuthMessageBase {
    type: "opencode.providerAuthSet";
    success: boolean;
    error?: string;
}

/** OAuth 授权启动结果消息 */
interface ProviderOAuthStartedMessage extends ProviderAuthMessageBase {
    type: "opencode.providerOAuthStarted";
    authorizationUrl?: string;
    instructions?: string;
    error?: string;
}

/** OAuth 授权完成结果消息 */
interface ProviderOAuthCompletedMessage extends ProviderAuthMessageBase {
    type: "opencode.providerOAuthCompleted";
    success: boolean;
    error?: string;
}

/** 多字段配置更新结果消息 */
interface ProviderConfigUpdatedMessage extends ProviderAuthMessageBase {
    type: "opencode.providerConfigUpdated";
    success: boolean;
    error?: string;
}

/** 所有 provider 认证相关消息的联合类型 */
type ProviderAuthMessage =
    | ProviderAuthSetMessage
    | ProviderOAuthStartedMessage
    | ProviderOAuthCompletedMessage
    | ProviderConfigUpdatedMessage;

// ============================================================================
// Provider Configuration Types
// ============================================================================

/** Provider 认证配置 */
interface ProviderAuthConfig {
    type: "api";
    key: string;
}

/** Provider 完整配置（包含认证和选项） */
interface ProviderFullConfig {
    auth?: ProviderAuthConfig;
    options?: Record<string, string>;
}

// ============================================================================
// Type Guards for Message Types
// ============================================================================

function isProviderAuthSetMessage(msg: unknown): msg is ProviderAuthSetMessage {
    return (
        typeof msg === "object" &&
        msg !== null &&
        "type" in msg &&
        msg.type === "opencode.providerAuthSet" &&
        "providerId" in msg &&
        "success" in msg
    );
}

function isProviderOAuthStartedMessage(msg: unknown): msg is ProviderOAuthStartedMessage {
    return (
        typeof msg === "object" &&
        msg !== null &&
        "type" in msg &&
        msg.type === "opencode.providerOAuthStarted" &&
        "providerId" in msg
    );
}

function isProviderOAuthCompletedMessage(msg: unknown): msg is ProviderOAuthCompletedMessage {
    return (
        typeof msg === "object" &&
        msg !== null &&
        "type" in msg &&
        msg.type === "opencode.providerOAuthCompleted" &&
        "providerId" in msg &&
        "success" in msg
    );
}

function isProviderConfigUpdatedMessage(msg: unknown): msg is ProviderConfigUpdatedMessage {
    return (
        typeof msg === "object" &&
        msg !== null &&
        "type" in msg &&
        msg.type === "opencode.providerConfigUpdated" &&
        "providerId" in msg &&
        "success" in msg
    );
}

/**
 * Providers that can be fully configured via auth.set() + config.update().
 * These show a multi-field form instead of a single API key input.
 */
const CONFIGURABLE_PROVIDERS: ConfigurableProvider[] = [
    {
        id: "azure",
        fields: [
            {
                key: "apiKey",
                label: "API Key",
                placeholder: "your-azure-api-key",
                secret: true,
                required: true,
                persist: "auth",
            },
            {
                key: "baseURL",
                label: "Endpoint URL",
                placeholder: "https://your-resource.openai.azure.com/openai",
                required: true,
                persist: "config",
                help: "Your Azure OpenAI resource endpoint",
            },
        ],
    },
    {
        id: "azure-cognitive-services",
        fields: [
            {
                key: "apiKey",
                label: "API Key",
                placeholder: "your-azure-api-key",
                secret: true,
                required: true,
                persist: "auth",
            },
            {
                key: "baseURL",
                label: "Endpoint URL",
                placeholder: "https://your-resource.cognitiveservices.azure.com/openai",
                required: true,
                persist: "config",
                help: "Your Azure Cognitive Services resource endpoint",
            },
        ],
    },
    {
        id: "amazon-bedrock",
        fields: [
            {
                key: "apiKey",
                label: "Bearer Token",
                placeholder: "your-bearer-token",
                secret: true,
                required: true,
                persist: "auth",
                help: "AWS bearer token for Bedrock access",
            },
            {
                key: "region",
                label: "AWS Region",
                placeholder: "us-east-1",
                required: true,
                persist: "config",
            },
            {
                key: "profile",
                label: "AWS Profile",
                placeholder: "default",
                persist: "config",
                help: "Optional AWS profile name",
            },
        ],
    },
];

const CONFIGURABLE_PROVIDER_MAP = new Map(CONFIGURABLE_PROVIDERS.map((p) => [p.id, p]));

interface AuthMethod {
    type: "oauth" | "api";
    label: string;
}

interface ConnectProviderDialogProps {
    /** 是否打开 */
    open: boolean;
    /** 打开/关闭状态变化回调 */
    onOpenChange: (open: boolean) => void;
    /** providers 列表 */
    providers: ProviderInfo[];
    /** 认证方法 */
    authMethods: Record<string, AuthMethod[]>;
    /** 是否正在加载 */
    isLoading?: boolean;
    /** 刷新 providers 回调 */
    onRefresh?: () => void;
    /** 获取认证方法回调 */
    onGetAuthMethods?: () => void;
    /** 设置 API key 回调 */
    onSetApiKey?: (providerId: string, apiKey: string) => void;
    /** 启动 OAuth 回调 */
    onStartOAuth?: (providerId: string, methodIndex: number) => void;
    /** 更新 provider 配置（多字段配置）回调 */
    onSetProviderConfig?: (providerId: string, config: {
        auth?: { type: "api"; key: string };
        options?: Record<string, string>;
    }) => void;
}

// ============================================================================
// ProviderItem Component
// ============================================================================

interface ProviderItemProps {
    provider: ProviderInfo;
    authMethods: AuthMethod[] | undefined;
    authStatus: "idle" | "loading" | "success" | "error";
    isExpanded: boolean;
    onToggle: () => void;
    onSelectAuthMethod: (method: AuthMethod, index: number) => void;
    /** 当 provider 没有 authMethods 时，手动输入 API Key */
    onManualApiKey?: () => void;
}

const SOURCE_LABELS: Record<ProviderSource, { label: string; color: string }> = {
    env: { label: "环境变量", color: "text-green-400 bg-green-400/10" },
    api: { label: "API Key", color: "text-orange-400 bg-orange-400/10" },
    oauth: { label: "OAuth", color: "text-blue-400 bg-blue-400/10" },
    custom: { label: "自定义", color: "text-purple-400 bg-purple-400/10" },
    config: { label: "配置文件", color: "text-cyan-400 bg-cyan-400/10" },
};

const ProviderItem = memo(function ProviderItem({
    provider,
    authMethods,
    authStatus,
    isExpanded,
    onToggle,
    onSelectAuthMethod,
    onManualApiKey,
}: ProviderItemProps) {
    const modelCount = Object.keys(provider.models || {}).length;
    const sourceInfo = provider.source ? SOURCE_LABELS[provider.source] : null;
    const hasAuthMethods = authMethods && authMethods.length > 0;

    return (
        <div className="rounded-md border border-white/10 overflow-hidden">
            <button
                type="button"
                onClick={onToggle}
                className={cn(
                    "w-full flex items-center justify-between px-3 py-2 text-left transition-colors",
                    "hover:bg-white/5",
                    isExpanded && "bg-white/5"
                )}
            >
                <div className="flex items-center gap-2">
                    <Cloud className="size-4 text-white/40" />
                    <span className="text-sm font-medium text-white/90">{provider.name}</span>
                    <span className="text-xs text-white/40">({modelCount} 模型)</span>
                    {sourceInfo && (
                        <span className={cn("text-xs px-1.5 py-0.5 rounded", sourceInfo.color)}>
                            {sourceInfo.label}
                        </span>
                    )}
                </div>
                {authStatus === "success" && (
                    <CheckCircle className="size-4 text-green-400" />
                )}
                {authStatus === "error" && (
                    <XCircle className="size-4 text-red-400" />
                )}
            </button>

            {isExpanded && (
                <div className="border-t border-white/10 p-3 space-y-2">
                    {hasAuthMethods ? (
                        <>
                            {authMethods.map((method, index) => (
                                <button
                                    key={index}
                                    type="button"
                                    onClick={() => onSelectAuthMethod(method, index)}
                                    disabled={authStatus === "loading"}
                                    className={cn(
                                        "w-full flex items-center gap-2 px-3 py-2 rounded-md text-sm transition-colors",
                                        "bg-white/5 hover:bg-white/10",
                                        "disabled:opacity-50 disabled:cursor-not-allowed"
                                    )}
                                >
                                    {method.type === "oauth" ? (
                                        <ExternalLink className="size-4 text-blue-400" />
                                    ) : (
                                        <Key className="size-4 text-orange-400" />
                                    )}
                                    <span className="text-white/80">{method.label}</span>
                                    {authStatus === "loading" && (
                                        <Loader2 className="size-3 animate-spin ml-auto" />
                                    )}
                                </button>
                            ))}
                        </>
                    ) : (
                        <button
                            type="button"
                            onClick={onManualApiKey}
                            disabled={authStatus === "loading"}
                            className={cn(
                                "w-full flex items-center gap-2 px-3 py-2 rounded-md text-sm transition-colors",
                                "bg-white/5 hover:bg-white/10",
                                "disabled:opacity-50 disabled:cursor-not-allowed"
                            )}
                        >
                            <Key className="size-4 text-orange-400" />
                            <span className="text-white/80">配置 API Key</span>
                        </button>
                    )}
                </div>
            )}
        </div>
    );
});

// ============================================================================
// ApiKeyInputDialog Component
// ============================================================================

interface ApiKeyInputDialogProps {
    open: boolean;
    onOpenChange: (open: boolean) => void;
    providerName: string;
    onConfirm: (apiKey: string) => void;
    isLoading: boolean;
    error: string | null;
}

// ============================================================================
// MultiFieldConfigDialog Component
// ============================================================================

interface MultiFieldConfigDialogProps {
    open: boolean;
    onOpenChange: (open: boolean) => void;
    providerId: string;
    providerName: string;
    fields: ProviderField[];
    onSubmit: (values: Record<string, string>) => void;
    isLoading: boolean;
    error: string | null;
}

const MultiFieldConfigDialog = memo(function MultiFieldConfigDialog({
    open,
    onOpenChange,
    providerId,
    providerName,
    fields,
    onSubmit,
    isLoading,
    error,
}: MultiFieldConfigDialogProps) {
    const [values, setValues] = useState<Record<string, string>>(() => {
        const initial: Record<string, string> = {};
        for (const field of fields) {
            initial[field.key] = "";
        }
        return initial;
    });

    // 重置表单值
    useEffect(() => {
        if (open) {
            const initial: Record<string, string> = {};
            for (const field of fields) {
                initial[field.key] = "";
            }
            setValues(initial);
        }
    }, [open, fields]);

    const handleSubmit = useCallback(
        (e: React.FormEvent) => {
            e.preventDefault();
            onSubmit(values);
        },
        [values, onSubmit]
    );

    const requiredFieldsFilled = fields.every((f) => !f.required || values[f.key]?.trim());

    return (
        <Dialog open={open} onOpenChange={onOpenChange}>
            <DialogContent className="max-w-md gap-0 p-0" showCloseButton={false}>
                <DialogHeader className="p-4 pb-0">
                    <DialogTitle className="flex items-center gap-2 text-base">
                        <Cloud className="size-4" />
                        配置 {providerName}
                    </DialogTitle>
                    <DialogDescription>
                        输入您的凭据以连接到 {providerName}
                    </DialogDescription>
                </DialogHeader>

                <form onSubmit={handleSubmit} className="p-4 space-y-4">
                    {fields.map((field) => (
                        <div key={field.key} className="space-y-1.5">
                            <label
                                htmlFor={`field-${field.key}`}
                                className="text-sm font-medium text-white/80"
                            >
                                {field.label}
                                {!field.required && (
                                    <span className="ml-1 text-xs font-normal text-white/40">
                                        (可选)
                                    </span>
                                )}
                            </label>
                            <input
                                id={`field-${field.key}`}
                                type={field.secret ? "password" : "text"}
                                placeholder={field.placeholder}
                                value={values[field.key] ?? ""}
                                onChange={(e) =>
                                    setValues((prev) => ({ ...prev, [field.key]: e.target.value }))
                                }
                                disabled={isLoading}
                                className={cn(
                                    "w-full rounded-lg border border-white/10 bg-white/5 px-3 py-2 text-sm",
                                    "text-white placeholder-white/30",
                                    "focus:border-orange-500/50 focus:outline-none focus:ring-1 focus:ring-orange-500/20",
                                    "disabled:opacity-50 disabled:cursor-not-allowed"
                                )}
                            />
                            {field.help && (
                                <p className="text-xs text-white/40">{field.help}</p>
                            )}
                        </div>
                    ))}

                    {error && (
                        <p className="text-xs text-red-400">{error}</p>
                    )}

                    <div className="flex justify-end gap-2 pt-2">
                        <button
                            type="button"
                            onClick={() => onOpenChange(false)}
                            disabled={isLoading}
                            className={cn(
                                "rounded-md px-3 py-1.5 text-sm transition-colors",
                                "text-white/70 hover:bg-white/5 hover:text-white",
                                "disabled:cursor-not-allowed disabled:opacity-50"
                            )}
                        >
                            取消
                        </button>
                        <button
                            type="submit"
                            disabled={!requiredFieldsFilled || isLoading}
                            className={cn(
                                "flex items-center gap-1.5 rounded-md px-3 py-1.5 text-sm transition-colors",
                                "bg-orange-500 text-white hover:bg-orange-600",
                                "disabled:cursor-not-allowed disabled:opacity-50"
                            )}
                        >
                            {isLoading && <Loader2 className="size-3 animate-spin" />}
                            连接
                        </button>
                    </div>
                </form>
            </DialogContent>
        </Dialog>
    );
});

const ApiKeyInputDialog = memo(function ApiKeyInputDialog({
    open,
    onOpenChange,
    providerName,
    onConfirm,
    isLoading,
    error,
}: ApiKeyInputDialogProps) {
    const [apiKey, setApiKey] = useState("");
    const inputRef = useRef<HTMLInputElement>(null);

    useEffect(() => {
        if (open) {
            setApiKey("");
            requestAnimationFrame(() => inputRef.current?.focus());
        }
    }, [open]);

    const handleSubmit = useCallback(
        (e: React.FormEvent) => {
            e.preventDefault();
            if (apiKey.trim()) {
                onConfirm(apiKey.trim());
            }
        },
        [apiKey, onConfirm]
    );

    return (
        <Dialog open={open} onOpenChange={onOpenChange}>
            <DialogContent className="max-w-sm gap-0 p-0" showCloseButton={false}>
                <DialogHeader className="p-4 pb-0">
                    <DialogTitle className="flex items-center gap-2 text-base">
                        <Key className="size-4 text-orange-400" />
                        输入 API Key
                    </DialogTitle>
                    <DialogDescription>
                        为 {providerName} 输入您的 API Key
                    </DialogDescription>
                </DialogHeader>

                <form onSubmit={handleSubmit} className="p-4">
                    <input
                        ref={inputRef}
                        type="password"
                        value={apiKey}
                        onChange={(e) => setApiKey(e.target.value)}
                        placeholder="输入 API Key"
                        className={cn(
                            "w-full rounded-lg border border-white/10 bg-white/5 px-3 py-2 text-sm",
                            "text-white placeholder-white/30",
                            "focus:border-orange-500/50 focus:outline-none focus:ring-1 focus:ring-orange-500/20"
                        )}
                    />

                    {error && (
                        <p className="mt-2 text-xs text-red-400">{error}</p>
                    )}

                    <div className="mt-4 flex justify-end gap-2">
                        <button
                            type="button"
                            onClick={() => onOpenChange(false)}
                            disabled={isLoading}
                            className={cn(
                                "rounded-md px-3 py-1.5 text-sm transition-colors",
                                "text-white/70 hover:bg-white/5 hover:text-white",
                                "disabled:cursor-not-allowed disabled:opacity-50"
                            )}
                        >
                            取消
                        </button>
                        <button
                            type="submit"
                            disabled={!apiKey.trim() || isLoading}
                            className={cn(
                                "flex items-center gap-1.5 rounded-md px-3 py-1.5 text-sm transition-colors",
                                "bg-orange-500 text-white hover:bg-orange-600",
                                "disabled:cursor-not-allowed disabled:opacity-50"
                            )}
                        >
                            {isLoading && <Loader2 className="size-3 animate-spin" />}
                            确认
                        </button>
                    </div>
                </form>
            </DialogContent>
        </Dialog>
    );
});

// ============================================================================
// OAuthProgressDialog Component
// ============================================================================

interface OAuthProgressDialogProps {
    open: boolean;
    onOpenChange: (open: boolean) => void;
    providerName: string;
    instructions: string;
    isLoading: boolean;
    error: string | null;
    onComplete: () => void;
}

const OAuthProgressDialog = memo(function OAuthProgressDialog({
    open,
    onOpenChange,
    providerName,
    instructions,
    isLoading,
    error,
    onComplete,
}: OAuthProgressDialogProps) {
    return (
        <Dialog open={open} onOpenChange={onOpenChange}>
            <DialogContent className="max-w-sm gap-0 p-0" showCloseButton={false}>
                <DialogHeader className="p-4 pb-0">
                    <DialogTitle className="flex items-center gap-2 text-base">
                        <ExternalLink className="size-4 text-blue-400" />
                        OAuth 授权
                    </DialogTitle>
                    <DialogDescription>
                        正在为 {providerName} 进行 OAuth 授权
                    </DialogDescription>
                </DialogHeader>

                <div className="p-4">
                    {instructions && (
                        <p className="text-sm text-white/60 mb-4">{instructions}</p>
                    )}

                    <div className="flex items-center justify-center gap-2 py-4">
                        {isLoading && (
                            <>
                                <Loader2 className="size-5 animate-spin text-blue-400" />
                                <span className="text-sm text-white/60">等待授权完成...</span>
                            </>
                        )}
                        {!isLoading && !error && (
                            <>
                                <CheckCircle className="size-5 text-green-400" />
                                <span className="text-sm text-green-400">授权成功！</span>
                            </>
                        )}
                        {!isLoading && error && (
                            <>
                                <XCircle className="size-5 text-red-400" />
                                <span className="text-sm text-red-400">授权失败</span>
                            </>
                        )}
                    </div>

                    {error && (
                        <p className="text-xs text-red-400 text-center">{error}</p>
                    )}

                    <div className="mt-4 flex justify-end gap-2">
                        <button
                            type="button"
                            onClick={() => onOpenChange(false)}
                            className={cn(
                                "rounded-md px-3 py-1.5 text-sm transition-colors",
                                "text-white/70 hover:bg-white/5 hover:text-white"
                            )}
                        >
                            关闭
                        </button>
                        {!isLoading && !error && (
                            <button
                                type="button"
                                onClick={onComplete}
                                className={cn(
                                    "rounded-md px-3 py-1.5 text-sm transition-colors",
                                    "bg-green-500 text-white hover:bg-green-600"
                                )}
                            >
                                完成
                            </button>
                        )}
                    </div>
                </div>
            </DialogContent>
        </Dialog>
    );
});

// ============================================================================
// ModelPickerDialog Component
// ============================================================================

interface ModelPickerDialogProps {
    open: boolean;
    onOpenChange: (open: boolean) => void;
    providerId: string;
    providerName: string;
    models: Record<string, { name: string; capabilities?: { reasoning?: boolean } }>;
    onSelectModel: (providerId: string, modelId: string) => void;
}

const ModelPickerDialog = memo(function ModelPickerDialog({
    open,
    onOpenChange,
    providerId,
    providerName,
    models,
    onSelectModel,
}: ModelPickerDialogProps) {
    const [search, setSearch] = useState("");
    const inputRef = useRef<HTMLInputElement>(null);

    const modelEntries = useMemo(() => Object.entries(models), [models]);

    const filtered = useMemo(() => {
        if (!search) return modelEntries;
        const q = search.toLowerCase();
        return modelEntries.filter(
            ([id, model]) =>
                id.toLowerCase().includes(q) || model.name.toLowerCase().includes(q),
        );
    }, [modelEntries, search]);

    useEffect(() => {
        if (open) {
            setSearch("");
            requestAnimationFrame(() => inputRef.current?.focus());
        }
    }, [open]);

    return (
        <Dialog open={open} onOpenChange={onOpenChange}>
            <DialogContent className="max-w-sm gap-0 p-0" showCloseButton={false}>
                <DialogHeader className="p-4 pb-0">
                    <DialogTitle className="flex items-center gap-2 text-base">
                        <Sparkles className="size-4 text-yellow-400" />
                        选择 {providerName} 的模型
                    </DialogTitle>
                    <DialogDescription>
                        选择一个模型设为默认
                    </DialogDescription>
                </DialogHeader>

                <div className="p-4 space-y-3">
                    {/* 搜索框 */}
                    <div className="relative">
                        <Search className="absolute left-2.5 top-1/2 size-3.5 -translate-y-1/2 text-white/40" />
                        <input
                            ref={inputRef}
                            value={search}
                            onChange={(e) => setSearch(e.target.value)}
                            placeholder="搜索模型..."
                            className={cn(
                                "w-full rounded-lg border border-white/10 bg-white/5 py-2 pl-8 pr-3 text-sm",
                                "text-white placeholder-white/30",
                                "focus:border-orange-500/50 focus:outline-none focus:ring-1 focus:ring-orange-500/20",
                            )}
                        />
                    </div>

                    {/* 模型列表 */}
                    <div className="max-h-56 overflow-y-auto space-y-1">
                        {filtered.length === 0 ? (
                            <p className="py-4 text-center text-xs text-white/40">
                                {search ? "未找到匹配的模型" : "暂无可用模型"}
                            </p>
                        ) : (
                            filtered.map(([modelId, model]) => (
                                <button
                                    key={modelId}
                                    type="button"
                                    onClick={() => onSelectModel(providerId, modelId)}
                                    className={cn(
                                        "w-full flex items-center gap-2 px-3 py-2 rounded-md text-sm transition-colors",
                                        "text-left hover:bg-white/10",
                                    )}
                                >
                                    <span className="min-w-0 flex-1 truncate text-white/80">
                                        {model.name}
                                    </span>
                                    <span className="shrink-0 text-xs text-white/40">
                                        {modelId}
                                    </span>
                                    {model.capabilities?.reasoning && (
                                        <span className="shrink-0 rounded bg-white/10 px-1 py-0.5 text-[10px] text-white/50">
                                            reasoning
                                        </span>
                                    )}
                                </button>
                            ))
                        )}
                    </div>

                    <div className="flex justify-end gap-2 pt-1">
                        <button
                            type="button"
                            onClick={() => onOpenChange(false)}
                            className={cn(
                                "rounded-md px-3 py-1.5 text-sm transition-colors",
                                "text-white/70 hover:bg-white/5 hover:text-white",
                            )}
                        >
                            跳过
                        </button>
                    </div>
                </div>
            </DialogContent>
        </Dialog>
    );
});

// ============================================================================
// ConnectProviderDialog Component
// ============================================================================

export const ConnectProviderDialog = memo(function ConnectProviderDialog({
    open,
    onOpenChange,
    providers,
    authMethods,
    isLoading = false,
    onRefresh,
    onGetAuthMethods,
    onSetApiKey,
    onStartOAuth,
    onSetProviderConfig,
}: ConnectProviderDialogProps) {
    const [search, setSearch] = useState("");
    const [expandedProvider, setExpandedProvider] = useState<string | null>(null);
    const [authStatus, setAuthStatus] = useState<Record<string, "idle" | "loading" | "success" | "error">>({});

    // API Key 对话框状态
    const [showApiKeyDialog, setShowApiKeyDialog] = useState(false);
    const [selectedProviderForAuth, setSelectedProviderForAuth] = useState<{
        id: string;
        name: string;
        methodIndex: number;
    } | null>(null);
    const [apiKeyError, setApiKeyError] = useState<string | null>(null);
    const [isApiKeyLoading, setIsApiKeyLoading] = useState(false);

    // OAuth 对话框状态
    const [showOAuthDialog, setShowOAuthDialog] = useState(false);
    const [selectedProviderForOAuth, setSelectedProviderForOAuth] = useState<{
        id: string;
        name: string;
    } | null>(null);
    const [oauthInstructions, setOauthInstructions] = useState("");
    const [oauthError, setOauthError] = useState<string | null>(null);
    const [isOAuthLoading, setIsOAuthLoading] = useState(false);

    // 多字段配置对话框状态
    const [showConfigDialog, setShowConfigDialog] = useState(false);
    const [selectedProviderForConfig, setSelectedProviderForConfig] = useState<{
        id: string;
        name: string;
        fields: ProviderField[];
    } | null>(null);
    const [configError, setConfigError] = useState<string | null>(null);
    const [isConfigLoading, setIsConfigLoading] = useState(false);

    // 模型选择器状态
    const [showModelPicker, setShowModelPicker] = useState(false);
    const [modelPickerProvider, setModelPickerProvider] = useState<{
        id: string;
        name: string;
        models: Record<string, { name: string; capabilities?: { reasoning?: boolean } }>;
    } | null>(null);

    const searchInputRef = useRef<HTMLInputElement>(null);

    // 从 providers + authMethods 构建完整的 provider 列表
    // 关键修复：以 providers 为主（来自 config.providers()，包含所有 provider），
    // 而不是只取 authMethods（SDK 只为部分 provider 返回 auth 方法）
    const connectableProviders = useMemo(() => {
        const authProviderIds = new Set(Object.keys(authMethods));
        const providerIds = new Set(providers.map(p => p.id));

        // 合并：所有 providers + 有 authMethods 但不在 providers 中的
        const allIds = new Set([...providerIds, ...authProviderIds]);

        const result: ProviderInfo[] = [];
        for (const providerId of allIds) {
            const existingProvider = providers.find(p => p.id === providerId);
            if (existingProvider) {
                result.push(existingProvider);
            } else {
                // 有 authMethods 但不在 providers 列表中（可能是已配置但需要重新认证）
                result.push({
                    id: providerId,
                    name: providerId,
                    models: {},
                });
            }
        }

        return result;
    }, [authMethods, providers]);

    // 打开时刷新 providers 和获取认证方法
    useEffect(() => {
        if (open) {
            onRefresh?.();
            if (onGetAuthMethods) {
                onGetAuthMethods();
            }
        }
    }, [open, onRefresh, onGetAuthMethods]);

    // 打开时聚焦搜索框
    useEffect(() => {
        if (open) {
            setSearch("");
            setExpandedProvider(null);
            setAuthStatus({});
            requestAnimationFrame(() => {
                searchInputRef.current?.focus();
            });
        }
    }, [open]);

    // 监听认证结果消息
    useEffect(() => {
        const handler = (event: MessageEvent) => {
            const msg = event.data;

            // API Key 认证结果 - 使用类型守卫
            if (isProviderAuthSetMessage(msg)) {
                setIsApiKeyLoading(false);
                if (msg.success) {
                    setApiKeyError(null);
                    setShowApiKeyDialog(false);
                    setSelectedProviderForAuth(null);
                    setAuthStatus((prev) => ({
                        ...prev,
                        [msg.providerId]: "success",
                    }));
                    onRefresh?.();
                    // 认证成功 → 弹出模型选择器
                    const provider = connectableProviders.find((p) => p.id === msg.providerId);
                    if (provider && Object.keys(provider.models).length > 0) {
                        setModelPickerProvider(provider);
                        setShowModelPicker(true);
                    }
                } else {
                    setApiKeyError(msg.error ?? "设置 API Key 失败");
                    setAuthStatus((prev) => ({
                        ...prev,
                        [msg.providerId]: "error",
                    }));
                }
                return;
            }

            // OAuth 授权启动结果 - 使用类型守卫
            if (isProviderOAuthStartedMessage(msg)) {
                setIsOAuthLoading(true);
                if (msg.authorizationUrl) {
                    setOauthInstructions(msg.instructions ?? "请在浏览器中完成授权");
                    // OAuth 流程已启动，等待用户完成
                } else {
                    setOauthError(msg.error ?? "启动 OAuth 授权失败");
                    setIsOAuthLoading(false);
                    setAuthStatus((prev) => ({
                        ...prev,
                        [msg.providerId]: "error",
                    }));
                }
                return;
            }

            // OAuth 授权完成结果 - 使用类型守卫
            if (isProviderOAuthCompletedMessage(msg)) {
                setIsOAuthLoading(false);
                if (msg.success) {
                    setOauthError(null);
                    setShowOAuthDialog(false);
                    setSelectedProviderForOAuth(null);
                    setAuthStatus((prev) => ({
                        ...prev,
                        [msg.providerId]: "success",
                    }));
                    onRefresh?.();
                    // OAuth 成功 → 弹出模型选择器
                    const oauthProvider = connectableProviders.find((p) => p.id === msg.providerId);
                    if (oauthProvider && Object.keys(oauthProvider.models).length > 0) {
                        setModelPickerProvider(oauthProvider);
                        setShowModelPicker(true);
                    }
                } else {
                    setOauthError(msg.error ?? "OAuth 授权失败");
                    setAuthStatus((prev) => ({
                        ...prev,
                        [msg.providerId]: "error",
                    }));
                }
                return;
            }

            // 多字段配置更新结果 - 使用类型守卫
            if (isProviderConfigUpdatedMessage(msg)) {
                setIsConfigLoading(false);
                if (msg.success) {
                    setConfigError(null);
                    setShowConfigDialog(false);
                    setSelectedProviderForConfig(null);
                    setAuthStatus((prev) => ({
                        ...prev,
                        [msg.providerId]: "success",
                    }));
                    onRefresh?.();
                    // 配置成功 → 弹出模型选择器
                    const configProvider = connectableProviders.find((p) => p.id === msg.providerId);
                    if (configProvider && Object.keys(configProvider.models).length > 0) {
                        setModelPickerProvider(configProvider);
                        setShowModelPicker(true);
                    }
                } else {
                    setConfigError(msg.error ?? "配置更新失败");
                    setAuthStatus((prev) => ({
                        ...prev,
                        [msg.providerId]: "error",
                    }));
                }
                return;
            }
        };

        window.addEventListener("message", handler);
        return () => window.removeEventListener("message", handler);
    }, [onRefresh, connectableProviders]);

    // 过滤 providers
    const filteredProviders = useMemo(() => {
        if (!search) return connectableProviders;
        return connectableProviders.filter(
            (p) =>
                p.name.toLowerCase().includes(search.toLowerCase()) ||
                p.id.toLowerCase().includes(search.toLowerCase())
        );
    }, [connectableProviders, search]);

    // 切换 provider 展开状态
    const handleToggleProvider = useCallback((providerId: string) => {
        setExpandedProvider((prev) => (prev === providerId ? null : providerId));
    }, []);

    // 手动输入 API Key（provider 没有 authMethods 时）
    const handleManualApiKey = useCallback((provider: ProviderInfo) => {
        // 检查是否为可配置的 provider（需要多字段表单）
        const configurableProvider = CONFIGURABLE_PROVIDERS.find((p) => p.id === provider.id);
        if (configurableProvider) {
            setSelectedProviderForConfig({
                id: provider.id,
                name: provider.name,
                fields: configurableProvider.fields,
            });
            setConfigError(null);
            setShowConfigDialog(true);
        } else {
            // 直接打开简单的 API Key 输入对话框
            setSelectedProviderForAuth({
                id: provider.id,
                name: provider.name,
                methodIndex: 0,
            });
            setApiKeyError(null);
            setShowApiKeyDialog(true);
        }
    }, []);

    // 选择认证方法
    const handleSelectAuthMethod = useCallback(
        (provider: ProviderInfo, method: AuthMethod, methodIndex: number) => {
            if (method.type === "api") {
                // 检查是否为可配置的 provider（需要多字段表单）
                const configurableProvider = CONFIGURABLE_PROVIDERS.find((p) => p.id === provider.id);
                if (configurableProvider) {
                    // 显示多字段配置对话框
                    setSelectedProviderForConfig({
                        id: provider.id,
                        name: provider.name,
                        fields: configurableProvider.fields,
                    });
                    setConfigError(null);
                    setShowConfigDialog(true);
                } else {
                    // 显示简单的 API Key 输入对话框
                    setSelectedProviderForAuth({
                        id: provider.id,
                        name: provider.name,
                        methodIndex,
                    });
                    setApiKeyError(null);
                    setShowApiKeyDialog(true);
                }
            } else if (method.type === "oauth") {
                // OAuth 认证：启动 OAuth 流程
                setSelectedProviderForOAuth({
                    id: provider.id,
                    name: provider.name,
                });
                setOauthError(null);
                setShowOAuthDialog(true);
                setIsOAuthLoading(true);
                setAuthStatus((prev) => ({
                    ...prev,
                    [provider.id]: "loading",
                }));
                onStartOAuth?.(provider.id, methodIndex);
            }
        },
        [onStartOAuth]
    );

    // 确认 API Key
    const handleConfirmApiKey = useCallback(
        (apiKey: string) => {
            if (!selectedProviderForAuth) return;

            setIsApiKeyLoading(true);
            setAuthStatus((prev) => ({
                ...prev,
                [selectedProviderForAuth.id]: "loading",
            }));
            onSetApiKey?.(selectedProviderForAuth.id, apiKey);
        },
        [selectedProviderForAuth, onSetApiKey]
    );

    // 提交多字段配置
    const handleConfigSubmit = useCallback(
        (values: Record<string, string>) => {
            if (!selectedProviderForConfig) return;

            setIsConfigLoading(true);
            setAuthStatus((prev) => ({
                ...prev,
                [selectedProviderForConfig.id]: "loading",
            }));

            // 分离 auth 字段和 config 字段
            const config = selectedProviderForConfig.fields;
            const authField = config.find((f) => f.persist === "auth");
            const configFields = config.filter((f) => f.persist === "config" && values[f.key]?.trim());

            // 构建配置对象 - 使用严格类型
            const providerConfig: ProviderFullConfig = {};

            // 添加认证配置（如果有）
            if (authField && values[authField.key]?.trim()) {
                providerConfig.auth = {
                    type: "api",
                    key: values[authField.key].trim(),
                };
            }

            // 添加选项配置（如果有）
            if (configFields.length > 0) {
                providerConfig.options = configFields.reduce<Record<string, string>>((acc, field) => {
                    const value = values[field.key]?.trim();
                    if (value) {
                        acc[field.key] = value;
                    }
                    return acc;
                }, {});
            }

            onSetProviderConfig?.(selectedProviderForConfig.id, providerConfig);
        },
        [selectedProviderForConfig, onSetProviderConfig]
    );

    // OAuth 完成
    const handleOAuthComplete = useCallback(() => {
        setShowOAuthDialog(false);
        // OAuth 成功后也弹出模型选择器
        if (selectedProviderForOAuth) {
            const oauthProvider = connectableProviders.find((p) => p.id === selectedProviderForOAuth.id);
            if (oauthProvider && Object.keys(oauthProvider.models).length > 0) {
                setModelPickerProvider(oauthProvider);
                setShowModelPicker(true);
            }
        }
        setSelectedProviderForOAuth(null);
    }, [selectedProviderForOAuth, connectableProviders]);

    // 模型选择回调
    const handleModelSelect = useCallback(
        (providerId: string, modelId: string) => {
            const model = { providerID: providerId, modelID: modelId };
            // 立即更新前端 store（和工具栏 ModelSelector 行为一致）
            const store = useOpenCodeStore.getState();
            store.setSelectedModel(model);
            store.addRecentModel(model);
            // 持久化到后端 globalState
            (window as any).vscode?.postMessage({
                type: "opencode.setSelectedModel",
                model,
            });
            // 关闭模型选择器和连接对话框
            setShowModelPicker(false);
            setModelPickerProvider(null);
            onOpenChange(false);
        },
        [onOpenChange],
    );

    return (
        <>
            <Dialog open={open} onOpenChange={onOpenChange}>
                <DialogContent className="max-w-lg gap-0 p-0" showCloseButton={false}>
                    <DialogHeader className="p-4 pb-0">
                        <DialogTitle className="flex items-center gap-2 text-base">
                            <Cloud className="size-4" />
                            连接 Provider
                        </DialogTitle>
                        <DialogDescription>
                            选择要连接的 AI 模型 provider 并配置认证
                        </DialogDescription>
                    </DialogHeader>

                    {/* 搜索输入框 */}
                    <div className="relative px-4 pt-3">
                        <Search className="absolute left-7 top-1/2 mt-1 size-4 -translate-y-1/2 text-white/50" />
                        <input
                            ref={searchInputRef}
                            value={search}
                            onChange={(e) => setSearch(e.target.value)}
                            placeholder="搜索 providers..."
                            className={cn(
                                "w-full rounded-lg border border-white/10 bg-white/5 px-3 py-2 pl-9 text-sm",
                                "text-white placeholder-white/30",
                                "focus:border-orange-500/50 focus:outline-none focus:ring-1 focus:ring-orange-500/20"
                            )}
                        />
                    </div>

                    {/* providers 列表 */}
                    <div className="max-h-72 overflow-y-auto px-4 py-2 space-y-2">
                        {isLoading && (
                            <div className="flex items-center justify-center gap-2 py-8 text-sm text-white/50">
                                <Loader2 className="size-4 animate-spin" />
                                加载中...
                            </div>
                        )}

                        {!isLoading && filteredProviders.length === 0 && (
                            <div className="py-8 text-center text-sm text-white/50">
                                {search ? "未找到 providers" : "暂无可用 providers"}
                            </div>
                        )}

                        {!isLoading &&
                            filteredProviders.map((provider) => (
                                <ProviderItem
                                    key={provider.id}
                                    provider={provider}
                                    authMethods={authMethods[provider.id]}
                                    authStatus={authStatus[provider.id] || "idle"}
                                    isExpanded={expandedProvider === provider.id}
                                    onToggle={() => handleToggleProvider(provider.id)}
                                    onSelectAuthMethod={(method, index) =>
                                        handleSelectAuthMethod(provider, method, index)
                                    }
                                    onManualApiKey={() => handleManualApiKey(provider)}
                                />
                            ))}
                    </div>

                    {/* 底部操作按钮 */}
                    <div className="flex items-center justify-between gap-2 border-t border-white/10 px-4 py-2">
                        <span className="text-xs text-white/40">
                            {connectableProviders.length} 个可连接的 providers
                        </span>
                        <button
                            type="button"
                            onClick={onRefresh}
                            disabled={isLoading}
                            className={cn(
                                "flex items-center gap-1.5 rounded-md px-3 py-1.5 text-xs transition-colors",
                                "text-white/60 hover:bg-white/5 hover:text-white",
                                "disabled:cursor-not-allowed disabled:opacity-50"
                            )}
                        >
                            <RefreshCw
                                className={cn("size-3", isLoading && "animate-spin")}
                            />
                            刷新
                        </button>
                    </div>
                </DialogContent>
            </Dialog>

            {/* API Key 输入对话框 */}
            {selectedProviderForAuth && (
                <ApiKeyInputDialog
                    open={showApiKeyDialog}
                    onOpenChange={setShowApiKeyDialog}
                    providerName={selectedProviderForAuth.name}
                    onConfirm={handleConfirmApiKey}
                    isLoading={isApiKeyLoading}
                    error={apiKeyError}
                />
            )}

            {/* OAuth 进度对话框 */}
            {selectedProviderForOAuth && (
                <OAuthProgressDialog
                    open={showOAuthDialog}
                    onOpenChange={setShowOAuthDialog}
                    providerName={selectedProviderForOAuth.name}
                    instructions={oauthInstructions}
                    isLoading={isOAuthLoading}
                    error={oauthError}
                    onComplete={handleOAuthComplete}
                />
            )}

            {/* 多字段配置对话框 */}
            {selectedProviderForConfig && (
                <MultiFieldConfigDialog
                    open={showConfigDialog}
                    onOpenChange={setShowConfigDialog}
                    providerId={selectedProviderForConfig.id}
                    providerName={selectedProviderForConfig.name}
                    fields={selectedProviderForConfig.fields}
                    onSubmit={handleConfigSubmit}
                    isLoading={isConfigLoading}
                    error={configError}
                />
            )}

            {/* 模型选择器对话框（认证成功后弹出） */}
            {modelPickerProvider && (
                <ModelPickerDialog
                    open={showModelPicker}
                    onOpenChange={setShowModelPicker}
                    providerId={modelPickerProvider.id}
                    providerName={modelPickerProvider.name}
                    models={modelPickerProvider.models}
                    onSelectModel={handleModelSelect}
                />
            )}
        </>
    );
});

export default ConnectProviderDialog;
