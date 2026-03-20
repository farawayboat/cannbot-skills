import * as crypto from "crypto";
import * as fs from "fs";
import * as path from "path";

import * as vscode from "vscode";

const ENCRYPTION_KEY_NAME = "dev.cann-assist";

/**
 * vscode.SecretStorage is not reliable (often loads older values for a key)
 * but keytar cannot be used in vscode extensions without majorly complicating the build
 * so we store the encryption key in vscode.SecrteStorage, and handle the encrypted data ourselves
 */
export class SecretStorage {
  private globalStoragePath: string;
  private secrets: vscode.SecretStorage;

  constructor(context: vscode.ExtensionContext) {
    this.globalStoragePath = context.globalStorageUri.fsPath;
    if (!fs.existsSync(this.globalStoragePath)) {
      fs.mkdirSync(this.globalStoragePath);
    }
    this.secrets = context.secrets;
  }

  private algorithm = "aes-256-gcm";
  private keyLength = 32; // 256 bits
  private ivLength = 16; // 128 bits
  private saltLength = 64;
  private tagLength = 16;

  async getOrCreateEncryptionKey(): Promise<Buffer> {
    let key = await this.secrets.get(ENCRYPTION_KEY_NAME);
    if (!key) {
      key = crypto.randomBytes(this.keyLength).toString("hex");
      await this.secrets.store(ENCRYPTION_KEY_NAME, key);
    }
    return Buffer.from(key, "hex");
  }

  async encrypt(data: string, filePath: string): Promise<void> {
    const key = await this.getOrCreateEncryptionKey();
    const salt = crypto.randomBytes(this.saltLength);
    const iv = crypto.randomBytes(this.ivLength);

    const cipher: crypto.CipherGCM = crypto.createCipheriv(
      this.algorithm,
      key,
      iv,
    ) as crypto.CipherGCM;
    const encrypted = Buffer.concat([
      cipher.update(data, "utf8"),
      cipher.final(),
    ]);
    const tag = cipher.getAuthTag();

    const result = Buffer.concat([salt, iv, tag, encrypted]);
    fs.writeFileSync(filePath, result);
  }

  async decrypt(filePath: string): Promise<string> {
    const key = await this.getOrCreateEncryptionKey();
    const data = fs.readFileSync(filePath);

    // Validate minimum data size to detect corruption early
    const minSize = this.saltLength + this.ivLength + this.tagLength;
    if (data.length < minSize) {
      throw new Error(
        `Corrupted cache file: insufficient data (${data.length} bytes, expected at least ${minSize})`,
      );
    }

    const salt = data.subarray(0, this.saltLength);
    const iv = data.subarray(this.saltLength, this.saltLength + this.ivLength);
    const tag = data.subarray(
      this.saltLength + this.ivLength,
      this.saltLength + this.ivLength + this.tagLength,
    );
    const encrypted = data.subarray(
      this.saltLength + this.ivLength + this.tagLength,
    );

    const decipher: crypto.DecipherGCM = crypto.createDecipheriv(
      this.algorithm,
      key,
      iv,
    ) as crypto.DecipherGCM;
    decipher.setAuthTag(tag);

    const decrypted = Buffer.concat([
      decipher.update(encrypted),
      decipher.final(),
    ]);
    return decrypted.toString("utf8");
  }

  private keyToFilepath(key: string): string {
    // Replace invalid characters with underscores
    const sanitizedKey = key.replace(/[\\/:*?"<>|]/g, "_");
    return path.join(this.globalStoragePath, `${sanitizedKey}.bin`);
  }

  async store(key: string, value: string): Promise<void> {
    const filePath = this.keyToFilepath(key);
    await this.encrypt(value, filePath);
  }

  async get(key: string): Promise<string | undefined> {
    const filePath = this.keyToFilepath(key);
    if (fs.existsSync(filePath)) {
      const value = await this.decrypt(filePath);
      return value;
    }
    return undefined;
  }

  async delete(key: string): Promise<void> {
    const filePath = this.keyToFilepath(key);
    if (fs.existsSync(filePath)) {
      fs.unlinkSync(filePath);
      console.log(`Successfully deleted cache file: ${filePath}`);
    }
  }

  private decryptBufferWithFixedKey(data: Buffer): string {
    const key = getFixedEncryptionKey();

    const salt = data.subarray(0, this.saltLength);
    const iv = data.subarray(this.saltLength, this.saltLength + this.ivLength);
    const tag = data.subarray(
      this.saltLength + this.ivLength,
      this.saltLength + this.ivLength + this.tagLength,
    );
    const encrypted = data.subarray(
      this.saltLength + this.ivLength + this.tagLength,
    );

    const decipher: crypto.DecipherGCM = crypto.createDecipheriv(
      this.algorithm,
      key,
      iv,
    ) as crypto.DecipherGCM;
    decipher.setAuthTag(tag);

    const decrypted = Buffer.concat([
      decipher.update(encrypted),
      decipher.final(),
    ]);
    return decrypted.toString("utf8");
  }

  async decryptWithFixedKeyFromBase64(encryptedBase64: string): Promise<string> {
    const data = Buffer.from(encryptedBase64, 'base64');
    return this.decryptBufferWithFixedKey(data);
  }
}

export function getFixedEncryptionKey(): Buffer {
  const FIXED_KEY_HEX = '14da1dd57d87f67c286b6eae8f6c841ae19370cc1c86b5bc6c3dd22dec777022';
  return Buffer.from(FIXED_KEY_HEX, 'hex');
}

export class SecretStorageManager {
  private static instance: SecretStorageManager | null = null;
  private secretStorage: SecretStorage;

  private constructor(context: vscode.ExtensionContext) {
    this.secretStorage = new SecretStorage(context);
  }

  public static getInstance(context?: vscode.ExtensionContext): SecretStorageManager {
    if (!SecretStorageManager.instance) {
      if (!context) {
        throw new Error('SecretStorageManager requires ExtensionContext on first initialization');
      }
      SecretStorageManager.instance = new SecretStorageManager(context);
    }
    return SecretStorageManager.instance;
  }

  public static async getPresetApiKey(modelName: string): Promise<string | undefined> {
    const key = `presetApiKey_${modelName}`;
    const instance = SecretStorageManager.instance;
    if (!instance) {
      console.warn('SecretStorageManager not initialized');
      return undefined;
    }
    return await instance.secretStorage.get(key);
  }

  public static async setPresetApiKey(modelName: string, apiKey: string): Promise<void> {
    const key = `presetApiKey_${modelName}`;
    const instance = SecretStorageManager.instance;
    if (!instance) {
      throw new Error('SecretStorageManager not initialized');
    }
    await instance.secretStorage.store(key, apiKey);
  }

  public static async deletePresetApiKey(modelName: string): Promise<void> {
    const key = `presetApiKey_${modelName}`;
    const instance = SecretStorageManager.instance;
    if (!instance) {
      throw new Error('SecretStorageManager not initialized');
    }
    await instance.secretStorage.delete(key);
  }

  public static getSecretStorage(): SecretStorage {
    const instance = SecretStorageManager.instance;
    if (!instance) {
      throw new Error('SecretStorageManager not initialized');
    }
    return instance.secretStorage;
  }
}