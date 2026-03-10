import { describe, it, expect, beforeEach, afterEach, vi } from "vitest";
import * as fs from "fs";
import * as path from "path";

vi.mock("os", () => ({
    homedir: vi.fn().mockReturnValue("/mock/home"),
}));

import {
    readRateLimitCache,
    writeRateLimitCache,
    getCacheAgeMinutes,
    CachedRateLimits,
} from "../../extension/services/RateLimitCache";

vi.mock("fs", () => ({
    existsSync: vi.fn(),
    readFileSync: vi.fn(),
    writeFileSync: vi.fn(),
    mkdirSync: vi.fn(),
}));

describe("RateLimitCache", () => {
    const originalConsoleWarn = console.warn;
    const originalConsoleLog = console.log;
    const mockConsoleWarn = vi.fn();
    const mockConsoleLog = vi.fn();

    beforeEach(() => {
        vi.clearAllMocks();

        console.warn = mockConsoleWarn;
        console.log = mockConsoleLog;
    });

    afterEach(() => {
        console.warn = originalConsoleWarn;
        console.log = originalConsoleLog;
    });

    describe("readRateLimitCache", () => {
        it("should return null when cache file does not exist", () => {
            (fs.existsSync as any).mockReturnValue(false);

            const result = readRateLimitCache();

            expect(result).toBeNull();
            expect(fs.existsSync).toHaveBeenCalledWith(
                path.join("/mock/home", ".claude", "rate-limit-cache.json"),
            );
        });

        it("should return cached data when file exists and is valid", () => {
            const mockData: CachedRateLimits = {
                session5h: 0.5,
                weekly7d: 0.3,
                reset5h: Date.now() + 3600000,
                reset7d: Date.now() + 86400000,
                timestamp: Date.now(),
            };

            (fs.existsSync as any).mockReturnValue(true);
            (fs.readFileSync as any).mockReturnValue(JSON.stringify(mockData));

            const result = readRateLimitCache();

            expect(result).toEqual(mockData);
            expect(fs.readFileSync).toHaveBeenCalledWith(
                path.join("/mock/home", ".claude", "rate-limit-cache.json"),
                "utf-8",
            );
        });

        it("should return null when cache file has invalid structure", () => {
            const invalidData = {
                invalid: "structure",
            };

            (fs.existsSync as any).mockReturnValue(true);
            (fs.readFileSync as any).mockReturnValue(JSON.stringify(invalidData));

            const result = readRateLimitCache();

            expect(result).toBeNull();
            expect(mockConsoleWarn).toHaveBeenCalledWith(
                "[RateLimitCache] Invalid cache structure",
            );
        });

        it("should return null when reading cache fails", () => {
            (fs.existsSync as any).mockReturnValue(true);
            (fs.readFileSync as any).mockImplementation(() => {
                throw new Error("File read error");
            });

            const result = readRateLimitCache();

            expect(result).toBeNull();
            expect(mockConsoleWarn).toHaveBeenCalledWith(
                "[RateLimitCache] Failed to read cache:",
                expect.any(Error),
            );
        });
    });

    describe("writeRateLimitCache", () => {
        it("should write cache data to file with timestamp", () => {
            const inputData = {
                session5h: 0.7,
                weekly7d: 0.4,
                reset5h: Date.now() + 3600000,
                reset7d: Date.now() + 86400000,
            };

            (fs.existsSync as any).mockReturnValue(false);

            writeRateLimitCache(inputData);

            expect(fs.mkdirSync).toHaveBeenCalledWith(path.join("/mock/home", ".claude"), {
                recursive: true,
            });
            expect(fs.writeFileSync).toHaveBeenCalledWith(
                path.join("/mock/home", ".claude", "rate-limit-cache.json"),
                expect.stringContaining('"session5h": 0.7'),
                "utf-8",
            );
            expect(mockConsoleLog).toHaveBeenCalledWith(
                "[RateLimitCache] Cache updated:",
                expect.objectContaining({
                    ...inputData,
                    timestamp: expect.any(Number),
                }),
            );
        });

        it("should not create directory if it already exists", () => {
            const inputData = {
                session5h: 0.2,
                weekly7d: 0.1,
            };

            (fs.existsSync as any).mockReturnValue(true);

            writeRateLimitCache(inputData);

            expect(fs.mkdirSync).not.toHaveBeenCalled();
            expect(fs.writeFileSync).toHaveBeenCalled();
        });

        it("should handle write errors gracefully", () => {
            const inputData = {
                session5h: 0.5,
                weekly7d: 0.3,
            };

            (fs.existsSync as any).mockReturnValue(false);
            (fs.writeFileSync as any).mockImplementation(() => {
                throw new Error("Write error");
            });

            writeRateLimitCache(inputData);

            expect(mockConsoleWarn).toHaveBeenCalledWith(
                "[RateLimitCache] Failed to write cache:",
                expect.any(Error),
            );
        });
    });

    describe("getCacheAgeMinutes", () => {
        it("should calculate cache age correctly", () => {
            const now = Date.now();
            const cacheData: CachedRateLimits = {
                session5h: 0.5,
                weekly7d: 0.3,
                timestamp: now - 30 * 60 * 1000,
            };

            const age = getCacheAgeMinutes(cacheData);

            expect(age).toBe(30);
        });

        it("should handle edge cases like negative age", () => {
            const futureTimestamp = Date.now() + 10 * 60 * 1000;
            const cacheData: CachedRateLimits = {
                session5h: 0.5,
                weekly7d: 0.3,
                timestamp: futureTimestamp,
            };

            const age = getCacheAgeMinutes(cacheData);

            expect(age).toBeLessThanOrEqual(0);
        });
    });

    describe("Integration tests", () => {
        it("should write and read cache data correctly", () => {
            const inputData = {
                session5h: 0.8,
                weekly7d: 0.6,
                reset5h: Date.now() + 3600000,
                reset7d: Date.now() + 86400000,
            };

            (fs.existsSync as any).mockImplementation((filePath) => {
                return filePath.includes("rate-limit-cache.json");
            });
            (fs.readFileSync as any).mockImplementation(() => {
                const cacheData: CachedRateLimits = {
                    ...inputData,
                    timestamp: Date.now(),
                };
                return JSON.stringify(cacheData);
            });

            writeRateLimitCache(inputData);

            const result = readRateLimitCache();

            expect(result).toBeTruthy();
            if (result) {
                expect(result.session5h).toBe(0.8);
                expect(result.weekly7d).toBe(0.6);
                expect(result.timestamp).toBeDefined();
            }
        });
    });
});
