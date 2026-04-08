import * as fs from "fs";
import * as path from "path";

/**
 * 从 shell 配置文件中解析环境变量
 * 支持解析 export VAR=value 格式的环境变量定义
 * 
 * @param configPath 配置文件路径
 * @returns 解析出的环境变量对象
 */
function parseEnvFromFile(configPath: string): Record<string, string> {
  const envVars: Record<string, string> = {};
  
  try {
    if (!fs.existsSync(configPath)) {
      return envVars;
    }

    const content = fs.readFileSync(configPath, "utf-8");
    const lines = content.split("\n");

    for (const line of lines) {
      const trimmedLine = line.trim();
      
      // 跳过注释和空行
      if (!trimmedLine || trimmedLine.startsWith("#")) {
        continue;
      }

      // 匹配 export VAR=value 或 export VAR="value" 或 export VAR='value'
      const exportMatch = trimmedLine.match(/^export\s+([A-Za-z_][A-Za-z0-9_]*)\s*=(.*)$/);
      if (exportMatch) {
        const varName = exportMatch[1];
        let varValue = exportMatch[2].trim();

        // 处理引号
        if ((varValue.startsWith('"') && varValue.endsWith('"')) || 
            (varValue.startsWith("'") && varValue.endsWith("'"))) {
          varValue = varValue.slice(1, -1);
        }

        // 处理变量替换 ${VAR} 和 $VAR
        varValue = varValue.replace(/\$\{([A-Za-z_][A-Za-z0-9_]*)\}/g, (_, match) => {
          return process.env[match] || envVars[match] || "";
        });
        varValue = varValue.replace(/\$([A-Za-z_][A-Za-z0-9_]*)/g, (_, match) => {
          return process.env[match] || envVars[match] || "";
        });

        envVars[varName] = varValue;
        console.log(`[getUserEnv] 从配置文件读取环境变量: ${varName}=${varValue}`);
      }
    }
  } catch (error) {
    console.warn(`[getUserEnv] 解析配置文件失败 ${configPath}:`, error);
  }

  return envVars;
}

/**
 * 获取实际用户的环境变量
 * 在 sudo 环境中，进程以 root 运行，
 * 但实际用户是普通用户（如 developer），需要使用实际用户的环境变量
 * 
 * 该函数会：
 * 1. 检测 sudo 环境，如果存在则切换到实际用户的 HOME 目录
 * 2. 读取用户的 shell 配置文件（.bashrc、.profile、.zshrc）
 * 3. 解析配置文件中的环境变量定义
 * 4. 将这些环境变量合并到返回的环境变量对象中
 * 
 * @returns 包含实际用户环境变量的对象
 */
export function getUserEnv(): Record<string, string> {
  const env: Record<string, string> = Object.fromEntries(
    Object.entries(process.env).filter(([_, value]) => value !== undefined)
  ) as Record<string, string>;

  // 检查是否在 sudo 环境中（SUDO_USER 存在）
  const sudoUser = process.env.SUDO_USER;
  let userHome = env.HOME;
  
  if (sudoUser) {
    try {
      console.log(`[getUserEnv] 检测到 sudo 环境，实际用户: ${sudoUser}`);
      // 获取实际用户的 HOME 目录
      userHome = `/home/${sudoUser}`;
      if (fs.existsSync(userHome)) {
        env.HOME = userHome;
        env.USER = sudoUser;
        
        // 构建用户路径，优先级从高到低
        const userPaths = [
          `${userHome}/.local/bin`,
          `${userHome}/bin`,
          `${userHome}/node_modules/.bin`,
          `${userHome}/.npm-global/bin`,
        ];
        
        // 将用户路径放在 PATH 的最前面
        const userPath = userPaths.join(":");
        env.PATH = `${userPath}:${env.PATH}`;
        
        // 尝试读取用户的 Node.js 配置
        const nvmDir = `${userHome}/.nvm`;
        if (fs.existsSync(nvmDir)) {
          // 如果用户使用 nvm，尝试获取当前使用的 Node.js 版本
          try {
            const defaultVersionFile = `${nvmDir}/alias/default`;
            if (fs.existsSync(defaultVersionFile)) {
              const defaultVersion = fs.readFileSync(defaultVersionFile, "utf-8").trim();
              const nvmBin = `${nvmDir}/versions/node/${defaultVersion}/bin`;
              if (fs.existsSync(nvmBin)) {
                env.PATH = `${nvmBin}:${env.PATH}`;
                console.log(`[getUserEnv] 添加 nvm Node.js 路径: ${nvmBin}`);
              }
            }
          } catch (error) {
            console.warn("[getUserEnv] 读取 nvm 配置失败:", error);
          }
        }
        
        console.log("[getUserEnv] 已更新环境变量:", {
          HOME: env.HOME,
          USER: env.USER,
          PATH: env.PATH?.split(":").slice(0, 4).join(":") + "..."
        });
      } else {
        console.warn(`[getUserEnv] 用户 HOME 目录不存在: ${userHome}`);
      }
    } catch (error) {
      console.warn("[getUserEnv] 获取用户环境变量失败:", error);
    }
  }

  // 读取用户的 shell 配置文件中的环境变量
  if (userHome) {
    const configFiles = [
      path.join(userHome, ".bashrc"),
      path.join(userHome, ".profile"),
      path.join(userHome, ".zshrc"),
      path.join(userHome, ".bash_profile"),
      path.join(userHome, ".zprofile"),
    ];

    for (const configFile of configFiles) {
      const envVars = parseEnvFromFile(configFile);
      // 合并环境变量，配置文件中的变量优先级高于当前环境
      Object.assign(env, envVars);
    }
  }

  return env;
}