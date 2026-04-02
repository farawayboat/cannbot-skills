const { execSync } = require('child_process');
const fs = require('fs');
const path = require('path');
const os = require('os');

function detectCurrentSystem() {
  const platform = os.platform();
  const arch = os.arch();
  
  console.log(`[INFO] Detected system: ${platform}-${arch}`);
  
  if (platform === 'win32') {
    return 'win32';
  } else if (platform === 'linux') {
    return 'linux';
  } else if (platform === 'darwin') {
    console.error('[ERROR] macOS detected. This script only supports Linux and Windows builds.');
    console.error('[INFO] Please run this script on Linux or Windows systems.');
    process.exit(1);
  } else {
    console.error(`[ERROR] Unsupported platform: ${platform}`);
    console.error('[INFO] This script only supports Linux and Windows builds.');
    process.exit(1);
  }
}

const target = detectCurrentSystem();

const OPENVSX_TOKEN = process.env.OPENVSX_TOKEN;
const AZURE_TOKEN = process.env.AZURE_TOKEN;

if (!OPENVSX_TOKEN) {
  console.error('Error: OPENVSX_TOKEN environment variable is required');
  process.exit(1);
}

if (!AZURE_TOKEN) {
  console.error('Error: AZURE_TOKEN environment variable is required');
  process.exit(1);
}

const projectRoot = path.join(__dirname, '..', '..', '..');
const vscodeDir = path.join(__dirname, '..');
const buildDir = path.join(vscodeDir, 'build');

function execCommand(command, cwd = projectRoot, throwError = true) {
  try {
    console.log(`[EXEC] ${command}`);
    const result = execSync(command, { cwd, stdio: 'inherit' });
    return result;
  } catch (error) {
    if (throwError) {
      console.error(`[ERROR] Command failed: ${command}`);
      throw error;
    }
    return null;
  }
}

function execCommandSilent(command, cwd = projectRoot) {
  try {
    const result = execSync(command, { cwd, stdio: ['pipe', 'pipe', 'pipe'] });
    return result.toString().trim();
  } catch (error) {
    return null;
  }
}

function checkSqliteArchitecture(targetPlatform) {
  const sqlitePath = path.join(projectRoot, 'core', 'node_modules', 'sqlite3', 'build', 'Release', 'node_sqlite3.node');
  
  if (!fs.existsSync(sqlitePath)) {
    console.error(`[ERROR] SQLite node module not found at: ${sqlitePath}`);
    throw new Error('SQLite node module not found');
  }

  console.log(`[INFO] Checking SQLite architecture for ${targetPlatform}...`);
  
  let fileCommand;
  if (process.platform === 'win32') {
    fileCommand = `file "${sqlitePath}"`;
  } else {
    fileCommand = `file "${sqlitePath}"`;
  }

  const fileOutput = execCommandSilent(fileCommand);
  console.log(`[INFO] File output: ${fileOutput}`);

  const lowerOutput = fileOutput.toLowerCase();
  
  if (targetPlatform.includes('arm64')) {
    if (lowerOutput.includes('aarch64') || lowerOutput.includes('arm64')) {
      console.log(`[SUCCESS] Confirmed ARM64 architecture`);
      return true;
    } else {
      console.error(`[ERROR] Expected ARM64 architecture but got: ${fileOutput}`);
      return false;
    }
  } else if (targetPlatform.includes('x64')) {
    if (lowerOutput.includes('x86-64') || lowerOutput.includes('x86_64') || lowerOutput.includes('amd64')) {
      console.log(`[SUCCESS] Confirmed x64 architecture`);
      return true;
    } else {
      console.error(`[ERROR] Expected x64 architecture but got: ${fileOutput}`);
      return false;
    }
  }

  console.error(`[ERROR] Unknown target platform: ${targetPlatform}`);
  return false;
}

function getPackageName(targetPlatform) {
  const packageJson = JSON.parse(fs.readFileSync(path.join(vscodeDir, 'package.json'), 'utf8'));
  const name = packageJson.name;
  const version = packageJson.version;
  return `${name}-${version}-${targetPlatform}.vsix`;
}

function publishToOpenVSX(packagePath) {
  console.log(`[INFO] Publishing to OpenVSX: ${packagePath}`);
  const command = `ovsx publish "${packagePath}" -p ${OPENVSX_TOKEN}`;
  execCommand(command, buildDir);
  console.log(`[SUCCESS] Published to OpenVSX: ${packagePath}`);
}

