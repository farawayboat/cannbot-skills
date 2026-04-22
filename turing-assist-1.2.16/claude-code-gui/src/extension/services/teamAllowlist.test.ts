/**
 * teamAllowlist 单元测试
 *
 * 覆盖范围（见 plan/skill-platform/实施-改动3-设计.md §7）：
 *   - computeAllowList 纯函数：TC-01 ~ TC-05
 *   - matchAny：精确 / `*` glob / 通配 / 非法 pattern
 *   - readUserAllowlist：文件不存在 / JSON 坏 / version 错 / 正常
 *   - readCannbotManifest：文件不存在 / 正常
 */

import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import * as fs from "fs/promises";
import * as os from "os";
import * as path from "path";

import {
    computeAllowList,
    matchAny,
    readCannbotManifest,
    readUserAllowlist,
    getUserAllowlistPath,
    type CannbotManifest,
    type UserAllowlist,
} from "./teamAllowlist";

// ---------------------------------------------------------------------------
// computeAllowList
// ---------------------------------------------------------------------------

describe("computeAllowList", () => {
    it("TC-01: manifest=null, userAllow=null → 放行一切", () => {
        const r = computeAllowList(null, null);
        expect(r.skillPatterns).toEqual(["*"]);
        expect(r.taskPatterns).toEqual(["*"]);
    });

    it("TC-01b: manifest=null, userAllow 有值 → 仍然放行一切（非 team 模式下 userAllow 无意义）", () => {
        const userAllow: UserAllowlist = { version: 1, skills: ["my-*"], agents: ["my-agent"] };
        const r = computeAllowList(null, userAllow);
        expect(r.skillPatterns).toEqual(["*"]);
        expect(r.taskPatterns).toEqual(["*"]);
    });

    it("TC-02: 仅 manifest.installed_skills，无 userAllow", () => {
        const manifest: CannbotManifest = {
            installed_skills: ["a", "b"],
            installed_agents: ["agent-1"],
        };
        const r = computeAllowList(manifest, null);
        expect(r.skillPatterns).toEqual(["a", "b"]);
        expect(r.taskPatterns).toEqual(["agent-1"]);
    });

    it("TC-03: manifest + userAllow 并集", () => {
        const manifest: CannbotManifest = {
            installed_skills: ["a"],
            installed_agents: ["agent-1"],
        };
        const userAllow: UserAllowlist = { version: 1, skills: ["u-*"], agents: ["u-agent"] };
        const r = computeAllowList(manifest, userAllow);
        expect(r.skillPatterns).toEqual(["a", "u-*"]);
        expect(r.taskPatterns).toEqual(["agent-1", "u-agent"]);
    });

    it("TC-04: 两侧都含 'x' → 去重", () => {
        const manifest: CannbotManifest = {
            installed_skills: ["x", "a"],
            installed_agents: ["x", "agent-1"],
        };
        const userAllow: UserAllowlist = { version: 1, skills: ["x", "u-*"], agents: ["x"] };
        const r = computeAllowList(manifest, userAllow);
        expect(r.skillPatterns).toEqual(["x", "a", "u-*"]);
        expect(r.taskPatterns).toEqual(["x", "agent-1"]);
    });

    it("TC-05: manifest 字段缺失 → 视为空（仅 userAllow 生效）", () => {
        const manifest: CannbotManifest = { team: "foo" };
        const userAllow: UserAllowlist = { version: 1, skills: ["u-x"], agents: ["u-y"] };
        const r = computeAllowList(manifest, userAllow);
        expect(r.skillPatterns).toEqual(["u-x"]);
        expect(r.taskPatterns).toEqual(["u-y"]);
    });

    it("TC-05b: manifest 字段缺失 + userAllow=null → 空白名单（全部过滤掉）", () => {
        const manifest: CannbotManifest = { team: "foo" };
        const r = computeAllowList(manifest, null);
        expect(r.skillPatterns).toEqual([]);
        expect(r.taskPatterns).toEqual([]);
    });

    it("TC-05c: 仅有 installed_skills 缺 installed_agents → warn + taskPatterns 回退到 user 或空", () => {
        const warnSpy = vi.spyOn(console, "warn").mockImplementation(() => {});
        const manifest: CannbotManifest = {
            team: "foo",
            installed_skills: ["skill-a"],
            // installed_agents 缺失
        };
        const r = computeAllowList(manifest, null);
        expect(r.skillPatterns).toEqual(["skill-a"]);
        expect(r.taskPatterns).toEqual([]);
        expect(warnSpy).toHaveBeenCalled();
        warnSpy.mockRestore();
    });

    it("过滤空串 / 非字符串元素", () => {
        const manifest: CannbotManifest = {
            installed_skills: ["a", "", "b"],
            installed_agents: ["agent-1"],
        };
        const r = computeAllowList(manifest, null);
        expect(r.skillPatterns).toEqual(["a", "b"]);
    });
});

