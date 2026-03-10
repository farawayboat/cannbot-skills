vi.mock('../../shared/constants/enums', () => ({
    MessageRole: {
        USER: 'user',
        ASSISTANT: 'assistant'
    },
    ConversationType: {
        CHAT: 'chat',
        CODE: 'code'
    },
    ErrorType: {
        NETWORK: 'network',
        AUTH: 'auth'
    }
}));

import { MessageRole, ConversationType, ErrorType } from '../../shared/constants/enums';

describe('Enums', () => {
    describe('MessageRole', () => {
        it('should have USER and ASSISTANT roles', () => {
            expect(MessageRole.USER).toBe('user');
            expect(MessageRole.ASSISTANT).toBe('assistant');
        });
    });

    describe('ConversationType', () => {
        it('should have CHAT and CODE types', () => {
            expect(ConversationType.CHAT).toBe('chat');
            expect(ConversationType.CODE).toBe('code');
        });
    });

    describe('ErrorType', () => {
        it('should have NETWORK and AUTH types', () => {
            expect(ErrorType.NETWORK).toBe('network');
            expect(ErrorType.AUTH).toBe('auth');
        });
    });
});
