/**
 * 完整打包脚本 - 包含预处理和打包两个阶段
 *
 * 用法:
 *   node scripts/package-all-arm64.js --target linux-arm64           # 完整打包
 *   node scripts/package-all-arm64.js --target linux-arm64 --pre-release  # 预发布版本
 *   node scripts/package-all-arm64.js --target linux-arm64 --prepackage-only  # 只执行预处理
 *   node scripts/package-all-arm64.js --target linux-arm64 --package-only     # 只执行打包
 */

const { execSync } = require("child_process");
const fs = require("fs");
const path = require("path");
const { rimrafSync } = require("rimraf");

// 解析命令行参数
const args = process.argv.slice(2);
const getArgValue = (argName) => {
  const index = args.indexOf(argName);
  return index !== -1 && index + 1 < args.length ? args[index + 1] : null;
};

const target = getArgValue("--target");
const isPreRelease = args.includes("--pre-release");
const prepackageOnly = args.includes("--prepackage-only");
const packageOnly = args.includes("--package-only");
const noClean = args.includes("--no-clean");

// 获取脚本所在目录
const scriptsDir = __dirname;
const vscodeDir = path.dirname(scriptsDir);

// 日志函数
function log(level, message) {
  const timestamp = new Date().toLocaleTimeString();
  const prefix = level === "error" ? "[error]" : level === "warn" ? "[warn]" : "[info]";
  console.log(`[${timestamp}] ${prefix} ${message}`);
}

// 清理旧构建文件
function cleanBuildFiles() {
  if (noClean) {
    log("info", "Skipping clean due to --no-clean flag");
    return;
  }

  log("info", "Cleaning old build files...");

  const dirsToClean = [
    path.join(vscodeDir, "build"),
    path.join(vscodeDir, "out"),
    path.join(vscodeDir, "bin"),
  ];

  dirsToClean.forEach((dir) => {
    if (fs.existsSync(dir)) {
      rimrafSync(dir);
      log("info", `Removed: ${path.relative(vscodeDir, dir)}`);
    }
  });

  // 清理 gui 目录
  const guiDir = path.join(vscodeDir, "gui");
  if (fs.existsSync(guiDir)) {
    rimrafSync(guiDir);
    log("info", "Removed: gui");
  }

  log("info", "Clean completed");
}

// 执行 prepackage
function runPrepackage() {
  log("info", "========================================");
  log("info", "Step 1: Running prepackage...");
  log("info", "========================================");

  const prepackageScript = path.join(scriptsDir, "prepackage-arm64.js");
  let command = `node "${prepackageScript}"`;
  if (target) {
    command += ` --target ${target}`;
  }

  log("info", `Executing: ${command}`);

  try {
    execSync(command, {
      cwd: vscodeDir,
      stdio: "inherit",
    });
    log("info", "Prepackage completed successfully");
    return true;
  } catch (error) {
    log("error", "Prepackage failed!");
    return false;
  }
}

// 执行 package
function runPackage() {
  log("info", "========================================");
  log("info", "Step 2: Running package...");
  log("info", "========================================");

  const packageScript = path.join(scriptsDir, "package-arm64.js");
  let command = `node "${packageScript}"`;
  if (target) {
    command += ` --target ${target}`;
  }
  if (isPreRelease) {
    command += " --pre-release";
  }

  log("info", `Executing: ${command}`);

  try {
    execSync(command, {
      cwd: vscodeDir,
      stdio: "inherit",
    });
    log("info", "Package completed successfully");
    return true;
  } catch (error) {
    log("error", "Package failed!");
    return false;
  }
}

// 打印使用帮助
function printHelp() {
  console.log(`
使用方法:
  node scripts/package-all-arm64.js [options]

选项:
  --target <platform>    目标平台 (例如: linux-arm64, linux-x64, win32-x64)
  --pre-release          打包预发布版本
  --prepackage-only      只执行预处理步骤
  --package-only         只执行打包步骤
  --no-clean             不清理旧的构建文件

示例:
  node scripts/package-all-arm64.js --target linux-arm64
  node scripts/package-all-arm64.js --target linux-arm64 --pre-release
  node scripts/package-all-arm64.js --target linux-arm64 --prepackage-only
  node scripts/package-all-arm64.js --target linux-x64 --package-only
`);
}

// 主函数
function main() {
  // 显示帮助
  if (args.includes("--help") || args.includes("-h")) {
    printHelp();
    process.exit(0);
  }

  // 打印配置信息
  log("info", "========================================");
  log("info", "CANN-ASSIST Build Script");
  log("info", "========================================");
  log("info", `Target: ${target || "auto-detect"}`);
  log("info", `Pre-release: ${isPreRelease}`);
  log("info", `Mode: ${prepackageOnly ? "prepackage-only" : packageOnly ? "package-only" : "full"}`);
  log("info", `Clean: ${!noClean}`);
  log("info", "========================================");
  console.log("");

  // 清理旧文件
  if (!packageOnly) {
    cleanBuildFiles();
    console.log("");
  }

  // 执行构建步骤
  if (prepackageOnly) {
    // 只执行 prepackage
    const success = runPrepackage();
    process.exit(success ? 0 : 1);
  } else if (packageOnly) {
    // 只执行 package
    const success = runPackage();
    process.exit(success ? 0 : 1);
  } else {
    // 完整流程：先 prepackage，再 package
    const prepackageSuccess = runPrepackage();
    if (!prepackageSuccess) {
      log("error", "Build aborted due to prepackage failure");
      process.exit(1);
    }

    console.log("");
    const packageSuccess = runPackage();
    if (!packageSuccess) {
      log("error", "Build aborted due to package failure");
      process.exit(1);
    }

    console.log("");
    log("info", "========================================");
    log("info", "Build completed successfully!");
    log("info", "========================================");
    process.exit(0);
  }
}

main();
