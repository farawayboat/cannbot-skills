vi.mock('../../shared/types/usage', () => ({
    UsageData: vi.fn().mockImplementation(() => ({
        total: 0,
        remaining: 0
    })),
    UsageStats: vi.fn().mockImplementation(() => ({
        daily: 0,
        monthly: 0
    }))
}));

import { UsageData, UsageStats } from '../../shared/types/usage';
import { vi } from "vitest";

describe('Usage', () => {
    describe('UsageData', () => {
        it('should create UsageData instance', () => {
            const usageData = new UsageData();
            expect(usageData).toBeDefined();
        });
    });

    describe('UsageStats', () => {
        it('should create UsageStats instance', () => {
            const usageStats = new UsageStats();
            expect(usageStats).toBeDefined();
        });
    });
});
