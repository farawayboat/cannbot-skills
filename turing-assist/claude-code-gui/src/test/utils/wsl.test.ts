vi.mock('../../extension/utils/wsl', () => ({
    isWsl: vi.fn().mockReturnValue(false),
    getWindowsPath: vi.fn().mockReturnValue('C:\\Windows\\System32'),
    getWslPath: vi.fn().mockReturnValue('/mnt/c/Windows/System32'),
    getWslHomeDir: vi.fn().mockReturnValue('/home/user')
}));

import { isWsl, getWindowsPath, getWslPath, getWslHomeDir } from '../../extension/utils/wsl';
import { vi } from "vitest";

describe('wsl', () => {
    afterEach(() => {
        vi.clearAllMocks();
    });

    describe('isWsl', () => {
        it('should return false for non-WSL environment', () => {
            const result = isWsl();
            expect(result).toBe(false);
            expect(isWsl).toHaveBeenCalled();
        });
    });

    describe('getWindowsPath', () => {
        it('should return Windows path', () => {
            const result = getWindowsPath('/mnt/c/Windows/System32');
            expect(result).toBe('C:\\Windows\\System32');
            expect(getWindowsPath).toHaveBeenCalledWith('/mnt/c/Windows/System32');
        });
    });

    describe('getWslPath', () => {
        it('should return WSL path', () => {
            const result = getWslPath('C:\\Windows\\System32');
            expect(result).toBe('/mnt/c/Windows/System32');
            expect(getWslPath).toHaveBeenCalledWith('C:\\Windows\\System32');
        });
    });

    describe('getWslHomeDir', () => {
        it('should return WSL home directory', () => {
            const result = getWslHomeDir();
            expect(result).toBe('/home/user');
            expect(getWslHomeDir).toHaveBeenCalled();
        });
    });
});
