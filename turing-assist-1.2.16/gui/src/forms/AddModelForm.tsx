import type { ModelRole } from "@continuedev/config-yaml";
import { ArrowTopRightOnSquareIcon, CheckCircleIcon, ExclamationTriangleIcon, XCircleIcon } from "@heroicons/react/24/outline";
import { useContext, useEffect, useState } from "react";
import { FormProvider, useForm } from "react-hook-form";
import { useTranslation } from "react-i18next";
import { Button, Input, StyledActionButton } from "../components";
import Alert from "../components/gui/Alert";
import ModelSelectionListbox from "../components/modelSelection/ModelSelectionListbox";
import { useAuth } from "../context/Auth";
import { IdeMessengerContext } from "../context/IdeMessenger";
import { completionParamsInputs } from "../pages/AddNewModel/configs/completionParamsInputs";
import { DisplayInfo } from "../pages/AddNewModel/configs/models";
import {
  initializeOpenRouterModels,
  ProviderInfo,
  providers,
} from "../pages/AddNewModel/configs/providers";
import { useAppDispatch, useAppSelector } from "../redux/hooks";
import { updateSelectedModelByRole } from "../redux/thunks/updateSelectedModelByRole";

interface AddModelFormProps {
  onDone: () => void;
  hideFreeTrialLimitMessage?: boolean;
  showAdvancedOptions?: boolean;
}

const MODEL_PROVIDERS_URL =
  "https://docs.continue.dev/customize/model-providers";
const CODESTRAL_URL = "https://console.mistral.ai/codestral";
const CONTINUE_SETUP_URL = "https://docs.continue.dev/setup/overview";

