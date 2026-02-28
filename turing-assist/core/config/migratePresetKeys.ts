import * as JSONC from "comment-json";
import * as fs from "fs";
import { SerializedContinueConfig } from "..";
import { PRESET_MODEL_TITLES, getSecretKeyForModel, isPlaintextApiKey } from "./presetKeys";

export interface SecretStorageProvider {
  writeSecrets(secrets: Record<string, string>): Promise<void>;
  readSecrets(keys: string[]): Promise<Record<string, string>>;
}

async function migratePresetModel(
  modelTitle: string,
  apiKey: string | undefined,
  secretStorage: SecretStorageProvider,
  onMigrated: (modelTitle: string, secretKey: string, apiKey: string) => Promise<void>
): Promise<boolean> {
  // 使用 isPlaintextApiKey 替代 isPlaintextApiKey，支持更多 API Key 格式
  if (!apiKey || !isPlaintextApiKey(apiKey)) {
    return false;
  }

  const secretKey = getSecretKeyForModel(modelTitle);
  await secretStorage.writeSecrets({ [secretKey]: apiKey });
  await onMigrated(modelTitle, secretKey, apiKey);
  console.log(`已迁移预设模型API Key: ${modelTitle}`);
  return true;
}

export async function migratePresetApiKeys(
  configPath: string,
  secretStorage: SecretStorageProvider
): Promise<void> {
  console.log(`开始迁移预设API Key: ${configPath}`);

  if (!fs.existsSync(configPath)) {
    console.log(`配置文件不存在: ${configPath}`);
    return;
  }

  const content = fs.readFileSync(configPath, "utf8");
  const config = JSONC.parse(content) as unknown as SerializedContinueConfig;
  let migrated = false;

  if (config.models && Array.isArray(config.models)) {
    for (const model of config.models) {
      if (!model.title || !model.apiKey) {
        continue;
      }

      if (!PRESET_MODEL_TITLES.has(model.title)) {
        continue;
      }

      const wasMigrated = await migratePresetModel(
        model.title,
        model.apiKey,
        secretStorage,
        async (modelTitle, secretKey, apiKey) => {
          model.apiKey = `<API Key>`;
        }
      );

      if (wasMigrated) {
        migrated = true;
      }
    }
  }

  for (const modelTitle of PRESET_MODEL_TITLES) {
    const configItem = (config as any)[modelTitle];

    const wasMigrated = await migratePresetModel(
      modelTitle,
      configItem?.apiKey,
      secretStorage,
      async (modelTitle, secretKey, apiKey) => {
        configItem.apiKey = `<API Key>`;
      }
    );

    if (wasMigrated) {
      migrated = true;
    }
  }

  // 处理 claudeConfig 中的预设模型 API Key（opus、sonnet、haiku）
  if ((config as any).claudeConfig?.models) {
    const claudeModels = ['opus', 'sonnet', 'haiku'] as const;
    for (const modelRole of claudeModels) {
      const modelConfig = (config as any).claudeConfig.models[modelRole];
      if (modelConfig?.apiKey) {
        const wasMigrated = await migratePresetModel(
          modelRole,
          modelConfig.apiKey,
          secretStorage,
          async (modelTitle, secretKey, apiKey) => {
            modelConfig.apiKey = `<API Key>`;
          }
        );

        if (wasMigrated) {
          migrated = true;
        }
      }
    }
  }

  if (migrated) {
    const updatedContent = JSONC.stringify(config, null, 2);
    fs.writeFileSync(configPath, updatedContent, "utf8");
    console.log(`预设API Key迁移完成，配置文件已更新: ${configPath}`);

    const backupPath = `${configPath}.backup.${Date.now()}`;
    fs.writeFileSync(backupPath, content, "utf8");
    console.log(`原配置文件已备份: ${backupPath}`);
  } else {
    console.log(`没有需要迁移的预设API Key`);
  }
}

export async function shouldMigratePresetApiKeys(
  configPath: string,
  secretStorage: SecretStorageProvider
): Promise<boolean> {
  if (!fs.existsSync(configPath)) {
    return false;
  }

  const content = fs.readFileSync(configPath, "utf8");
  const config = JSONC.parse(content) as unknown as SerializedContinueConfig;

  if (config.models && Array.isArray(config.models)) {
    for (const model of config.models) {
      if (!model.title || !model.apiKey) {
        continue;
      }

      const isPresetModel = PRESET_MODEL_TITLES.has(model.title);
      const hasPresetApiKey = isPlaintextApiKey(model.apiKey);

      if (isPresetModel && hasPresetApiKey) {
        return true;
      }
    }
  }

  for (const modelTitle of PRESET_MODEL_TITLES) {
    const configItem = (config as any)[modelTitle];
    if (configItem?.apiKey && isPlaintextApiKey(configItem.apiKey)) {
      return true;
    }
  }

  // 检查 claudeConfig 中的预设模型 API Key
  if ((config as any).claudeConfig?.models) {
    const claudeModels = ['opus', 'sonnet', 'haiku'] as const;
    for (const modelRole of claudeModels) {
      const modelConfig = (config as any).claudeConfig.models[modelRole];
      if (modelConfig?.apiKey && isPlaintextApiKey(modelConfig.apiKey)) {
        return true;
      }
    }
  }

  return false;
}

export { PRESET_MODEL_TITLES };
