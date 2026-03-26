import { CheckCircleIcon, ExclamationTriangleIcon, InformationCircleIcon } from "@heroicons/react/24/outline";
import { InternalMcpOptions } from "core";
import { useContext, useEffect, useRef, useState } from "react";
import { useTranslation } from "react-i18next";
import { useDispatch } from "react-redux";
import { SecondaryButton } from "..";
import { IdeMessengerContext } from "../../context/IdeMessenger";
import { setDialogMessage, setShowDialog } from "../../redux/slices/uiSlice";
import { ToolTip } from "../gui/Tooltip";

interface ValidationError {
  line?: number;
  column?: number;
  message: string;
}

interface ValidationState {
  isValid: boolean;
  errors: ValidationError[];
  warnings: string[];
  parsedConfig?: InternalMcpOptions;
}

interface ConnectionState {
  isConnecting: boolean;
  isConnected: boolean;
  error?: string;
}

function AddMcpServerDialog() {
  const { t } = useTranslation();
  const dispatch = useDispatch();
  const textareaRef = useRef<HTMLTextAreaElement>(null);

  const [configText, setConfigText] = useState("");
  const [validation, setValidation] = useState<ValidationState>({
    isValid: false,
    errors: [],
    warnings: [],
  });
  const [connection, setConnection] = useState<ConnectionState>({
    isConnecting: false,
    isConnected: false,
  });
  const [showJsonPreview, setShowJsonPreview] = useState(false);

  const ideMessenger = useContext(IdeMessengerContext);

  useEffect(() => {
    setTimeout(() => {
      if (textareaRef.current) {
        textareaRef.current.focus();
      }
    }, 100);
  }, []);

  const closeDialog = () => {
    dispatch(setShowDialog(false));
    dispatch(setDialogMessage(undefined));
  };

  const validateConfig = (text: string): ValidationState => {
    const errors: ValidationError[] = [];
    const warnings: string[] = [];
    let parsedConfig: InternalMcpOptions | undefined;

    if (!text.trim()) {
      return {
        isValid: false,
        errors: [{ message: "配置不能为空" }],
        warnings,
      };
    }

    try {
      const trimmedText = text.trim();
      let config: any;

      if (trimmedText.startsWith('{') || trimmedText.startsWith('[')) {
        config = JSON.parse(trimmedText);
      } else {
        throw new Error("不支持的格式，请使用 JSON 格式");
      }

      if (Array.isArray(config)) {
        if (config.length === 0) {
          errors.push({ message: "配置数组不能为空" });
        } else {
          config = config[0];
        }
      }

      if (!config || typeof config !== 'object') {
        errors.push({ message: "配置必须是一个对象" });
        return { isValid: false, errors, warnings };
      }

      const name = config.name || config.id;
      if (!name || typeof name !== 'string') {
        errors.push({ message: "配置必须包含 name 或 id 字段" });
      }

      const type = config.type;
      if (!type || typeof type !== 'string') {
        errors.push({ message: "配置必须包含 type 字段 (stdio, sse, streamable-http, 或 websocket)" });
      } else if (!['stdio', 'sse', 'streamable-http', 'websocket'].includes(type)) {
        errors.push({ message: `不支持的 type: ${type}，支持的类型: stdio, sse, streamable-http, websocket` });
      }

      if (type === 'stdio') {
        if (!config.command || typeof config.command !== 'string') {
          errors.push({ message: "stdio 类型必须包含 command 字段" });
        } else if (config.command !== 'npx') {
          errors.push({ message: "command 暂时只支持 npx命令" });
        }
      } else if (['sse', 'streamable-http', 'websocket'].includes(type)) {
        if (!config.url || typeof config.url !== 'string') {
          errors.push({ message: `${type} 类型必须包含 url 字段` });
        } else {
          try {
            new URL(config.url);
          } catch {
            errors.push({ message: `URL 格式无效: ${config.url}` });
          }
        }
      }

      if (errors.length === 0) {
        parsedConfig = config as InternalMcpOptions;
      }

    } catch (e: any) {
      if (e instanceof SyntaxError) {
        const match = e.message.match(/position (\d+)/);
        if (match) {
          const pos = parseInt(match[1]);
          const lines = text.substring(0, pos).split('\n');
          errors.push({
            line: lines.length,
            column: lines[lines.length - 1].length + 1,
            message: e.message,
          });
        } else {
          errors.push({ message: e.message });
        }
      } else {
        errors.push({ message: e.message || "解析配置失败" });
      }
    }

    return {
      isValid: errors.length === 0,
      errors,
      warnings,
      parsedConfig,
    };
  };

  const handleConfigChange = (value: string) => {
    setConfigText(value);
    const result = validateConfig(value);
    setValidation(result);
    setConnection({ isConnecting: false, isConnected: false });
  };

  const handleTestConnection = async () => {
    if (!validation.parsedConfig) {
      return;
    }

    setConnection({ isConnecting: true, isConnected: false });

    try {
      const result = await ideMessenger.request("mcp/testConnection", {
        config: validation.parsedConfig,
      });

      if (result.status === "success") {
        const { success, error } = result.content;
        if (success) {
          setConnection({ isConnecting: false, isConnected: true });
        } else {
          setConnection({
            isConnecting: false,
            isConnected: false,
            error: error || "连接失败",
          });
        }
      } else {
        setConnection({
          isConnecting: false,
          isConnected: false,
          error: result.error || "连接测试失败",
        });
      }
    } catch (e: any) {
      setConnection({
        isConnecting: false,
        isConnected: false,
        error: e.message || "连接测试失败",
      });
    }
  };

  const handleAddServer = async () => {
    if (!validation.parsedConfig || !validation.isValid) {
      return;
    }

    try {
      const config = validation.parsedConfig;
      const serverName = config.name || config.id || `mcp-server-${Date.now()}`;
      
      const mcpConfig: InternalMcpOptions = {
        id: serverName,
        name: serverName,
        ...(config.type === 'stdio' ? {
          type: 'stdio',
          command: config.command,
          args: config.args,
          env: config.env,
          cwd: config.cwd,
        } : {
          type: (config.type as 'streamable-http' | 'sse' | 'websocket') || 'stdio',
          url: (config as any).url,
          apiKey: (config as any).apiKey,
        }),
      };

      const result = await ideMessenger.request("mcp/addServer", {
        name: serverName,
        config: mcpConfig,
      });

      if (result.status === "error") {
        throw new Error(result.error);
      }

      closeDialog();
    } catch (e: any) {
      console.error("Failed to add MCP server:", e);
      setConnection({
        isConnecting: false,
        isConnected: false,
        error: e.message || "添加服务器失败",
      });
    }
  };

  const canAdd = validation.isValid && connection.isConnected;

  return (
    <div className="px-2 pt-4 sm:px-4">
      <div className="">
        <h1 className="mb-0 hidden sm:block">添加 MCP 服务器</h1>
        <h1 className="sm:hidden">添加 MCP 服务器</h1>
        <p className="m-0 mt-2 p-0 text-stone-500">
          请从 MCP Servers 的介绍页面复制配置 JSON (优先使用 NPX 配置), 并粘贴到输入框中。配置前请确认来源，甄别风险。
        </p>

        <div className="mt-3">
          <div className="flex flex-col gap-2">
            <label className="flex w-full flex-col gap-1">
              <div className="flex flex-row items-center gap-1">
                <span>配置 JSON</span>
                <div>
                  <ToolTip
                    place="top"
                    content="粘贴 MCP 服务器的 JSON 配置，支持 stdio, sse, streamable-http, websocket 类型"
                  >
                    <InformationCircleIcon className="text-lightgray h-3.5 w-3.5 select-none" />
                  </ToolTip>
                </div>
              </div>

              <textarea
                ref={textareaRef}
                value={configText}
                onChange={(e) => handleConfigChange(e.target.value)}
                placeholder={`{
  "name": "my-mcp-server",
  "type": "stdio",
  "command": "npx",
  "args": ["-y", "@modelcontextprotocol/server-filesystem"],
  "env": {}
}`}
                className="w-full h-48 rounded-md border border-stone-300 bg-white px-3 py-2 text-sm text-black outline-none transition-colors placeholder:text-stone-400 focus:border-orange-500 dark:border-stone-600 dark:bg-stone-800 dark:text-white dark:placeholder:text-stone-500 dark:focus:border-orange-500 font-mono"
              />
            </label>

            {validation.errors.length > 0 && (
              <div className="rounded-md border border-red-300 bg-red-50 p-3 dark:border-red-800 dark:bg-red-900/20">
                <div className="flex items-start gap-2">
                  <ExclamationTriangleIcon className="h-5 w-5 flex-shrink-0 text-red-600 dark:text-red-400" />
                  <div className="flex-1">
                    <h3 className="text-sm font-medium text-red-800 dark:text-red-300">
                      配置错误
                    </h3>
                    <ul className="mt-2 list-disc list-inside space-y-1">
                      {validation.errors.map((error, idx) => (
                        <li key={idx} className="text-xs text-red-700 dark:text-red-400">
                          {error.line ? `行 ${error.line}: ${error.message}` : error.message}
                        </li>
                      ))}
                    </ul>
                  </div>
                </div>
              </div>
            )}

            {validation.warnings.length > 0 && (
              <div className="rounded-md border border-yellow-300 bg-yellow-50 p-3 dark:border-yellow-800 dark:bg-yellow-900/20">
                <div className="flex items-start gap-2">
                  <ExclamationTriangleIcon className="h-5 w-5 flex-shrink-0 text-yellow-600 dark:text-yellow-400" />
                  <div className="flex-1">
                    <h3 className="text-sm font-medium text-yellow-800 dark:text-yellow-300">
                      警告
                    </h3>
                    <ul className="mt-2 list-disc list-inside space-y-1">
                      {validation.warnings.map((warning, idx) => (
                        <li key={idx} className="text-xs text-yellow-700 dark:text-yellow-400">
                          {warning}
                        </li>
                      ))}
                    </ul>
                  </div>
                </div>
              </div>
            )}

            {validation.isValid && validation.parsedConfig && (
              <div className="rounded-md border border-green-300 bg-green-50 p-3 dark:border-green-800 dark:bg-green-900/20">
                <div className="flex items-start gap-2">
                  <CheckCircleIcon className="h-5 w-5 flex-shrink-0 text-green-600 dark:text-green-400" />
                  <div className="flex-1">
                    <h3 className="text-sm font-medium text-green-800 dark:text-green-300">
                      配置有效
                    </h3>
                    <div className="mt-2 space-y-1">
                      <p className="text-xs text-green-700 dark:text-green-400">
                        <strong>名称:</strong> {validation.parsedConfig.name}
                      </p>
                      <p className="text-xs text-green-700 dark:text-green-400">
                        <strong>类型:</strong> {validation.parsedConfig.type || 'stdio'}
                      </p>
                      {validation.parsedConfig.type === 'stdio' && (
                        <p className="text-xs text-green-700 dark:text-green-400">
                          <strong>命令:</strong> {validation.parsedConfig.command}
                        </p>
                      )}
                      {(validation.parsedConfig.type === 'sse' || validation.parsedConfig.type === 'streamable-http' || validation.parsedConfig.type === 'websocket') && (
                        <p className="text-xs text-green-700 dark:text-green-400">
                          <strong>URL:</strong> {validation.parsedConfig.url}
                        </p>
                      )}
                    </div>
                  </div>
                </div>
              </div>
            )}

            {connection.error && (
              <div className="rounded-md border border-red-300 bg-red-50 p-3 dark:border-red-800 dark:bg-red-900/20">
                <div className="flex items-start gap-2">
                  <ExclamationTriangleIcon className="h-5 w-5 flex-shrink-0 text-red-600 dark:text-red-400" />
                  <div className="flex-1">
                    <h3 className="text-sm font-medium text-red-800 dark:text-red-300">
                      连接失败
                    </h3>
                    <p className="mt-2 text-xs text-red-700 dark:text-red-400">
                      {connection.error}
                    </p>
                  </div>
                </div>
              </div>
            )}

            {connection.isConnected && (
              <div className="rounded-md border border-green-300 bg-green-50 p-3 dark:border-green-800 dark:bg-green-900/20">
                <div className="flex items-start gap-2">
                  <CheckCircleIcon className="h-5 w-5 flex-shrink-0 text-green-600 dark:text-green-400" />
                  <div className="flex-1">
                    <h3 className="text-sm font-medium text-green-800 dark:text-green-300">
                      连接成功
                    </h3>
                    <p className="mt-2 text-xs text-green-700 dark:text-green-400">
                      MCP 服务器连接测试成功，可以添加配置。
                    </p>
                  </div>
                </div>
              </div>
            )}

            <div className="flex flex-row justify-between items-center gap-2">
              <button
                type="button"
                onClick={() => setShowJsonPreview(!showJsonPreview)}
                className="text-xs text-stone-600 hover:text-stone-800 dark:text-stone-400 dark:hover:text-stone-200"
              >
                {showJsonPreview ? '隐藏' : '显示'} JSON 预览
              </button>

              <div className="flex flex-row gap-2">
                {validation.isValid && !connection.isConnected && (
                  <SecondaryButton
                    className="min-w-16"
                    disabled={connection.isConnecting}
                    onClick={handleTestConnection}
                  >
                    {connection.isConnecting ? '连接中...' : '测试连接'}
                  </SecondaryButton>
                )}
                <SecondaryButton
                  className="min-w-16"
                  disabled={!canAdd}
                  onClick={handleAddServer}
                >
                  确认
                </SecondaryButton>
              </div>
            </div>

            {showJsonPreview && validation.parsedConfig && (
              <div className="mt-2 rounded-md border border-stone-300 bg-stone-50 p-3 dark:border-stone-600 dark:bg-stone-800">
                <pre className="text-xs text-stone-800 dark:text-stone-200 overflow-x-auto">
                  {JSON.stringify(validation.parsedConfig, null, 2)}
                </pre>
              </div>
            )}
          </div>
        </div>
      </div>
    </div>
  );
}

export default AddMcpServerDialog;