export function AddModelForm({
  onDone,
  hideFreeTrialLimitMessage,
  showAdvancedOptions = false,
}: AddModelFormProps) {
  const { t } = useTranslation();
  const [selectedProvider, setSelectedProvider] = useState<ProviderInfo>(
    providers["openai"]!,
  );
  const dispatch = useAppDispatch();
  const { selectedProfile } = useAuth();
  const [selectedModel, setSelectedModel] = useState(
    selectedProvider.packages[0],
  );
  const formMethods = useForm();
  const ideMessenger = useContext(IdeMessengerContext);
  const [isTestingConnection, setIsTestingConnection] = useState(false);
  const [connectionTestResult, setConnectionTestResult] = useState<{ success: boolean; error?: string; } | null>(null);
  const [isModelAdded, setIsModelAdded] = useState(false);
  const [showAdvanced, setShowAdvanced] = useState(showAdvancedOptions);
  const [selectedRoles, setSelectedRoles] = useState<ModelRole[]>(
    ["chat", "edit", "apply", "autocomplete", "embed", "rerank", "summarize", "subagent"]
  );
  const [validationErrors, setValidationErrors] = useState<string[]>([]);
  
  // Get all existing model titles for uniqueness validation
  const config = useAppSelector((state: any) => state.config.config);
  const existingModelTitles = config?.modelsByRole ? [
    ...(config.modelsByRole.chat || []),
    ...(config.modelsByRole.edit || []),
    ...(config.modelsByRole.autocomplete || []),
    ...(config.modelsByRole.embed || []),
    ...(config.modelsByRole.rerank || []),
    ...(config.modelsByRole.apply || []),
    ...(config.modelsByRole.summarize || []),
    ...(config.modelsByRole.subagent || [])
  ].map((model: any) => model.title) : [];

  // Initialize OpenRouter models from API on component mount
  useEffect(() => {
    void initializeOpenRouterModels();
    formMethods.reset({});
    setSelectedProvider(providers["openai"]!);
    setSelectedRoles(["chat", "edit", "apply", "autocomplete", "embed", "rerank", "summarize", "subagent"]);
    setShowAdvanced(showAdvancedOptions);
    setConnectionTestResult(null);
    setIsModelAdded(false);
    setValidationErrors([]);
  }, []);

  useEffect(() => {
    if (selectedModel) {
      const defaultApiBase = selectedProvider.params?.apiBase || "";
      const defaultContextLength = selectedModel.params?.contextLength || "";
      const defaultMaxTokens = selectedModel.params?.completionOptions?.maxTokens || "";
      
      formMethods.setValue("apiBase", defaultApiBase);
      formMethods.setValue("contextLength", defaultContextLength);
      formMethods.setValue("maxTokens", defaultMaxTokens);
    }
  }, [selectedModel, selectedProvider, formMethods]);

  const popularProviderTitles = [
    providers["openai"]?.title || "",
    providers["anthropic"]?.title || "",
    providers["mistral"]?.title || "",
    providers["gemini"]?.title || "",
    providers["azure"]?.title || "",
    providers["ollama"]?.title || "",
    providers["openrouter"]?.title || "",
    providers["dashscope"]?.title || "",
  ];

  const allProviders = Object.entries(providers)
    .filter(([key]) => !["openai-aiohttp"].includes(key))
    .map(([, provider]) => provider)
    .filter((provider) => !!provider)
    .map((provider) => provider!); // for type checking

  const popularProviders = allProviders
    .filter((provider) => popularProviderTitles.includes(provider.title))
    .sort((a, b) => a.title.localeCompare(b.title));

  const otherProviders = allProviders
    .filter((provider) => !popularProviderTitles.includes(provider.title))
    .sort((a, b) => a.title.localeCompare(b.title));

  const selectedProviderApiKeyUrl =
    selectedModel && selectedModel.params.model.startsWith("codestral")
      ? CODESTRAL_URL
      : selectedProvider.apiKeyUrl;

  function isDisabled() {
    if (selectedProvider.downloadUrl) {
      return false;
    }

    const required = selectedProvider.collectInputFor
      ?.filter((input) => input.required)
      .map((input) => {
        const value = formMethods.watch(input.key);
        return value;
      });

    return !required?.every((value) => value !== undefined && value.length > 0);
  }

  function toggleRole(role: ModelRole) {
    setSelectedRoles((prev) =>
      prev.includes(role)
        ? prev.filter((r) => r !== role)
        : [...prev, role],
    );
  }

  useEffect(() => {
    setSelectedModel(selectedProvider.packages[0]);
  }, [selectedProvider]);

  function validateModelConfig(): boolean {
    const errors: string[] = [];
    const apiKey = formMethods.watch("apiKey");
    const apiBase = formMethods.watch("apiBase");
    const contextLength = formMethods.watch("contextLength");
    const maxTokens = formMethods.watch("maxTokens");
    const modelAlias = formMethods.watch("modelAlias");

    if (selectedProvider.apiKeyUrl && (!apiKey || apiKey.trim() === "")) {
      errors.push("API Key is required");
    }

    if (apiBase && !isValidUrl(apiBase)) {
      errors.push("Invalid API Base URL");
    }

    if (contextLength && (contextLength < 1 || contextLength > 1000000)) {
      errors.push(t("addModel.contextLengthError") || "Context Length must be between 1 and 1000000");
    }

    if (maxTokens && (maxTokens < 1 || maxTokens > 1000000)) {
      errors.push(t("addModel.maxTokensError") || "Max Tokens must be between 1 and 1000000");
    }
    
    if (!modelAlias || modelAlias.trim() === "") {
      errors.push(t("addModel.modelAliasRequired") || "Model alias is required");
    } else if (existingModelTitles.includes(modelAlias.trim())) {
      // Check if current language is Chinese and show appropriate message
      const currentLanguage = localStorage.getItem('i18nextLng') || 'en';
      if (currentLanguage.startsWith('zh')) {
        errors.push(t("addModel.modelDuplicateNameError") || "已有重复名称，请重新输入别的名称");
      } else {
        errors.push(t("addModel.modelAliasUniqueError", { alias: modelAlias.trim() }) || `A model with the title '${modelAlias.trim()}' already exists. Please choose a unique alias.`);
      }
    }

    setValidationErrors(errors);
    return errors.length === 0;
  }

  function isValidUrl(string: string): boolean {
    try {
      new URL(string);
      return true;
    } catch (_) {
      return false;
    }
  }

  async function testConnection() {
    if (!validateModelConfig()) {
      return;
    }

    setIsTestingConnection(true);
    setConnectionTestResult(null);

    const apiKey = formMethods.watch("apiKey");
    const hasValidApiKey = apiKey !== undefined && apiKey !== "";

    const reqInputFields: Record<string, any> = {};
    for (let input of selectedProvider.collectInputFor ?? []) {
      reqInputFields[input.key] = formMethods.watch(input.key);
    }

    const apiBase = formMethods.watch("apiBase");
    const contextLength = formMethods.watch("contextLength");
    const maxTokens = formMethods.watch("maxTokens");

    const modelAlias = formMethods.watch("modelAlias");
    
    const model = {
      ...selectedProvider.params,
      ...selectedModel.params,
      ...reqInputFields,
      provider: selectedProvider.provider,
      title: modelAlias || selectedModel.title,
      ...(hasValidApiKey ? { apiKey } : {}),
      roles: selectedRoles,
      apiBase: apiBase || undefined,
      contextLength: contextLength ? Number(contextLength) : selectedModel.params?.contextLength,
      completionOptions: {
        ...selectedModel.params?.completionOptions,
        maxTokens: maxTokens ? Number(maxTokens) : selectedModel.params?.completionOptions?.maxTokens,
      },
    };

    try {
      const result = await ideMessenger.request("config/testModelConnection", {
        model,
      });
      
      if (result.status === "success") {
        const { success, error } = result.content;
        if (success) {
          setConnectionTestResult({
            success: true,
          });
        } else {
          setConnectionTestResult({
            success: false,
            error,
          });
        }
      } else {
        setConnectionTestResult({
          success: false,
          error: result.error,
        });
      }
    } catch (error) {
      setConnectionTestResult({
        success: false,
        error: error instanceof Error ? error.message : "Unknown error",
      });
    } finally {
      setIsTestingConnection(false);
    }
  }

  async function onSubmit() {
    if (!validateModelConfig()) {
      return;
    }

    const apiKey = formMethods.watch("apiKey");
    const hasValidApiKey = apiKey !== undefined && apiKey !== "";

    const reqInputFields: Record<string, any> = {};
    for (let input of selectedProvider.collectInputFor ?? []) {
      reqInputFields[input.key] = formMethods.watch(input.key);
    }

    const apiBase = formMethods.watch("apiBase");
    const contextLength = formMethods.watch("contextLength");
    const maxTokens = formMethods.watch("maxTokens");

    const modelAlias = formMethods.watch("modelAlias");
    
    const model = {
      ...selectedProvider.params,
      ...selectedModel.params,
      ...reqInputFields,
      provider: selectedProvider.provider,
      title: modelAlias || selectedModel.title,
      ...(hasValidApiKey ? { apiKey } : {}),
      roles: selectedRoles,
      apiBase: apiBase || undefined,
      contextLength: contextLength ? Number(contextLength) : selectedModel.params?.contextLength,
      completionOptions: {
        ...selectedModel.params?.completionOptions,
        maxTokens: maxTokens ? Number(maxTokens) : selectedModel.params?.completionOptions?.maxTokens,
      },
    };

    setIsTestingConnection(true);
    setConnectionTestResult(null);

    try {
      const result = await ideMessenger.request("config/testModelConnection", {
        model,
      });
      
      if (result.status === "success") {
        const { success, error } = result.content;
        if (!success) {
          setConnectionTestResult({
            success: false,
            error,
          });
          return;
        }

        setConnectionTestResult({
          success: true,
        });
      } else {
        setConnectionTestResult({
          success: false,
          error: result.error,
        });
        return;
      }

      ideMessenger.post("config/addModel", { model });

      ideMessenger.post("config/refreshProfiles", {
        reason: "Model added",
      });

      void dispatch(
        updateSelectedModelByRole({
          selectedProfile,
          role: "chat",
          modelTitle: model.title,
        }),
      );

      setIsModelAdded(true);
      
      setTimeout(() => {
        onDone();
      }, 1500);
    } catch (error) {
      setConnectionTestResult({
        success: false,
        error: error instanceof Error ? error.message : "Unknown error",
      });
    } finally {
      setIsTestingConnection(false);
    }
  }

  function onClickDownloadProvider() {
    selectedProvider.downloadUrl &&
      ideMessenger.post("openUrl", selectedProvider.downloadUrl);
  }

  return (
    <FormProvider {...formMethods}>
      <form onSubmit={formMethods.handleSubmit(onSubmit)}>
        <div className="mx-auto max-w-md p-6">
          <h1 className="mb-0 text-center text-2xl">{t("addModel.title")}</h1>

          <div className="my-8 flex flex-col gap-6">
            <div>
              <label className="block text-sm font-medium">{t("addModel.provider")}</label>
              <ModelSelectionListbox
                selectedProvider={selectedProvider}
                setSelectedProvider={(val: DisplayInfo) => {
                  const match = [...popularProviders, ...otherProviders].find(
                    (provider) => provider.title === val.title,
                  );
                  if (match) {
                    setSelectedProvider(match);
                  }
                }}
                topOptions={popularProviders}
                otherOptions={otherProviders}
                searchPlaceholder={t("addModel.searchProviders")}
              />

            </div>

            {selectedProvider.downloadUrl && (
              <div>
                <label className="mb-1 block text-sm font-medium">
                  {t("addModel.installProvider")}
                </label>
                <StyledActionButton onClick={onClickDownloadProvider}>
                  <p className="text-sm underline">
                    {selectedProvider.downloadUrl}
                  </p>
                  <ArrowTopRightOnSquareIcon width={24} height={24} />
                </StyledActionButton>
              </div>
            )}

            <div>
              <label className="block text-sm font-medium">{t("addModel.model")}</label>
              <ModelSelectionListbox
                selectedProvider={selectedModel}
                setSelectedProvider={(val: DisplayInfo) => {
                  const options =
                    Object.entries(providers).find(
                      ([, provider]) =>
                        provider?.title === selectedProvider.title,
                    )?.[1]?.packages ?? [];
                  const match = options.find(
                    (option) => option.title === val.title,
                  );
                  if (match) {
                    setSelectedModel(match);
                  }
                }}
                topOptions={
                  Object.entries(providers).find(
                    ([, provider]) =>
                      provider?.title === selectedProvider.title,
                  )?.[1]?.packages
                }
              />
            </div>

            {selectedModel.params.model.startsWith("codestral") && (
              <div className="my-2">
                <Alert>
                  <p className="m-0 text-sm font-bold">{t("addModel.codestralApiKey")}</p>
                  <p className="m-0 mt-1">
                    {t("addModel.codestralNote")}
                  </p>
                </Alert>
              </div>
            )}

            {selectedProvider.apiKeyUrl && (
              <div>
                <>
                  <label className="mb-1 block text-sm font-medium">
                    {t("addModel.apiKey")}
                  </label>
                  <Input
                    id="apiKey"
                    className="w-full"
                    type="password"
                    placeholder={`${t("addModel.enterApiKey")} ${selectedProvider.title} ${t("addModel.apiKeyFor")}`}
                    {...formMethods.register("apiKey")}
                  />

                </>
              </div>
            )}

            <div>
              <label className="mb-1 block text-sm font-medium">
                {t("addModel.modelAlias")}
              </label>
              <Input
                id="modelAlias"
                className="w-full"
                type="text"
                placeholder={t("addModel.enterModelAlias") || "Enter a unique alias for this model"}
                {...formMethods.register("modelAlias", {
                  validate: (value) => {
                    if (!value || value.trim() === "") {
                      return t("addModel.modelAliasRequired") || "Model alias is required";
                    }
                    if (existingModelTitles.includes(value.trim())) {
                      // Check if current language is Chinese and show appropriate message
                      const currentLanguage = localStorage.getItem('i18nextLng') || 'en';
                      if (currentLanguage.startsWith('zh')) {
                        return t("addModel.modelDuplicateNameError") || "已有重复名称，请重新输入别的名称";
                      }
                      return t("addModel.modelAliasUniqueError", { alias: value.trim() }) || `A model with the title '${value.trim()}' already exists. Please choose a unique alias.`;
                    }
                    return true;
                  }
                })}
              />
              <p className="text-xs text-gray-500 mt-1">{t("addModel.modelAliasDescription") || "This alias will be used to identify the model in the model selection dropdown. Must be unique."}</p>
            </div>

            <div className="mt-4">
              <button
                type="button"
                onClick={() => setShowAdvanced(!showAdvanced)}
                className="flex w-full items-center justify-between rounded border border-gray-300 hover:bg-gray-50 hover:bg-opacity-5 px-4 py-2 text-sm font-medium text-gray-700"
              >
                <span>{t("addModel.advancedOptions")}</span>
                <span className="text-xs text-gray-500">
                  {showAdvanced ? t("addModel.hide") : t("addModel.show")}
                </span>
              </button>
            </div>

            {showAdvanced && (
              <div 
                className="mt-4 space-y-4 rounded border border-gray-200 p-4"
                style={{
                  backgroundColor: 'var(--vscode-sideBar-background, var(--vscode-editor-background, #1e1e1e))',
                  borderColor: 'var(--vscode-panel-border, #3c3c3c)'
                }}
              >
                <div>
                  <label className="mb-2 block text-sm font-medium">
                    {t("addModel.modelRoles")}
                  </label>
                  <div className="grid grid-cols-2 gap-2">
                    {["chat", "edit", "apply", "autocomplete", "embed", "rerank", "summarize", "subagent"].map((role) => (
                      <label key={role} className="flex items-center space-x-2">
                        <input
                          type="checkbox"
                          checked={selectedRoles.includes(role as ModelRole)}
                          onChange={() => toggleRole(role as ModelRole)}
                          className="rounded border-gray-300 text-indigo-600 focus:ring-indigo-500"
                        />
                        <span className="text-sm capitalize">{t(`addModel.role${role.charAt(0).toUpperCase() + role.slice(1)}`)}</span>
                      </label>
                    ))}
                  </div>
                </div>



                <div>
                  <label className="mb-2 block text-sm font-medium">
                    {t("addModel.additionalConfiguration")}
                  </label>
                  <div className="space-y-2">
                    <div>
                      <label className="mb-1 block text-sm">
                        {t("addModel.apiBaseOptional")}
                      </label>
                      <Input
                        id="apiBase"
                        className="w-full"
                        placeholder="e.g. http://localhost:8080"
                        {...formMethods.register("apiBase")}
                      />
                    </div>
                    <div>
                      <label className="mb-1 block text-sm">
                        {t("addModel.contextLengthOptional")}
                      </label>
                      <Input
                        id="contextLength"
                        type="number"
                        className="w-full"
                        placeholder="e.g. 8192"
                        {...formMethods.register("contextLength")}
                      />
                    </div>
                    <div>
                      <label className="mb-1 block text-sm">
                        {t("addModel.maxTokensOptional")}
                      </label>
                      <Input
                        id="maxTokens"
                        type="number"
                        className="w-full"
                        placeholder="e.g. 4096"
                        {...formMethods.register("maxTokens")}
                      />
                    </div>
                  </div>
                </div>
              </div>
            )}

            {selectedProvider.collectInputFor &&
              selectedProvider.collectInputFor
                .filter(
                  (field) =>
                    !Object.values(completionParamsInputs).some(
                      (input) => input.key === field.key,
                    ) &&
                    field.required &&
                    field.key !== "apiKey",
                )
                .map((field) => (
                  <div key={field.key}>
                    <>
                      <label className="mb-1 block text-sm font-medium">
                        {field.label}
                      </label>
                      <Input
                        id={field.key}
                        className="w-full"
                        defaultValue={field.defaultValue}
                        placeholder={`${field.placeholder}`}
                        {...formMethods.register(field.key)}
                      />
                    </>
                  </div>
                ))}
          </div>

          <div className="mt-4 w-full">
            {validationErrors.length > 0 && (
              <Alert type="error" className="mb-4">
                <div className="flex items-start gap-2">
                  <ExclamationTriangleIcon className="h-5 w-5 flex-shrink-0" />
                  <div>
                    <p className="font-bold">{t("addModel.validationErrors")}:</p>
                    <ul className="mt-1 list-disc list-inside">
                      {validationErrors.map((error, index) => (
                        <li key={index}>{error}</li>
                      ))}
                    </ul>
                  </div>
                </div>
              </Alert>
            )}

            {connectionTestResult && (
              <Alert
                type={connectionTestResult.success ? "success" : "error"}
                className="mb-4"
              >
                <div className="flex items-start gap-2">
                  {connectionTestResult.success ? (
                    <CheckCircleIcon className="h-5 w-5 flex-shrink-0" />
                  ) : (
                    <XCircleIcon className="h-5 w-5 flex-shrink-0" />
                  )}
                  <div className="flex-1">
                    <p className="font-bold">
                      {connectionTestResult.success
                        ? t("addModel.connectionSuccessful")
                        : t("addModel.connectionFailed")}
                    </p>
                    {connectionTestResult.error && (
                      <p className="mt-1 text-sm break-all max-h-32 overflow-y-auto">
                        {connectionTestResult.error.length > 200
                          ? `${connectionTestResult.error.substring(0, 200)}...`
                          : connectionTestResult.error}
                      </p>
                    )}
                  </div>
                </div>
              </Alert>
            )}

            <Button 
              type="submit" 
              className="w-full" 
              disabled={isDisabled() || isTestingConnection}
            >
              {isTestingConnection ? (
                <span className="flex items-center justify-center gap-2">
                  <svg className="animate-spin h-4 w-4" xmlns="http://www.w3.org/2000/svg" fill="none" viewBox="0 0 24 24">
                    <circle className="opacity-25" cx="12" cy="12" r="10" stroke="currentColor" strokeWidth="4"></circle>
                    <path className="opacity-75" fill="currentColor" d="M4 12a8 8 0 018-8V0C5.373 0 0 5.373 0 12h4zm2 5.291A7.962 7.962 0 014 12H0c0 3.042 1.135 5.824 3 7.938l3-2.647z"></path>
                  </svg>
                  {t("addModel.connecting")}
                </span>
              ) : (
                t("addModel.connect")
              )}
            </Button>

            {/* <span className="text-description-muted block w-full text-center text-xs">
              {t("addModel.thisWillUpdate")}{" "}
              <span
                className="cursor-pointer underline hover:brightness-125"
                onClick={() =>
                  ideMessenger.post("config/openProfile", {
                    profileId: undefined,
                  })
                }
              >
                {t("addModel.configFile")}
              </span>
            </span> */}
          </div>
        </div>
      </form>
    </FormProvider>
  );
}

export default AddModelForm;