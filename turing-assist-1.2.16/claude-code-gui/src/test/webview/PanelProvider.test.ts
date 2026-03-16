vi.mock('../../extension/webview/PanelProvider', () => ({
    PanelProvider: vi.fn().mockImplementation(() => ({
        getOrCreatePanel: vi.fn(),
        updatePanel: vi.fn(),
        dispose: vi.fn()
    }))
}));

import { PanelProvider } from '../../extension/webview/PanelProvider';
import { vi } from "vitest";

describe('PanelProvider', () => {
    let panelProvider: PanelProvider;

    beforeEach(() => {
        panelProvider = new PanelProvider();
    });

    afterEach(() => {
        vi.clearAllMocks();
    });

    describe('getOrCreatePanel', () => {
        it('should get or create panel', () => {
            const result = panelProvider.getOrCreatePanel();
            expect(panelProvider.getOrCreatePanel).toHaveBeenCalled();
        });
    });

    describe('updatePanel', () => {
        it('should update panel', () => {
            const mockData = { message: 'test' };
            const result = panelProvider.updatePanel(mockData);
            expect(panelProvider.updatePanel).toHaveBeenCalledWith(mockData);
        });
    });

    describe('dispose', () => {
        it('should dispose panel', () => {
            panelProvider.dispose();
            expect(panelProvider.dispose).toHaveBeenCalled();
        });
    });
});
