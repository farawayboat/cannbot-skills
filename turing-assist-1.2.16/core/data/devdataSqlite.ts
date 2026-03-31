import fs from "fs";

import { open } from "sqlite";
import sqlite3 from "sqlite3";

import { DatabaseConnection } from "../indexing/refreshIndex.js";

import { getDevDataSqlitePath } from "../util/paths.js";

/* The Dev Data SQLITE table is only used for local tokens generated */
export class DevDataSqliteDb {
  static db: DatabaseConnection | null = null;

  private static BUILT_IN_MODELS: string[] = [
    'Qwen3-VL-Rerank',
    'seed-coder-8b',
    'aixcoder_7b_base',
    'Qwen3-Coder-480B-A35B-Instruct',
    'MiniMax-M2.5',
    'Kimi-K2.5',
    'DeepSeek-V3.2',
    'Qwen3-Max',
    'GLM-5'
  ];

  private static async createTables(db: DatabaseConnection) {
    await db.exec(
      `CREATE TABLE IF NOT EXISTS tokens_generated (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            model TEXT NOT NULL,
            model_title TEXT,
            provider TEXT NOT NULL,
            tokens_generated INTEGER NOT NULL,
            tokens_prompt INTEGER NOT NULL DEFAULT 0,
            timestamp DATETIME DEFAULT CURRENT_TIMESTAMP
        )`,
    );

    // Add model_title column if it doesn't exist
    const columnCheckResult = await db.all(
      "PRAGMA table_info(tokens_generated);",
    );
    const titleColumnExists = columnCheckResult.some(
      (col: any) => col.name === "model_title",
    );
    if (!titleColumnExists) {
      await db.exec(
        "ALTER TABLE tokens_generated ADD COLUMN model_title TEXT;",
      );
    }

    // Add tokens_prompt column if it doesn't exist
    const promptColumnExists = columnCheckResult.some(
      (col: any) => col.name === "tokens_prompt",
    );
    if (!promptColumnExists) {
      await db.exec(
        "ALTER TABLE tokens_generated ADD COLUMN tokens_prompt INTEGER NOT NULL DEFAULT 0;",
      );
    }
  }

  public static async logTokensGenerated(
    model: string,
    provider: string,
    promptTokens: number,
    generatedTokens: number,
    modelTitle?: string,
  ) {
    const db = await DevDataSqliteDb.get();
    await db?.run(
      "INSERT INTO tokens_generated (model, model_title, provider, tokens_prompt, tokens_generated) VALUES (?, ?, ?, ?, ?)",
      [model, modelTitle || null, provider, promptTokens, generatedTokens],
    );
  }

  public static async getTokensPerDay(onlyBuiltIn: boolean = false) {
    const db = await DevDataSqliteDb.get();
    
    if (onlyBuiltIn) {
      const placeholders = DevDataSqliteDb.BUILT_IN_MODELS.map(() => '?').join(',');
      const result = await db?.all(
        `SELECT date(timestamp) as day, sum(tokens_prompt) as promptTokens, sum(tokens_generated) as generatedTokens
          FROM tokens_generated
          WHERE model_title IN (${placeholders})
          GROUP BY date(timestamp)`,
        DevDataSqliteDb.BUILT_IN_MODELS
      );
      return result ?? [];
    }
    
    const result = await db?.all(
      `SELECT date(timestamp) as day, sum(tokens_prompt) as promptTokens, sum(tokens_generated) as generatedTokens
        FROM tokens_generated
        GROUP BY date(timestamp)`,
    );
    return result ?? [];
  }

  public static async getTokensPerModel() {
    const db = await DevDataSqliteDb.get();
    const result = await db?.all(
      `SELECT COALESCE(model_title, model) as modelTitle, model as modelName, provider,
              sum(tokens_prompt) as promptTokens, sum(tokens_generated) as generatedTokens,
              CASE WHEN COALESCE(model_title, model) IN (${DevDataSqliteDb.BUILT_IN_MODELS.map(() => '?').join(',')}) 
                  THEN 1 ELSE 0 END as isBuiltIn
        FROM tokens_generated
        GROUP BY COALESCE(model_title, model), model, provider
        ORDER BY isBuiltIn DESC, modelTitle, provider`,
      DevDataSqliteDb.BUILT_IN_MODELS
    );
    return result ?? [];
  }

