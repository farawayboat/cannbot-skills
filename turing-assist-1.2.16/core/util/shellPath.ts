import { exec } from "child_process";
import { promisify } from "util";
import { getUserEnv } from "./userEnv";

const execAsync = promisify(exec);
export async function getEnvPathFromUserShell(
  remoteName?: string,
): Promise<string | undefined> {
  const isWindowsHostWithWslRemote =
    process.platform === "win32" && remoteName === "wsl";
  if (process.platform === "win32" && !isWindowsHostWithWslRemote) {
    return undefined;
  }

  // 获取实际用户的环境变量（如果在 sudo 环境中）
  const userEnv = getUserEnv();
  if (userEnv.PATH) {
    console.log("[shellPath] 使用用户环境变量的 PATH");
    return userEnv.PATH;
  }

  if (!process.env.SHELL) {
    return undefined;
  }

  try {
    // Source common profile files
    const command = `${process.env.SHELL} -l -c 'for f in ~/.zprofile ~/.zshrc ~/.bash_profile ~/.bashrc; do [ -f "$f" ] && source "$f" 2>/dev/null; done; echo $PATH'`;

    const { stdout } = await execAsync(command, {
      encoding: "utf8",
    });

    return stdout.trim();
  } catch (error) {
    return process.env.PATH; // Fallback to current PATH
  }
}