function publishToAzure(packagePath) {
  console.log(`[INFO] Publishing to Azure Marketplace: ${packagePath}`);
  const command = `npx vsce publish -p ${AZURE_TOKEN} "${packagePath}"`;
  execCommand(command, buildDir);
  console.log(`[SUCCESS] Published to Azure Marketplace: ${packagePath}`);
}

function publishPackage(targetPlatform) {
  const packageName = getPackageName(targetPlatform);
  const packagePath = path.join(buildDir, packageName);

  if (!fs.existsSync(packagePath)) {
    console.error(`[ERROR] Package not found: ${packagePath}`);
    throw new Error(`Package not found: ${packageName}`);
  }

  console.log(`[INFO] Publishing package: ${packageName}`);
  
  publishToOpenVSX(packagePath);
  publishToAzure(packagePath);
}

function buildWin32() {
  console.log('[INFO] Starting Windows build process...');

  const x64Target = 'win32-x64';
  console.log(`[INFO] Building for ${x64Target}...`);
  
  execCommand(`node scripts/prepackage.js --target ${x64Target}`, vscodeDir);
  
  if (!checkSqliteArchitecture(x64Target)) {
    throw new Error(`Architecture check failed for ${x64Target}`);
  }
  
  execCommand(`node scripts/package.js --target ${x64Target}`, vscodeDir);
  console.log(`[SUCCESS] Built ${x64Target}`);

  const arm64Target = 'win32-arm64';
  console.log(`[INFO] Building for ${arm64Target}...`);
  
  execCommand(`node scripts/prepackage.js --target ${arm64Target}`, vscodeDir);
  
  if (!checkSqliteArchitecture(arm64Target)) {
    throw new Error(`Architecture check failed for ${arm64Target}`);
  }
  
  execCommand(`node scripts/package.js --target ${arm64Target}`, vscodeDir);
  console.log(`[SUCCESS] Built ${arm64Target}`);
}

function buildLinux() {
  console.log('[INFO] Starting Linux build process...');

  const arm64Target = 'linux-arm64';
  console.log(`[INFO] Building for ${arm64Target}...`);
  
  execCommand(`node scripts/prepackage.js --target ${arm64Target}`, vscodeDir);
  
  if (!checkSqliteArchitecture(arm64Target)) {
    throw new Error(`Architecture check failed for ${arm64Target}`);
  }
  
  execCommand(`node scripts/package.js --target ${arm64Target}`, vscodeDir);
  console.log(`[SUCCESS] Built ${arm64Target}`);

  const x64Target = 'linux-x64';
  console.log(`[INFO] Building for ${x64Target}...`);
  
  execCommand(`node scripts/prepackage.js --target ${x64Target}`, vscodeDir);
  
  if (!checkSqliteArchitecture(x64Target)) {
    throw new Error(`Architecture check failed for ${x64Target}`);
  }
  
  execCommand(`node scripts/package.js --target ${x64Target}`, vscodeDir);
  console.log(`[SUCCESS] Built ${x64Target}`);
}

function main() {
  console.log('========================================');
  console.log('VSCode Extension Build and Publish');
  console.log('========================================');
  console.log(`Target: ${target}`);
  console.log(`Project Root: ${projectRoot}`);
  console.log(`VSCode Dir: ${vscodeDir}`);
  console.log('========================================\n');

  try {
    console.log('[INFO] Step 1: Installing dependencies...');
    execCommand('bash scripts/install-dependencies.sh', projectRoot);
    console.log('[SUCCESS] Dependencies installed\n');

    console.log(`[INFO] Step 2: Building for ${target}...`);
    if (target === 'win32') {
      buildWin32();
    } else if (target === 'linux') {
      buildLinux();
    }
    console.log('[SUCCESS] Build completed\n');

    console.log('[INFO] Step 3: Publishing packages...');
    if (target === 'win32') {
      publishPackage('win32-x64');
      publishPackage('win32-arm64');
    } else if (target === 'linux') {
      publishPackage('linux-arm64');
      publishPackage('linux-x64');
    }
    console.log('[SUCCESS] All packages published\n');

    console.log('========================================');
    console.log('Build and publish completed successfully!');
    console.log('========================================');
    process.exit(0);
  } catch (error) {
    console.error('\n========================================');
    console.error('Build and publish FAILED!');
    console.error('========================================');
    console.error(error.message);
    process.exit(1);
  }
}

main();