  public static async getTokensPerDayByModelType(builtInModels?: string[]) {
    const models = builtInModels || DevDataSqliteDb.BUILT_IN_MODELS;
    console.log("[DEBUG getTokensPerDayByModelType] using models:", models);
    const db = await DevDataSqliteDb.get();
    
    if (models.length === 0) {
      const result = await db?.all(
        `SELECT date(timestamp) as day, 
                0 as builtInTokens,
                sum(tokens_prompt + tokens_generated) as personalTokens,
                sum(tokens_prompt) as promptTokens,
                sum(tokens_generated) as generatedTokens
          FROM tokens_generated
          GROUP BY date(timestamp)`,
      );
      return result ?? [];
    }
    
    const placeholders = models.map(() => '?').join(',');
    
    const result = await db?.all(
      `SELECT date(timestamp) as day,
              sum(CASE WHEN COALESCE(model_title, model) IN (${placeholders}) 
                  THEN tokens_prompt + tokens_generated ELSE 0 END) as builtInTokens,
              sum(CASE WHEN COALESCE(model_title, model) NOT IN (${placeholders}) 
                  THEN tokens_prompt + tokens_generated ELSE 0 END) as personalTokens,
              sum(tokens_prompt) as promptTokens,
              sum(tokens_generated) as generatedTokens
        FROM tokens_generated
        GROUP BY date(timestamp)`,
      [...models, ...models]
    );
    console.log("[DEBUG getTokensPerDayByModelType] result:", result);
    return result ?? [];
  }

  public static async getTodayBuiltInTokens(builtInModels?: string[]) {
    const models = builtInModels || DevDataSqliteDb.BUILT_IN_MODELS;
    const db = await DevDataSqliteDb.get();
    const today = new Date().toISOString().split('T')[0];
    
    if (models.length === 0) {
      return 0;
    }
    
    const placeholders = models.map(() => '?').join(',');
    
    const result = await db?.get(
      `SELECT sum(tokens_prompt + tokens_generated) as totalTokens
        FROM tokens_generated
        WHERE date(timestamp) = ? 
        AND COALESCE(model_title, model) IN (${placeholders})`,
      [today, ...models]
    );
    return result?.totalTokens || 0;
  }

  public static async getTokensPerModelWithBuiltInFlag(builtInModels?: string[]) {
    const models = builtInModels || DevDataSqliteDb.BUILT_IN_MODELS;
    console.log("[DEBUG getTokensPerModelWithBuiltInFlag] using models:", models);
    const db = await DevDataSqliteDb.get();
    
    if (models.length === 0) {
      const result = await db?.all(
        `SELECT COALESCE(model_title, model) as modelTitle, 
                model as modelName, 
                provider,
                sum(tokens_prompt) as promptTokens, 
                sum(tokens_generated) as generatedTokens,
                0 as isBuiltIn
          FROM tokens_generated
          GROUP BY COALESCE(model_title, model), model, provider
          ORDER BY modelTitle, provider`,
      );
      return result ?? [];
    }
    
    const result = await db?.all(
      `SELECT COALESCE(model_title, model) as modelTitle, 
              model as modelName, 
              provider,
              sum(tokens_prompt) as promptTokens, 
              sum(tokens_generated) as generatedTokens,
              CASE WHEN COALESCE(model_title, model) IN (${models.map(() => '?').join(',')}) 
                  THEN 1 ELSE 0 END as isBuiltIn
        FROM tokens_generated
        GROUP BY COALESCE(model_title, model), model, provider
        ORDER BY isBuiltIn DESC, modelTitle, provider`,
      models
    );
    return result ?? [];
  }

  static async get() {
    const devDataSqlitePath = getDevDataSqlitePath();
    if (DevDataSqliteDb.db && fs.existsSync(devDataSqlitePath)) {
      return DevDataSqliteDb.db;
    }

    DevDataSqliteDb.db = await open({
      filename: devDataSqlitePath,
      driver: sqlite3.Database,
    });

    await DevDataSqliteDb.db.exec("PRAGMA busy_timeout = 3000;");

    await DevDataSqliteDb.createTables(DevDataSqliteDb.db!);

    return DevDataSqliteDb.db;
  }
}