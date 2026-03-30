const fs = require("fs");
const path = require("path");

const ncp = require("ncp").ncp;
const { rimrafSync } = require("rimraf");

const {
  validateFilesPresent,
  execCmdSync,
  autodetectPlatformAndArch,
} = require("../../../scripts/util/index");

const { generateAndCopyConfigYamlSchema } = require("./generate-copy-config");

// Clear folders that will be packaged to ensure clean slate
rimrafSync(path.join(__dirname, "..", "bin"));
rimrafSync(path.join(__dirname, "..", "out"));
fs.mkdirSync(path.join(__dirname, "..", "out", "node_modules"), {
  recursive: true,
});
const guiDist = path.join(__dirname, "..", "..", "..", "gui", "dist");
if (!fs.existsSync(guiDist)) {
  fs.mkdirSync(guiDist, { recursive: true });
}

// Get the target to package for
let target = undefined;
const args = process.argv;
if (args[2] === "--target") {
  target = args[3];
}

let os;
let arch;
if (!target) {
  [os, arch] = autodetectPlatformAndArch();
} else {
  [os, arch] = target.split("-");
}

if (os === "alpine") {
  os = "linux";
}
if (arch === "armhf") {
  arch = "arm64";
}
target = `${os}-${arch}`;
console.log("[info] Using target: ", target);

const exe = os === "win32" ? ".exe" : "";

const isInGitHubAction = !!process.env.GITHUB_ACTIONS;

const isArmTarget =
  target === "darwin-arm64" ||
  target === "linux-arm64" ||
  target === "win32-arm64";

const isWinTarget = target?.startsWith("win");
const isLinuxTarget = target?.startsWith("linux");
const isMacTarget = target?.startsWith("darwin");

