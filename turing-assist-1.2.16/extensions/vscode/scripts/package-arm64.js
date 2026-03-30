const { exec } = require("child_process");
const fs = require("fs");
const path = require("path");

const args = process.argv.slice(2);
let target;

if (args[0] === "--target") {
  target = args[1];
  console.log("[info] Target platform:", target);
} else {
  console.log("[info] No target specified, using default platform");
}

if (!fs.existsSync("build")) {
  fs.mkdirSync("build");
  console.log("[info] Created build directory");
}

const isPreRelease = args.includes("--pre-release");

let command = isPreRelease
  ? "npx vsce package --out ./build --pre-release --no-dependencies"
  : "npx vsce package --out ./build --no-dependencies --baseContentUrl https://gitee.com/ascend/ai_assistant/raw/main/";

if (target) {
  command += ` --target ${target}`;
}

console.log("[info] Packaging extension...");
console.log("[info] Executing:", command);
console.log("");

exec(command, (error, stdout, stderr) => {
  if (stdout) {
    console.log(stdout);
  }
  if (stderr) {
    console.error(stderr);
  }

  if (error) {
    console.error("[error] Package failed:", error.message);
    throw error;
  }

  const buildDir = path.join(__dirname, "..", "build");
  const vsixFiles = fs.readdirSync(buildDir).filter((f) => f.endsWith(".vsix"));

  if (vsixFiles.length > 0) {
    console.log("");
    console.log("[info] Package completed successfully!");

    vsixFiles.forEach((file) => {
      const oldPath = path.join(buildDir, file);

      if (target) {
        const baseFile = file.replace(".vsix", `-${target}`);
        let newFile = `${baseFile}.vsix`;
        let newPath = path.join(buildDir, newFile);

        if (fs.existsSync(newPath)) {
          let counter = 1;
          while (fs.existsSync(path.join(buildDir, `${baseFile}(${counter}).vsix`))) {
            counter++;
          }
          newFile = `${baseFile}(${counter}).vsix`;
          newPath = path.join(buildDir, newFile);
        }

        fs.renameSync(oldPath, newPath);
        const stats = fs.statSync(newPath);
        const sizeMB = (stats.size / (1024 * 1024)).toFixed(2);
        console.log(`[info] Output: build/${newFile} (${sizeMB} MB)`);
      } else {
        const stats = fs.statSync(oldPath);
        const sizeMB = (stats.size / (1024 * 1024)).toFixed(2);
        console.log(`[info] Output: build/${file} (${sizeMB} MB)`);
      }
    });
  } else {
    console.log("[info] Package completed successfully!");
  }
});