// ---------------------------------------------------------------------------
// matchAny
// ---------------------------------------------------------------------------

describe("matchAny", () => {
    it("精确匹配", () => {
        expect(matchAny("foo", ["foo"])).toBe(true);
        expect(matchAny("foo", ["bar"])).toBe(false);
    });

    it("空 patterns → 不匹配", () => {
        expect(matchAny("foo", [])).toBe(false);
    });

    it("'*' 全通配", () => {
        expect(matchAny("anything", ["*"])).toBe(true);
        expect(matchAny("", ["*"])).toBe(true);
    });

    it("前缀 glob 'foo-*'", () => {
        expect(matchAny("foo-bar", ["foo-*"])).toBe(true);
        expect(matchAny("foo-", ["foo-*"])).toBe(true); // * 匹配空字符串
        expect(matchAny("bar-baz", ["foo-*"])).toBe(false);
    });

    it("后缀 glob '*-review'", () => {
        expect(matchAny("code-review", ["*-review"])).toBe(true);
        expect(matchAny("code-reviewer", ["*-review"])).toBe(false);
    });

    it("中缀 glob 'foo-*-bar'", () => {
        expect(matchAny("foo-xxx-bar", ["foo-*-bar"])).toBe(true);
        expect(matchAny("foo--bar", ["foo-*-bar"])).toBe(true);
        expect(matchAny("foo-xxx-baz", ["foo-*-bar"])).toBe(false);
    });

    it("多 pattern 任一命中即 true", () => {
        expect(matchAny("my-x", ["a", "my-*", "b"])).toBe(true);
        expect(matchAny("z", ["a", "my-*", "b"])).toBe(false);
    });

    it("正则元字符被转义（'foo.bar' 精确匹配，不是正则）", () => {
        expect(matchAny("foo.bar", ["foo.bar"])).toBe(true);
        expect(matchAny("fooxbar", ["foo.bar"])).toBe(false); // '.' 不被当正则
    });

    it("含 '*' 但其他元字符存在（'a.b-*'）", () => {
        expect(matchAny("a.b-x", ["a.b-*"])).toBe(true);
        expect(matchAny("axb-x", ["a.b-*"])).toBe(false);
    });

    it("空字符串 pattern 跳过不匹配", () => {
        expect(matchAny("foo", [""])).toBe(false);
    });
});

// ---------------------------------------------------------------------------
// readUserAllowlist
// ---------------------------------------------------------------------------

