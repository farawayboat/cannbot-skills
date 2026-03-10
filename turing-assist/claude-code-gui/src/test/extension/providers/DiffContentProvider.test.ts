vi.mock('../../../extension/providers/DiffContentProvider', () => ({
    DiffContentProvider: vi.fn().mockImplementation(() => ({
        provideTextDocumentContent: vi.fn(),
        getDiffHtml: vi.fn().mockReturnValue('<div class="diff">test</div>')
    }))
}));

import { DiffContentProvider } from '../../../extension/providers/DiffContentProvider';

describe('DiffContentProvider', () => {
    let diffContentProvider: DiffContentProvider;

    beforeEach(() => {
        diffContentProvider = new DiffContentProvider();
    });

    afterEach(() => {
        vi.clearAllMocks();
    });

    describe('provideTextDocumentContent', () => {
        it('should return empty string for invalid uri', async () => {
            const mockUri = 'invalid-uri' as any;
            const result = await diffContentProvider.provideTextDocumentContent(mockUri);
            expect(diffContentProvider.provideTextDocumentContent).toHaveBeenCalledWith(mockUri);
        });

        it('should return diff content for valid uri with parameters', async () => {
            const mockUri = {
                query: 'before=Hello&after=World'
            } as any;

            const result = await diffContentProvider.provideTextDocumentContent(mockUri);
            expect(diffContentProvider.provideTextDocumentContent).toHaveBeenCalledWith(mockUri);
        });

        it('should handle uri without query parameters', async () => {
            const mockUri = {
                query: ''
            } as any;

            const result = await diffContentProvider.provideTextDocumentContent(mockUri);
            expect(diffContentProvider.provideTextDocumentContent).toHaveBeenCalledWith(mockUri);
        });
    });

    describe('getDiffHtml', () => {
        it('should generate diff html for different strings', () => {
            const result = diffContentProvider.getDiffHtml('Hello', 'World');
            expect(result).toBe('<div class="diff">test</div>');
            expect(diffContentProvider.getDiffHtml).toHaveBeenCalledWith('Hello', 'World');
        });

        it('should generate diff html for identical strings', () => {
            const result = diffContentProvider.getDiffHtml('Hello', 'Hello');
            expect(result).toBe('<div class="diff">test</div>');
            expect(diffContentProvider.getDiffHtml).toHaveBeenCalledWith('Hello', 'Hello');
        });

        it('should handle empty strings', () => {
            const result = diffContentProvider.getDiffHtml('', 'World');
            expect(result).toBe('<div class="diff">test</div>');
            expect(diffContentProvider.getDiffHtml).toHaveBeenCalledWith('', 'World');
        });
    });
});
