// test_real_validation/setup-test-env.ts
// This file should be imported at the beginning of test files to set up the test environment

// Mock the VS Code API for testing
if (typeof window !== 'undefined' && !(window as any).acquireVsCodeApi) {
    (window as any).acquireVsCodeApi = () => ({
        postMessage: (message: any) => {
            console.log('Mock VS Code postMessage:', message);
        },
        getState: () => ({}),
        setState: (state: any) => {
            console.log('Mock VS Code setState:', state);
        }
    });
}

console.log('Test environment setup completed');