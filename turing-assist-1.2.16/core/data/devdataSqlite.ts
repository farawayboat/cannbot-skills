import fs from "fs";

import { open } from "sqlite";
import sqlite3 from "sqlite3";

import { DatabaseConnection } from "../indexing/refreshIndex.js";

import { getDevDataSqlitePath } from "../util/paths.js";

/* The Dev Data SQLITE table is only used for local tokens generated */
export class DevDataSqliteDb {
  static db: DatabaseConnection | null = null;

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

  public static async getTokensPerDay() {
    const db = await DevDataSqliteDb.get();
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
              sum(tokens_prompt) as promptTokens, sum(tokens_generated) as generatedTokens
        FROM tokens_generated
        GROUP BY COALESCE(model_title, model), model, provider
        ORDER BY modelTitle, provider`,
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