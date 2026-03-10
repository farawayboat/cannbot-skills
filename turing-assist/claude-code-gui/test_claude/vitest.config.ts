import { defineConfig } from "vitest/config";
import { resolve } from "path";

export default defineConfig({
    test: {
        globals: true,
        environment: "node",
        setupFiles: ["./vitest.setup.ts"],
        include: ["**/*.test.ts"],
        exclude: ["node_modules", "dist", "out"],
        coverage: {
            provider: "v8",
            reporter: ["text", "json", "html"],
            include: ["**/*.ts"],
            exclude: [
                "node_modules/",
                "dist/",
                "out/",
                "**/*.d.ts",
                "**/*.config.*",
                "**/types/*",
                "**/index.ts",
            ],
        },
        testTimeout: 10000,
        hookTimeout: 10000,
    },

    resolve: {
        alias: {
            "@": resolve(__dirname, "../src"),
            "@extension": resolve(__dirname, "../src/extension"),
            "@webview": resolve(__dirname, "../src/webview"),
            "@shared": resolve(__dirname, "../src/shared"),
            "@components": resolve(__dirname, "../src/webview/components"),
            "@hooks": resolve(__dirname, "../src/webview/hooks"),
            "@utils": resolve(__dirname, "../src/shared/utils"),
            "@types": resolve(__dirname, "../src/shared/types"),
        },
    },
});