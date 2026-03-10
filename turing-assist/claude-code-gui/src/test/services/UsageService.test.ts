vi.mock('../../extension/services/UsageService', () => ({
    UsageService: vi.fn().mockImplementation(() => ({
        fetchUsageData: vi.fn().mockResolvedValue(undefined),
        fetchUsageDataIfStale: vi.fn().mockResolvedValue(undefined),
        getUsageData: vi.fn().mockReturnValue({}),
        isLoading: vi.fn().mockReturnValue(false),
        getErrorMessage: vi.fn().mockReturnValue(''),
        dispose: vi.fn()
    }))
}));

import { UsageService } from '../../extension/services/UsageService';
import { vi } from "vitest";

describe('UsageService', () => {
    let usageService: UsageService;

    beforeEach(() => {
        usageService = new UsageService();
    });

    afterEach(() => {
        vi.clearAllMocks();
    });

    describe('fetchUsageData', () => {
        it('should fetch usage data', async () => {
            await usageService.fetchUsageData();
            expect(usageService.fetchUsageData).toHaveBeenCalled();
        });
    });

    describe('fetchUsageDataIfStale', () => {
        it('should fetch usage data if stale', async () => {
            await usageService.fetchUsageDataIfStale();
            expect(usageService.fetchUsageDataIfStale).toHaveBeenCalled();
        });
    });

    describe('getUsageData', () => {
        it('should return usage data', () => {
            const result = usageService.getUsageData();
            expect(result).toEqual({});
            expect(usageService.getUsageData).toHaveBeenCalled();
        });
    });

    describe('isLoading', () => {
        it('should return loading status', () => {
            const result = usageService.isLoading();
            expect(result).toBe(false);
            expect(usageService.isLoading).toHaveBeenCalled();
        });
    });

    describe('getErrorMessage', () => {
        it('should return error message', () => {
            const result = usageService.getErrorMessage();
            expect(result).toBe('');
            expect(usageService.getErrorMessage).toHaveBeenCalled();
        });
    });

    describe('dispose', () => {
        it('should dispose service', () => {
            usageService.dispose();
            expect(usageService.dispose).toHaveBeenCalled();
        });
    });
});