describe("readUserAllowlist", () => {
    let tmpHome: string;
    let originalHome: string | undefined;
    let originalUserProfile: string | undefined;

    beforeEach(async () => {
        // 隔离：每个测试用独立的临时 HOME，避免读到真实用户的文件
        tmpHome = await fs.mkdtemp(path.join(os.tmpdir(), "teamallowlist-test-"));
        // os.homedir() 在 Unix 上查 $HOME，在 Windows 上查 %USERPROFILE%
        // 模块属性不可重定义，改 env 是最可靠的方法
        originalHome = process.env.HOME;
        originalUserProfile = process.env.USERPROFILE;
        process.env.HOME = tmpHome;
        process.env.USERPROFILE = tmpHome;
    });

    afterEach(async () => {
        if (originalHome === undefined) delete process.env.HOME;
        else process.env.HOME = originalHome;
        if (originalUserProfile === undefined) delete process.env.USERPROFILE;
        else process.env.USERPROFILE = originalUserProfile;
        await fs.rm(tmpHome, { recursive: true, force: true });
    });

    it("文件不存在 → null（无 warn）", async () => {
        const warnSpy = vi.spyOn(console, "warn").mockImplementation(() => {});
        const r = await readUserAllowlist();
        expect(r).toBeNull();
        expect(warnSpy).not.toHaveBeenCalled();
        warnSpy.mockRestore();
    });

    it("目录不存在（~/.config/cannbot/ 本身没有）→ null", async () => {
        // 仅建 tmpHome，没有 .config/cannbot
        const r = await readUserAllowlist();
        expect(r).toBeNull();
    });

    it("正常 JSON → 解析成功", async () => {
        const targetPath = getUserAllowlistPath();
        await fs.mkdir(path.dirname(targetPath), { recursive: true });
        await fs.writeFile(
            targetPath,
            JSON.stringify({
                version: 1,
                skills: ["my-*", "review-x"],
                agents: ["my-agent"],
                updated_at: "2026-04-22T00:00:00Z",
            }),
        );
        const r = await readUserAllowlist();
        expect(r).not.toBeNull();
        expect(r?.skills).toEqual(["my-*", "review-x"]);
        expect(r?.agents).toEqual(["my-agent"]);
        expect(r?.version).toBe(1);
    });

    it("坏 JSON → warn + null（不抛）", async () => {
        const warnSpy = vi.spyOn(console, "warn").mockImplementation(() => {});
        const targetPath = getUserAllowlistPath();
        await fs.mkdir(path.dirname(targetPath), { recursive: true });
        await fs.writeFile(targetPath, "{ not valid json");
        const r = await readUserAllowlist();
        expect(r).toBeNull();
        expect(warnSpy).toHaveBeenCalled();
        warnSpy.mockRestore();
    });

    it("version != 1 → warn + null", async () => {
        const warnSpy = vi.spyOn(console, "warn").mockImplementation(() => {});
        const targetPath = getUserAllowlistPath();
        await fs.mkdir(path.dirname(targetPath), { recursive: true });
        await fs.writeFile(targetPath, JSON.stringify({ version: 2, skills: ["x"] }));
        const r = await readUserAllowlist();
        expect(r).toBeNull();
        expect(warnSpy).toHaveBeenCalled();
        warnSpy.mockRestore();
    });

    it("非对象（顶层是数组）→ warn + null", async () => {
        const warnSpy = vi.spyOn(console, "warn").mockImplementation(() => {});
        const targetPath = getUserAllowlistPath();
        await fs.mkdir(path.dirname(targetPath), { recursive: true });
        await fs.writeFile(targetPath, JSON.stringify(["a", "b"]));
        const r = await readUserAllowlist();
        // 数组也是 object，但没有 version 字段 → version 检查失败
        expect(r).toBeNull();
        expect(warnSpy).toHaveBeenCalled();
        warnSpy.mockRestore();
    });

    it("字段类型不对（skills 含非字符串）→ 过滤掉非字符串", async () => {
        const targetPath = getUserAllowlistPath();
        await fs.mkdir(path.dirname(targetPath), { recursive: true });
        await fs.writeFile(
            targetPath,
            JSON.stringify({ version: 1, skills: ["ok", 123, null, "ok2"], agents: [] }),
        );
        const r = await readUserAllowlist();
        expect(r?.skills).toEqual(["ok", "ok2"]);
    });

    it("skills 字段缺失 → skills 为空数组", async () => {
        const targetPath = getUserAllowlistPath();
        await fs.mkdir(path.dirname(targetPath), { recursive: true });
        await fs.writeFile(targetPath, JSON.stringify({ version: 1 }));
        const r = await readUserAllowlist();
        expect(r?.skills).toEqual([]);
        expect(r?.agents).toEqual([]);
    });
});

// ---------------------------------------------------------------------------
// readCannbotManifest
// ---------------------------------------------------------------------------

