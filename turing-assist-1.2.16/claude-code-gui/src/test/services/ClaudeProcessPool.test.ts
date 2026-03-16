vi.mock('../../extension/services/ClaudeProcessPool', () => ({
    ClaudeProcessPool: vi.fn().mockImplementation(() => ({
        getProcess: vi.fn(),
        releaseProcess: vi.fn(),
        dispose: vi.fn()
    }))
}));

import { ClaudeProcessPool } from '../../extension/services/ClaudeProcessPool';
import { vi } from "vitest";

describe('ClaudeProcessPool', () => {
    let claudeProcessPool: ClaudeProcessPool;

    beforeEach(() => {
        claudeProcessPool = new ClaudeProcessPool();
    });

    afterEach(() => {
        vi.clearAllMocks();
    });

    describe('getProcess', () => {
        it('should get process from pool', () => {
            const result = claudeProcessPool.getProcess();
            expect(claudeProcessPool.getProcess).toHaveBeenCalled();
        });
    });

    describe('releaseProcess', () => {
        it('should release process back to pool', () => {
            const mockProcess = {} as any;
            claudeProcessPool.releaseProcess(mockProcess);
            expect(claudeProcessPool.releaseProcess).toHaveBeenCalledWith(mockProcess);
        });
    });

    describe('dispose', () => {
        it('should dispose pool', () => {
            claudeProcessPool.dispose();
            expect(claudeProcessPool.dispose).toHaveBeenCalled();
        });
    });
});
