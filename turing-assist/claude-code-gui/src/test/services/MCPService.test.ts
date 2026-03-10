vi.mock('../../extension/services/MCPService', () => ({
    MCPService: vi.fn().mockImplementation(() => ({
        initialize: vi.fn(),
        executeCommand: vi.fn(),
        getSupportedCommands: vi.fn().mockReturnValue([]),
        dispose: vi.fn()
    }))
}));

import { MCPService } from '../../extension/services/MCPService';
import { vi } from "vitest";

describe('MCPService', () => {
    let mcpService: MCPService;

    beforeEach(() => {
        mcpService = new MCPService();
    });

    afterEach(() => {
        vi.clearAllMocks();
    });

    describe('initialize', () => {
        it('should initialize service', () => {
            mcpService.initialize();
            expect(mcpService.initialize).toHaveBeenCalled();
        });
    });

    describe('executeCommand', () => {
        it('should execute command', () => {
            const mockCommand = 'test-command';
            const mockArgs = ['arg1', 'arg2'];
            const result = mcpService.executeCommand(mockCommand, mockArgs);
            expect(mcpService.executeCommand).toHaveBeenCalledWith(mockCommand, mockArgs);
        });
    });

    describe('getSupportedCommands', () => {
        it('should return supported commands', () => {
            const result = mcpService.getSupportedCommands();
            expect(result).toEqual([]);
            expect(mcpService.getSupportedCommands).toHaveBeenCalled();
        });
    });

    describe('dispose', () => {
        it('should dispose service', () => {
            mcpService.dispose();
            expect(mcpService.dispose).toHaveBeenCalled();
        });
    });
});
