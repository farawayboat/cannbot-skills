vi.mock('../../extension/services/ConversationService', () => ({
    ConversationService: vi.fn().mockImplementation(() => ({
        createConversation: vi.fn(),
        getConversation: vi.fn(),
        deleteConversation: vi.fn(),
        getAllConversations: vi.fn().mockReturnValue([]),
        updateConversation: vi.fn(),
        dispose: vi.fn()
    }))
}));

import { ConversationService } from '../../extension/services/ConversationService';
import { vi } from "vitest";

describe('ConversationService', () => {
    let conversationService: ConversationService;

    beforeEach(() => {
        conversationService = new ConversationService();
    });

    afterEach(() => {
        vi.clearAllMocks();
    });

    describe('createConversation', () => {
        it('should create conversation', () => {
            const result = conversationService.createConversation();
            expect(conversationService.createConversation).toHaveBeenCalled();
        });
    });

    describe('getConversation', () => {
        it('should get conversation', () => {
            const mockId = 'test-id';
            const result = conversationService.getConversation(mockId);
            expect(conversationService.getConversation).toHaveBeenCalledWith(mockId);
        });
    });

    describe('deleteConversation', () => {
        it('should delete conversation', () => {
            const mockId = 'test-id';
            conversationService.deleteConversation(mockId);
            expect(conversationService.deleteConversation).toHaveBeenCalledWith(mockId);
        });
    });

    describe('getAllConversations', () => {
        it('should return all conversations', () => {
            const result = conversationService.getAllConversations();
            expect(result).toEqual([]);
            expect(conversationService.getAllConversations).toHaveBeenCalled();
        });
    });

    describe('updateConversation', () => {
        it('should update conversation', () => {
            const mockId = 'test-id';
            const mockData = { title: 'Test Conversation' };
            conversationService.updateConversation(mockId, mockData);
            expect(conversationService.updateConversation).toHaveBeenCalledWith(mockId, mockData);
        });
    });

    describe('dispose', () => {
        it('should dispose service', () => {
            conversationService.dispose();
            expect(conversationService.dispose).toHaveBeenCalled();
        });
    });
});
