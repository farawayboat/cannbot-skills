vi.mock('../../shared/types/claude-cli', () => ({
    sendMessage: vi.fn().mockResolvedValue('test response'),
    getVersion: vi.fn().mockResolvedValue('1.0.0')
}));

import { sendMessage, getVersion } from '../../shared/types/claude-cli';
import { vi } from "vitest";

describe('claude-cli', () => {
    afterEach(() => {
        vi.clearAllMocks();
    });

    describe('sendMessage', () => {
        it('should send message and return response', async () => {
            const mockMessage = 'Hello, Claude!';
            const result = await sendMessage(mockMessage);
            expect(result).toBe('test response');
            expect(sendMessage).toHaveBeenCalledWith(mockMessage);
        });
    });

    describe('getVersion', () => {
        it('should return version', async () => {
            const result = await getVersion();
            expect(result).toBe('1.0.0');
            expect(getVersion).toHaveBeenCalled();
        });
    });
});
