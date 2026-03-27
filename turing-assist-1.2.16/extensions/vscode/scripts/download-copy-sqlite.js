const { fork } = require("child_process");
const fs = require("fs");
const path = require("path");

const { ProxyAgent } = require("undici");
const { rimrafSync } = require("rimraf");

const { execCmdSync } = require("../../../scripts/util");

const continueDir = path.join(__dirname, "..", "..", "..");

const SQLITE_DOWNLOAD_URLS = {
  "darwin-arm64": "https://turing-assitant-config.obs.cn-north-4.myhuaweicloud.com/dependencies/darwin-arm64/sqlite3-v5.1.7-napi-v6-darwin-arm64.tar.gz",
  "darwin-x64": "https://turing-assitant-config.obs.cn-north-4.myhuaweicloud.com/dependencies/darwin-x64/sqlite3-v5.1.7-napi-v6-darwin-x64.tar.gz",
  "linux-arm64": "https://turing-assitant-config.obs.cn-north-4.myhuaweicloud.com/dependencies/linux-arm64/sqlite3-v5.1.7-napi-v6-linux-arm64.tar.gz",
  "linux-x64": "https://turing-assitant-config.obs.cn-north-4.myhuaweicloud.com/dependencies/linux-x64/sqlite3-v5.1.7-napi-v6-linux-x64.tar.gz",
  "win32-x64": "https://turing-assitant-config.obs.cn-north-4.myhuaweicloud.com/dependencies/win32-x64/sqlite3-v5.1.7-napi-v6-win32-x64.tar.gz",
  "win32-arm64": "https://turing-assitant-config.obs.cn-north-4.myhuaweicloud.com/dependencies/win32-arm64/node_sqlite3.tar.gz",
};

/**
 * download a file using fetch API
 * @param {string} url
 * @param {string} outputPath
 */
async function downloadFile(url, outputPath) {
  // Use proxy if set in environment variables
  const proxy = process.env.https_proxy || process.env.HTTPS_PROXY;
  const agent = proxy ? new ProxyAgent(proxy) : undefined;

  const response = await fetch(url, {
    redirect: "follow", // Automatically follow redirects
    dispatcher: agent,
  });

  if (!response.ok) {
    throw new Error(`Failed to download file, status code: ${response.status}`);
  }

  // Create output directory if it doesn't exist
  const outputDir = path.dirname(outputPath);
  if (!fs.existsSync(outputDir)) {
    fs.mkdirSync(outputDir, { recursive: true });
  }

  // Get the response as an array buffer and write it to the file
  const buffer = await response.arrayBuffer();
  fs.writeFileSync(outputPath, Buffer.from(buffer));
}

/**
 * Get download URL for specific target
 * @param {string} target platform specific target
 * @returns {string} download URL
 */
function getSqliteDownloadUrl(target) {
  const url = SQLITE_DOWNLOAD_URLS[target];
  if (!url) {
    throw new Error(`Unsupported target: ${target}`);
  }
  return url;
}

/**
 * Download sqlite3 binary to target directory
 * @param {string} target platform specific target
 * @param {string} targetDir the directory to download into
 */
async function downloadSqlite(target, targetDir) {
  const downloadUrl = getSqliteDownloadUrl(target);
  await downloadFile(downloadUrl, targetDir);
}

async function installAndCopySqlite(target) {
  const sqliteDir = path.join(continueDir, "core/node_modules/sqlite3");
  const buildPath = path.join(sqliteDir, "build");
  const tarPath = path.join(sqliteDir, "build.tar.gz");

  console.log(`[info] Checking sqlite3 binary for target: ${target}`);

  // 1. Check if build directory exists and has content
  if (fs.existsSync(buildPath) && fs.readdirSync(buildPath).length > 0) {
    console.log("[info] Found existing sqlite3 build, skipping download");
    return;
  }

  // 2. Clean up existing build directory if it exists but is empty
  if (fs.existsSync(buildPath)) {
    console.log("[info] Cleaning empty build directory");
    rimrafSync(buildPath);
  }

  // 3. Download the binary
  console.log("[info] Downloading pre-built sqlite3 binary");
  
  try {
    await downloadSqlite(target, tarPath);
    console.log("[info] Successfully downloaded sqlite3 binary");
    
    // 4. Extract the tar.gz file
    execCmdSync(`cd "${sqliteDir}" && tar -xvzf build.tar.gz`);
    console.log("[info] Successfully extracted sqlite3 binary");
    
    // 5. Clean up the tar file
    fs.unlinkSync(tarPath);
    
    // 6. Verify the build directory exists and has content
    if (!fs.existsSync(buildPath) || fs.readdirSync(buildPath).length === 0) {
      throw new Error("Build directory is empty after extraction");
    }
    
    console.log("[info] Sqlite3 binary installed successfully");
  } catch (error) {
    console.error("[error] Failed to download/install sqlite3 binary:", error.message);
    
    // Clean up partial downloads
    if (fs.existsSync(tarPath)) {
      fs.unlinkSync(tarPath);
    }
    if (fs.existsSync(buildPath) && fs.readdirSync(buildPath).length === 0) {
      rimrafSync(buildPath);
    }
    
    throw error;
  }
}

async function installAndCopyEsbuild(target) {
  // Download and unzip esbuild
  console.log("[info] Downloading pre-built esbuild binary");
  rimrafSync("node_modules/@esbuild");
  fs.mkdirSync("node_modules/@esbuild", { recursive: true });
  await downloadFile(
    `https://continue-server-binaries.s3.us-west-1.amazonaws.com/${target}/esbuild.zip`,
    "node_modules/@esbuild/esbuild.zip",
  );
  execCmdSync("cd node_modules/@esbuild && unzip esbuild.zip");
  fs.unlinkSync("node_modules/@esbuild/esbuild.zip");
}

process.on("message", (msg) => {
  const { operation, target } = msg.payload;
  if (operation === "sqlite") {
    installAndCopySqlite(target)
      .then(() => process.send({ done: true }))
      .catch((error) => {
        console.error(error); // show the error in the parent process
        process.send({ error: true });
      });
  }
  if (operation === "esbuild") {
    installAndCopyEsbuild(target)
      .then(() => process.send({ done: true }))
      .catch((error) => {
        console.error(error); // show the error in the parent process
        process.send({ error: true });
      });
  }
});

/**
 * @param {string} target the platform to build for
 */
async function copySqlite(target) {
  const child = fork(__filename, { stdio: "inherit", cwd: process.cwd() });
  child.send({
    payload: {
      operation: "sqlite",
      target,
    },
  });

  return new Promise((resolve, reject) => {
    child.on("message", (msg) => {
      if (msg.error) {
        reject();
      } else {
        resolve();
      }
    });
  });
}

/**
 * @param {string} target the platform to build for
 */
async function copyEsbuild(target) {
  const child = fork(__filename, { stdio: "inherit", cwd: process.cwd() });
  child.send({
    payload: {
      operation: "esbuild",
      target,
    },
  });

  return new Promise((resolve, reject) => {
    child.on("message", (msg) => {
      if (msg.error) {
        reject();
      } else {
        resolve();
      }
    });
  });
}

module.exports = {
  downloadSqlite,
  copySqlite,
  copyEsbuild,
};