describe("readCannbotManifest", () => {
    let tmpCwd: string;

    beforeEach(async () => {
        tmpCwd = await fs.mkdtemp(path.join(os.tmpdir(), "teamallowlist-manifest-"));
    });

    afterEach(async () => {
        await fs.rm(tmpCwd, { recursive: true, force: true });
    });

    it("cwd 为空字符串 → null", async () => {
        const r = await readCannbotManifest("");
        expect(r).toBeNull();
    });

    it("manifest 文件不存在 → null（无 warn）", async () => {
        const warnSpy = vi.spyOn(console, "warn").mockImplementation(() => {});
        const r = await readCannbotManifest(tmpCwd);
        expect(r).toBeNull();
        expect(warnSpy).not.toHaveBeenCalled();
        warnSpy.mockRestore();
    });

    it("正常 manifest → 解析成功", async () => {
        const manifestPath = path.join(tmpCwd, ".opencode", "cannbot-manifest.json");
        await fs.mkdir(path.dirname(manifestPath), { recursive: true });
        await fs.writeFile(
            manifestPath,
            JSON.stringify({
                brand: "cannbot",
                version: "1.0.0",
                team: "ops-direct-invoke",
                level: "project",
                tool: "opencode",
                installed_skills: ["s1", "s2"],
                installed_agents: ["a1"],
            }),
        );
        const r = await readCannbotManifest(tmpCwd);
        expect(r).not.toBeNull();
        expect(r?.team).toBe("ops-direct-invoke");
        expect(r?.installed_skills).toEqual(["s1", "s2"]);
        expect(r?.installed_agents).toEqual(["a1"]);
    });

    it("坏 JSON → warn + null", async () => {
        const warnSpy = vi.spyOn(console, "warn").mockImplementation(() => {});
        const manifestPath = path.join(tmpCwd, ".opencode", "cannbot-manifest.json");
        await fs.mkdir(path.dirname(manifestPath), { recursive: true });
        await fs.writeFile(manifestPath, "{ not valid");
        const r = await readCannbotManifest(tmpCwd);
        expect(r).toBeNull();
        expect(warnSpy).toHaveBeenCalled();
        warnSpy.mockRestore();
    });

    it("顶层非对象（是字符串）→ warn + null", async () => {
        const warnSpy = vi.spyOn(console, "warn").mockImplementation(() => {});
        const manifestPath = path.join(tmpCwd, ".opencode", "cannbot-manifest.json");
        await fs.mkdir(path.dirname(manifestPath), { recursive: true });
        await fs.writeFile(manifestPath, JSON.stringify("i am string"));
        const r = await readCannbotManifest(tmpCwd);
        expect(r).toBeNull();
        expect(warnSpy).toHaveBeenCalled();
        warnSpy.mockRestore();
    });

    // ERR-20260422-001 治根：installed_agents 入口归一化 .md 后缀
    it("installed_agents 带 .md 后缀 → 入口剥除（golden case for ERR-20260422-001）", async () => {
        const manifestPath = path.join(tmpCwd, ".opencode", "cannbot-manifest.json");
        await fs.mkdir(path.dirname(manifestPath), { recursive: true });
        await fs.writeFile(
            manifestPath,
            JSON.stringify({
                team: "ops-direct-invoke",
                installed_skills: ["skill-a", "skill-b"], // 不应被触碰
                installed_agents: [
                    "ascendc-kernel-architect.md",
                    "ascendc-kernel-developer.md",
                    "plain-agent", // 已是 id 形式
                ],
            }),
        );
        const r = await readCannbotManifest(tmpCwd);
        expect(r).not.toBeNull();
        // 关键断言：全部剥掉 .md，plain-agent 原样保留
        expect(r?.installed_agents).toEqual([
            "ascendc-kernel-architect",
            "ascendc-kernel-developer",
            "plain-agent",
        ]);
        // skills 不受影响
        expect(r?.installed_skills).toEqual(["skill-a", "skill-b"]);
    });

    it("installed_agents 含非字符串 / 空串 → 过滤掉，其余剥 .md", async () => {
        const manifestPath = path.join(tmpCwd, ".opencode", "cannbot-manifest.json");
        await fs.mkdir(path.dirname(manifestPath), { recursive: true });
        await fs.writeFile(
            manifestPath,
            JSON.stringify({
                installed_agents: ["foo.md", "", null, 42, "bar.md", "baz"],
            }),
        );
        const r = await readCannbotManifest(tmpCwd);
        expect(r?.installed_agents).toEqual(["foo", "bar", "baz"]);
    });

    it("installed_agents 缺失 → 不触碰，保持 undefined", async () => {
        const manifestPath = path.join(tmpCwd, ".opencode", "cannbot-manifest.json");
        await fs.mkdir(path.dirname(manifestPath), { recursive: true });
        await fs.writeFile(
            manifestPath,
            JSON.stringify({ installed_skills: ["s1"] }),
        );
        const r = await readCannbotManifest(tmpCwd);
        expect(r?.installed_agents).toBeUndefined();
        expect(r?.installed_skills).toEqual(["s1"]);
    });

    it("归一化幂等：重复调用 / 字段本就不带 .md → 结果相同", async () => {
        const manifestPath = path.join(tmpCwd, ".opencode", "cannbot-manifest.json");
        await fs.mkdir(path.dirname(manifestPath), { recursive: true });
        await fs.writeFile(
            manifestPath,
            JSON.stringify({ installed_agents: ["a", "b.md", "c"] }),
        );
        const r1 = await readCannbotManifest(tmpCwd);
        const r2 = await readCannbotManifest(tmpCwd);
        expect(r1?.installed_agents).toEqual(["a", "b", "c"]);
        expect(r2?.installed_agents).toEqual(["a", "b", "c"]);
    });
});
