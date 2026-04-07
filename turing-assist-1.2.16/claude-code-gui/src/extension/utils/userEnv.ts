import * as fs from "fs";

/**
 * 获取实际用户的环境变量
 * 在 sudo 环境中，进程以 root 运行，
 * 但实际用户是普通用户（如 developer），需要使用实际用户的环境变量
 * 
 * @returns 包含实际用户环境变量的对象
 */
export function getUserEnv(): Record<string, string> {
  const env: Record<string, string> = Object.fromEntries(
    Object.entries(process.env).filter(([_, value]) => value !== undefined)
  ) as Record<string, string>;

  // 检查是否在 sudo 环境中（SUDO_USER 存在）
  const sudoUser = process.env.SUDO_USER;
  if (sudoUser) {
    try {
      console.log(`[getUserEnv] 检测到 sudo 环境，实际用户: ${sudoUser}`);
      // 获取实际用户的 HOME 目录
      const userHome = `/home/${sudoUser}`;
      if (fs.existsSync(userHome)) {
        env.HOME = userHome;
        env.USER = sudoUser;
        // 更新 PATH 以包含用户的本地 bin 目录
        const userPath = `${userHome}/.local/bin:${userHome}/bin`;
        // 将用户路径放在 PATH 的前面
        env.PATH = `${userPath}:${env.PATH}`;
        console.log("[getUserEnv] 已更新环境变量:", {
          HOME: env.HOME,
          USER: env.USER,
          PATH: env.PATH?.split(":").slice(0, 3).join(":") + "..."
        });
      } else {
        console.warn(`[getUserEnv] 用户 HOME 目录不存在: ${userHome}`);
      }
    } catch (error) {
      console.warn("[getUserEnv] 获取用户环境变量失败:", error);
    }
  }

  return env;
}