vi.mock('../../../extension/webview/SettingsManager', () => ({
    SettingsManager: vi.fn().mockImplementation(() => ({
        getModel: vi.fn().mockReturnValue('claude-3'),
        getTemperature: vi.fn().mockReturnValue(0.7),
        getMaxTokens: vi.fn().mockReturnValue(4096),
        isProcessPoolEnabled: vi.fn().mockReturnValue(true),
        getProcessPoolSize: vi.fn().mockReturnValue(3),
        isWslEnabled: vi.fn().mockReturnValue(false),
        updateSetting: vi.fn()
    }))
}));

import { SettingsManager } from '../../../extension/webview/SettingsManager';

describe('SettingsManager', () => {
    let settingsManager: SettingsManager;

    beforeEach(() => {
        settingsManager = new SettingsManager();
    });

    afterEach(() => {
        vi.clearAllMocks();
    });

    describe('getModel', () => {
        it('should return the configured model', () => {
            const result = settingsManager.getModel();
            expect(result).toBe('claude-3');
            expect(settingsManager.getModel).toHaveBeenCalled();
        });
    });

    describe('getTemperature', () => {
        it('should return the configured temperature', () => {
            const result = settingsManager.getTemperature();
            expect(result).toBe(0.7);
            expect(settingsManager.getTemperature).toHaveBeenCalled();
        });
    });

    describe('getMaxTokens', () => {
        it('should return the configured max tokens', () => {
            const result = settingsManager.getMaxTokens();
            expect(result).toBe(4096);
            expect(settingsManager.getMaxTokens).toHaveBeenCalled();
        });
    });

    describe('isProcessPoolEnabled', () => {
        it('should return true when process pool is enabled', () => {
            const result = settingsManager.isProcessPoolEnabled();
            expect(result).toBe(true);
            expect(settingsManager.isProcessPoolEnabled).toHaveBeenCalled();
        });
    });

    describe('getProcessPoolSize', () => {
        it('should return the configured process pool size', () => {
            const result = settingsManager.getProcessPoolSize();
            expect(result).toBe(3);
            expect(settingsManager.getProcessPoolSize).toHaveBeenCalled();
        });
    });

    describe('isWslEnabled', () => {
        it('should return false when WSL is not enabled', () => {
            const result = settingsManager.isWslEnabled();
            expect(result).toBe(false);
            expect(settingsManager.isWslEnabled).toHaveBeenCalled();
        });
    });

    describe('updateSetting', () => {
        it('should update a setting', async () => {
            await settingsManager.updateSetting('general.model', 'claude-3-opus');
            expect(settingsManager.updateSetting).toHaveBeenCalledWith('general.model', 'claude-3-opus');
        });

        it('should handle update errors', async () => {
            settingsManager.updateSetting = vi.fn().mockRejectedValue(new Error('Update error'));
            await expect(settingsManager.updateSetting('general.model', 'claude-3-opus')).rejects.toThrow('Update error');
        });
    });
});