(async () => {
  console.log("[info] Packaging extension for target ", target);

  // Copy config schemas to intellij
  await generateAndCopyConfigYamlSchema();

  if (!process.cwd().endsWith("vscode")) {
    // This is sometimes run from root dir instead (e.g. in VS Code tasks)
    process.chdir("extensions/vscode");
  }

  // Install node_modules //
  execCmdSync("npm install");
  console.log("[info] npm install in extensions/vscode completed");

  process.chdir("../../gui");

  execCmdSync("npm install");
  console.log("[info] npm install in gui completed");

  if (isInGitHubAction) {
    execCmdSync("npm run build");
  }

  // Copy over the dist folder to the JetBrains extension //
  const intellijExtensionWebviewPath = path.join(
    "..",
    "extensions",
    "intellij",
    "src",
    "main",
    "resources",
    "webview",
  );

  const indexHtmlPath = path.join(intellijExtensionWebviewPath, "index.html");
  fs.copyFileSync(indexHtmlPath, "tmp_index.html");
  rimrafSync(intellijExtensionWebviewPath);
  fs.mkdirSync(intellijExtensionWebviewPath, { recursive: true });

  await new Promise((resolve, reject) => {
    ncp("dist", intellijExtensionWebviewPath, (error) => {
      if (error) {
        console.warn(
          "[error] Error copying React app build to JetBrains extension: ",
          error,
        );
        reject(error);
      }
      resolve();
    });
  });

  // Put back index.html
  if (fs.existsSync(indexHtmlPath)) {
    rimrafSync(indexHtmlPath);
  }
  fs.copyFileSync("tmp_index.html", indexHtmlPath);
  fs.unlinkSync("tmp_index.html");

  console.log("[info] Copied gui build to JetBrains extension");

  // Then copy over the dist folder to the VSCode extension //
  console.log("[info] Copying gui build to VSCode extension...");
  const vscodeGuiPath = path.join("../extensions/vscode/gui");
  fs.mkdirSync(vscodeGuiPath, { recursive: true });
  await new Promise((resolve, reject) => {
    ncp("dist", vscodeGuiPath, (error) => {
      if (error) {
        console.log(
          "Error copying React app build to VSCode extension: ",
          error,
        );
        reject(error);
      } else {
        console.log("[info] Copied gui build to VSCode extension");
        resolve();
      }
    });
  });

  // Build and copy claude-code-gui to VSCode extension //
  console.log("[info] Building claude-code-gui");
  process.chdir("../claude-code-gui");

  // Install dependencies and build claude-code-gui
  console.log("[info] Running npm install in claude-code-gui...");
  execCmdSync("npm install");
  console.log("[info] npm install in claude-code-gui completed");
  console.log("[info] Running npm run build in claude-code-gui...");
  execCmdSync("npm run build");
  console.log("[info] npm run build in claude-code-gui completed");

  // Copy claude-code-gui dist to VSCode extension
  const claudeGuiPath = path.join("../extensions/vscode/dist");
  fs.mkdirSync(claudeGuiPath, { recursive: true });

  await new Promise((resolve, reject) => {
    ncp("dist", claudeGuiPath, (error) => {
      if (error) {
        console.log(
          "Error copying claude-code-gui build to VSCode extension: ",
          error,
        );
        reject(error);
      } else {
        console.log("Copied claude-code-gui build to VSCode extension");
        resolve();
      }
    });
  });

  // Copy claude-code-gui extension.js to out directory
  fs.copyFileSync(
    path.join("dist", "extension.js"),
    path.join("../extensions/vscode/out", "claude-extension.js"),
  );
  console.log("[info] Copied claude-code-gui extension.js");

  // Return to VSCode extension directory and then to gui
  const guiDir = path.join(__dirname, "..", "..", "..", "gui");
  process.chdir(guiDir);

  if (!fs.existsSync(path.join("dist", "assets", "index.js"))) {
    throw new Error("gui build did not produce index.js");
  }
  if (!fs.existsSync(path.join("dist", "assets", "index.css"))) {
    throw new Error("gui build did not produce index.css");
  }

  // Copy over native / wasm modules //
  process.chdir("../extensions/vscode");

  fs.mkdirSync("bin", { recursive: true });

  // onnxruntime-node
  await new Promise((resolve, reject) => {
    ncp(
      path.join(__dirname, "../../../core/node_modules/onnxruntime-node/bin"),
      path.join(__dirname, "../bin"),
      {
        dereference: true,
      },
      (error) => {
        if (error) {
          console.warn("[info] Error copying onnxruntime-node files", error);
          reject(error);
        }
        resolve();
      },
    );
  });
  if (target) {
    // If building for production, only need the binaries for current platform
    try {
      if (!target.startsWith("darwin")) {
        rimrafSync(path.join(__dirname, "../bin/napi-v3/darwin"));
      }
      if (!target.startsWith("linux")) {
        rimrafSync(path.join(__dirname, "../bin/napi-v3/linux"));
      }
      if (!target.startsWith("win")) {
        rimrafSync(path.join(__dirname, "../bin/napi-v3/win32"));
      }

      // Also don't want to include cuda/shared/tensorrt binaries, they are too large
      if (target.startsWith("linux")) {
        const filesToRemove = [
          "libonnxruntime_providers_cuda.so",
          "libonnxruntime_providers_shared.so",
          "libonnxruntime_providers_tensorrt.so",
        ];
        filesToRemove.forEach((file) => {
          const filepath = path.join(
            __dirname,
            "../bin/napi-v3/linux/x64",
            file,
          );
          if (fs.existsSync(filepath)) {
            fs.rmSync(filepath);
          }
        });
      }
    } catch (e) {
      console.warn("[info] Error removing unused binaries", e);
    }
  }
  console.log("[info] Copied onnxruntime-node");

  // tree-sitter-wasm
  fs.mkdirSync("out", { recursive: true });

  await new Promise((resolve, reject) => {
    ncp(
      path.join(__dirname, "../../../core/node_modules/tree-sitter-wasms/out"),
      path.join(__dirname, "../out/tree-sitter-wasms"),
      { dereference: true },
      (error) => {
        if (error) {
          console.warn("[error] Error copying tree-sitter-wasm files", error);
          reject(error);
        } else {
          resolve();
        }
      },
    );
  });

  const filesToCopy = [
    "../../../core/vendor/tree-sitter.wasm",
    "../../../core/llm/llamaTokenizerWorkerPool.mjs",
    "../../../core/llm/llamaTokenizer.mjs",
    "../../../core/llm/tiktokenWorkerPool.mjs",
    "../../../core/util/start_ollama.sh",
  ];

  for (const f of filesToCopy) {
    fs.copyFileSync(
      path.join(__dirname, f),
      path.join(__dirname, "..", "out", path.basename(f)),
    );
    console.log(`[info] Copied ${path.basename(f)}`);
  }

  // tree-sitter tag query files
  // ncp(
  //   path.join(
  //     __dirname,
  //     "../../../core/node_modules/llm-code-highlighter/dist/tag-qry",
  //   ),
  //   path.join(__dirname, "../out/tag-qry"),
  //   (error) => {
  //     if (error)
  //       console.warn("Error copying code-highlighter tag-qry files", error);
  //   },
  // );

  // textmate-syntaxes
  await new Promise((resolve, reject) => {
    ncp(
      path.join(__dirname, "../textmate-syntaxes"),
      path.join(__dirname, "../gui/textmate-syntaxes"),
      (error) => {
        if (error) {
          console.warn("[error] Error copying textmate-syntaxes", error);
          reject(error);
        } else {
          resolve();
        }
      },
    );
  });

  async function installNodeModuleInTempDirAndCopyToCurrent(
    packageName,
    toCopy,
  ) {
    console.log(`Copying ${packageName} to ${toCopy}`);
    // This is a way to install only one package without npm trying to install all the dependencies
    // Create a temporary directory for installing the package
    const adjustedName = packageName.replace(/@/g, "").replace("/", "-");

    const tempDir = `/tmp/continue-node_modules-${adjustedName}`;
    const currentDir = process.cwd();

    // Remove the dir we will be copying to
    rimrafSync(`node_modules/${toCopy}`);

    // Ensure the temporary directory exists
    fs.mkdirSync(tempDir, { recursive: true });

    try {
      // Move to the temporary directory
      process.chdir(tempDir);

      // Initialize a new package.json and install the package
      execCmdSync(`npm init -y && npm i -f ${packageName} --no-save`);

      console.log(
        `Contents of: ${packageName}`,
        fs.readdirSync(path.join(tempDir, "node_modules", toCopy)),
      );

      // Without this it seems the file isn't completely written to disk
      // Ideally we validate file integrity in the validation at the end
      await new Promise((resolve) => setTimeout(resolve, 2000));

      // Copy the installed package back to the current directory
      await new Promise((resolve, reject) => {
        ncp(
          path.join(tempDir, "node_modules", toCopy),
          path.join(currentDir, "node_modules", toCopy),
          { dereference: true },
          (error) => {
            if (error) {
              console.error(
                `[error] Error copying ${packageName} package`,
                error,
              );
              reject(error);
            } else {
              resolve();
            }
          },
        );
      });
    } finally {
      // Clean up the temporary directory
      // rimrafSync(tempDir);

      // Return to the original directory
      process.chdir(currentDir);
    }
  }

  // Handle cross-platform native modules for ARM targets
  // When building for ARM on x64 machine, we need to download pre-built binaries
  const currentPlatform = process.platform + "-" + process.arch;
  const isCrossPlatformBuild = target !== currentPlatform;

  if (isArmTarget || isCrossPlatformBuild) {
    // lancedb binary
    const packageToInstall = {
      "darwin-arm64": "@lancedb/vectordb-darwin-arm64",
      "darwin-x64": "@lancedb/vectordb-darwin-x64",
      "linux-arm64": "@lancedb/vectordb-linux-arm64-gnu",
      "linux-x64": "@lancedb/vectordb-linux-x64-gnu",
      "win32-x64": "@lancedb/vectordb-win32-x64-msvc",
      "win32-arm64": "@lancedb/vectordb-win32-arm64-msvc",
    }[target];
    console.log(
      "[info] Downloading pre-built lancedb binary: " + packageToInstall,
    );

    await installNodeModuleInTempDirAndCopyToCurrent(
      packageToInstall,
      "@lancedb",
    );

    // Replace the installed with pre-built
    console.log("[info] Checking sqlite3 binary for " + target);
    const sqliteBuildPath = path.join(__dirname, "../../../core/node_modules/sqlite3/build/Release/node_sqlite3.node");

    if (!fs.existsSync(sqliteBuildPath)) {
      console.log("[info] Downloading pre-built sqlite3 binary");
      rimrafSync("../../core/node_modules/sqlite3/build");
      const downloadUrl = {
        "darwin-arm64":
          "https://github.com/TryGhost/node-sqlite3/releases/download/v5.1.7/sqlite3-v5.1.7-napi-v6-darwin-arm64.tar.gz",
        "darwin-x64":
          "https://github.com/TryGhost/node-sqlite3/releases/download/v5.1.7/sqlite3-v5.1.7-napi-v6-darwin-x64.tar.gz",
        "linux-arm64":
          "https://github.com/TryGhost/node-sqlite3/releases/download/v5.1.7/sqlite3-v5.1.7-napi-v3-linux-arm64.tar.gz",
        "linux-x64":
          "https://github.com/TryGhost/node-sqlite3/releases/download/v5.1.7/sqlite3-v5.1.7-napi-v3-linux-x64.tar.gz",
        "win32-x64":
          "https://github.com/TryGhost/node-sqlite3/releases/download/v5.1.7/sqlite3-v5.1.7-napi-v3-win32-ia32.tar.gz",
        // node-sqlite3 doesn't have a pre-built binary for win32-arm64
        "win32-arm64":
          "https://continue-server-binaries.s3.us-west-1.amazonaws.com/win32-arm64/node_sqlite3.tar.gz",
      }[target];
      execCmdSync(
        `curl -L -o ../../core/node_modules/sqlite3/build.tar.gz ${downloadUrl}`,
      );
      execCmdSync("cd ../../core/node_modules/sqlite3 && tar -xvzf build.tar.gz");
      fs.unlinkSync("../../core/node_modules/sqlite3/build.tar.gz");
    } else {
      console.log("[info] sqlite3 binary already exists, skipping download");
    }

    // Download esbuild binary for target platform
    console.log("[info] Downloading pre-built esbuild binary for " + target);

    // First install esbuild main package
    await installNodeModuleInTempDirAndCopyToCurrent(
      "esbuild@0.17.19",
      "esbuild",
    );

    // For cross-platform builds, we need BOTH:
    // - Current platform's esbuild (for running the build process on this machine)
    // - Target platform's esbuild (for the packaged extension to use on target machine)
    const currentEsbuildPackage = {
      "darwin-arm64": "@esbuild/darwin-arm64",
      "darwin-x64": "@esbuild/darwin-x64",
      "linux-arm64": "@esbuild/linux-arm64",
      "linux-x64": "@esbuild/linux-x64",
      "win32-x64": "@esbuild/win32-x64",
      "win32-arm64": "@esbuild/win32-arm64",
    }[currentPlatform];

    const targetEsbuildPackage = {
      "darwin-arm64": "@esbuild/darwin-arm64",
      "darwin-x64": "@esbuild/darwin-x64",
      "linux-arm64": "@esbuild/linux-arm64",
      "linux-x64": "@esbuild/linux-x64",
      "win32-x64": "@esbuild/win32-x64",
      "win32-arm64": "@esbuild/win32-arm64",
    }[target];

    // Always install current platform's esbuild first (needed for build process)
    console.log("[info] Installing esbuild for current platform: " + currentPlatform);
    rimrafSync("node_modules/@esbuild");
    await installNodeModuleInTempDirAndCopyToCurrent(
      currentEsbuildPackage + "@0.17.19",
      "@esbuild",
    );

    // If cross-platform, also add target platform's esbuild binary
    if (isCrossPlatformBuild) {
      console.log("[info] Also adding esbuild for target platform: " + target);
      const tempDir = `/tmp/continue-node_modules-esbuild-target`;
      const currentDir = process.cwd();

      fs.mkdirSync(tempDir, { recursive: true });
      try {
        process.chdir(tempDir);
        execCmdSync(`npm init -y && npm i -f ${targetEsbuildPackage}@0.17.19 --no-save`);

        // Copy only the target platform's subdirectory
        const targetDir = target.replace("-", "-"); // e.g., "linux-arm64"
        const srcPath = path.join(tempDir, "node_modules/@esbuild", targetDir);
        const destPath = path.join(currentDir, "node_modules/@esbuild", targetDir);

        if (fs.existsSync(srcPath)) {
          fs.mkdirSync(path.dirname(destPath), { recursive: true });
          await new Promise((resolve, reject) => {
            ncp(srcPath, destPath, { dereference: true }, (error) => {
              if (error) {
                console.error(`[error] Error copying target esbuild`, error);
                reject(error);
              } else {
                console.log(`[info] Added esbuild binary for ${target}`);
                resolve();
              }
            });
          });
        }
      } finally {
        process.chdir(currentDir);
      }
    }
  } else {
    // Download esbuild from npm in tmp and copy over
    console.log("npm installing esbuild binary");
    await installNodeModuleInTempDirAndCopyToCurrent(
      "esbuild@0.17.19",
      "@esbuild",
    );
  }

  console.log("[info] Copying sqlite node binding from core");
  await new Promise((resolve, reject) => {
    ncp(
      path.join(__dirname, "../../../core/node_modules/sqlite3/build"),
      path.join(__dirname, "../out/build"),
      { dereference: true },
      (error) => {
        if (error) {
          console.warn("[error] Error copying sqlite3 files", error);
          reject(error);
        } else {
          resolve();
        }
      },
    );
  });

  // Copied here as well for the VS Code test suite
  await new Promise((resolve, reject) => {
    ncp(
      path.join(__dirname, "../../../core/node_modules/sqlite3/build"),
      path.join(__dirname, "../out"),
      { dereference: true },
      (error) => {
        if (error) {
          console.warn("[error] Error copying sqlite3 files", error);
          reject(error);
        } else {
          resolve();
        }
      },
    );
  });

  // Copy node_modules for pre-built binaries
  const NODE_MODULES_TO_COPY = [
    "esbuild",
    "@esbuild",
    "@lancedb",
    "@vscode/ripgrep",
    "workerpool",
  ];

  fs.mkdirSync("out/node_modules", { recursive: true });

  await Promise.all(
    NODE_MODULES_TO_COPY.map(
      (mod) =>
        new Promise((resolve, reject) => {
          fs.mkdirSync(`out/node_modules/${mod}`, { recursive: true });
          ncp(
            `node_modules/${mod}`,
            `out/node_modules/${mod}`,
            { dereference: true },
            function (error) {
              if (error) {
                console.error(`[error] Error copying ${mod}`, error);
                reject(error);
              } else {
                console.log(`[info] Copied ${mod}`);
                resolve();
              }
            },
          );
        }),
    ),
  );

  console.log(`[info] Copied ${NODE_MODULES_TO_COPY.join(", ")}`);

  // Copy over any worker files
  fs.cpSync(
    "node_modules/jsdom/lib/jsdom/living/xhr/xhr-sync-worker.js",
    "out/xhr-sync-worker.js",
  );

  // Validate the all of the necessary files are present
  validateFilesPresent([
    // Queries used to create the index for @code context provider
    "tree-sitter/code-snippet-queries/c_sharp.scm",

    // Queries used for @outline and @highlights context providers
    "tag-qry/tree-sitter-c_sharp-tags.scm",

    // onnx runtime bindngs
    `bin/napi-v3/${os}/${arch}/onnxruntime_binding.node`,
    `bin/napi-v3/${os}/${arch}/${
      isMacTarget
        ? "libonnxruntime.1.14.0.dylib"
        : isLinuxTarget
          ? "libonnxruntime.so.1.14.0"
          : "onnxruntime.dll"
    }`,

    // Code/styling for the sidebar
    "gui/assets/index.js",
    "gui/assets/index.css",

    // Tutorial
    "continue_tutorial.py",
    "config_schema.json",

    // Embeddings model
    "models/all-MiniLM-L6-v2/config.json",
    "models/all-MiniLM-L6-v2/special_tokens_map.json",
    "models/all-MiniLM-L6-v2/tokenizer_config.json",
    "models/all-MiniLM-L6-v2/tokenizer.json",
    "models/all-MiniLM-L6-v2/vocab.txt",
    "models/all-MiniLM-L6-v2/onnx/model_quantized.onnx",

    // node_modules (it's a bit confusing why this is necessary)
    `node_modules/@vscode/ripgrep/bin/rg${exe}`,

    // out directory (where the extension.js lives)
    // "out/extension.js", This is generated afterward by vsce
    // web-tree-sitter
    "out/tree-sitter.wasm",
    // Worker required by jsdom
    "out/xhr-sync-worker.js",
    // SQLite3 Node native module
    "out/build/Release/node_sqlite3.node",

    // out/node_modules (to be accessed by extension.js)
    `out/node_modules/@vscode/ripgrep/bin/rg${exe}`,
    `out/node_modules/@esbuild/${
      target === "win32-arm64"
        ? "esbuild.exe"
        : target === "win32-x64"
          ? "win32-x64/esbuild.exe"
          : `${target}/bin/esbuild`
    }`,
    `out/node_modules/@lancedb/vectordb-${target}${isWinTarget ? "-msvc" : ""}${isLinuxTarget ? "-gnu" : ""}/index.node`,
    `out/node_modules/esbuild/lib/main.js`,
    `out/node_modules/esbuild/bin/esbuild`,
  ]);
  
  console.log("[info] Prepackage completed successfully!");
  process.exit(0); 
})();
