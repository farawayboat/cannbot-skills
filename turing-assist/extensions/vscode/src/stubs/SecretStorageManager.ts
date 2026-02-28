import { SecretStorage } from "./SecretStorage";

class SecretStorageManagerClass {
    private secretStorage: SecretStorage | null = null;

    initialize(secretStorage: SecretStorage): void {
        this.secretStorage = secretStorage;
    }

    getSecretStorage(): SecretStorage | null {
        return this.secretStorage;
    }

    async getPresetApiKey(modelTitle: string): Promise<string | undefined> {
        if (!this.secretStorage) {
            console.error('SecretStorageManager 未初始化');
            return undefined;
        }

        const secretKey = `model_${modelTitle.replace(/\s+/g, '_')}_api_key`;
        return await this.secretStorage.get(secretKey);
    }

    isInitialized(): boolean {
        return this.secretStorage !== null;
    }
}

export const SecretStorageManager = new SecretStorageManagerClass();
