import { defineConfig } from 'vitest/config';
import { resolve } from 'path';

export default defineConfig({
  test: {
    // Enable global assertions like assert
    globals: true,
    // Run tests in sequence to avoid conflicts with shared resources
    sequence: {
      shuffle: false
    },
    // Increase timeout for tests that involve delays
    testTimeout: 10000,
    // Don't run in watch mode by default
    watch: false,
    // Enable code coverage
    coverage: {
      provider: 'v8',
      reporter: ['text', 'html', 'json'],
      exclude: [
        'node_modules/**',
        'test_claude/**',
        'dist/**',
        'src/**/*.test.{js,ts}',
        '**/test_runner.js',
        '**/package.json'
      ]
    }
  },
  resolve: {
    alias: {
      '@': resolve(__dirname, '..'),
      '@src': resolve(__dirname, '../src'),
      '@test': resolve(__dirname, './test_claude'),
      '@extension': resolve(__dirname, '../src/extension'),
      '@webview': resolve(__dirname, '../src/webview')
    }
  },
  esbuild: {
    target: 'node18'
  }
});