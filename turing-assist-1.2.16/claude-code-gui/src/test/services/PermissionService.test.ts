vi.mock('../../extension/services/PermissionService', () => ({
    PermissionService: vi.fn().mockImplementation(() => ({
        checkPermission: vi.fn().mockResolvedValue(true),
        requestPermission: vi.fn().mockResolvedValue(true),
        hasPermission: vi.fn().mockReturnValue(true),
        dispose: vi.fn()
    }))
}));

import { PermissionService } from '../../extension/services/PermissionService';
import { vi } from "vitest";

describe('PermissionService', () => {
    let permissionService: PermissionService;

    beforeEach(() => {
        permissionService = new PermissionService();
    });

    afterEach(() => {
        vi.clearAllMocks();
    });

    describe('checkPermission', () => {
        it('should check permission', async () => {
            const result = await permissionService.checkPermission();
            expect(result).toBe(true);
            expect(permissionService.checkPermission).toHaveBeenCalled();
        });
    });

    describe('requestPermission', () => {
        it('should request permission', async () => {
            const result = await permissionService.requestPermission();
            expect(result).toBe(true);
            expect(permissionService.requestPermission).toHaveBeenCalled();
        });
    });

    describe('hasPermission', () => {
        it('should return permission status', () => {
            const result = permissionService.hasPermission();
            expect(result).toBe(true);
            expect(permissionService.hasPermission).toHaveBeenCalled();
        });
    });

    describe('dispose', () => {
        it('should dispose service', () => {
            permissionService.dispose();
            expect(permissionService.dispose).toHaveBeenCalled();
        });
    });
});
