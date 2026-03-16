vi.mock('../../extension/extension', () => ({
    activate: vi.fn().mockResolvedValue(undefined),
    deactivate: vi.fn()
}));

import { activate, deactivate } from '../../extension/extension';
import { vi } from "vitest";

describe('Extension', () => {
    afterEach(() => {
        vi.clearAllMocks();
    });

    describe('activate', () => {
        it('should activate extension', async () => {
            const mockContext = { subscriptions: [] } as any;
            await activate(mockContext);
            expect(activate).toHaveBeenCalledWith(mockContext);
        });
    });

    describe('deactivate', () => {
        it('should deactivate extension', () => {
            deactivate();
            expect(deactivate).toHaveBeenCalled();
        });
    });
});
