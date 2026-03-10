/**
 * Conversation API
 * 
 * Provides communication between frontend and backend for conversation management.
 * Replaces localStorage with VS Code message channel communication.
 * 
 * @module webview/api/conversationApi
 */

import type { Conversation, ConversationSummary } from "../stores/conversationStore";
import type { ChatMessage } from "../types";

/**
 * API methods for conversation management
 */
export interface ConversationApi {
    /** Load a conversation by ID */
    loadConversation: (id: string) => Promise<Conversation | null>;
    /** Save a new conversation */
    saveConversation: (messages: ChatMessage[], title?: string) => Promise<string>;
    /** Update an existing conversation */
    updateConversation: (id: string, messages: ChatMessage[], title?: string) => Promise<void>;
    /** Delete a conversation by ID */
    deleteConversation: (id: string) => Promise<void>;
    /** Get all conversation summaries */
    getConversations: () => Promise<ConversationSummary[]>;
    /** Create a new conversation */
    createConversation: (title?: string) => Promise<string>;
}

/**
 * Default implementation using VS Code message channel
 */
export class VsCodeConversationApi implements ConversationApi {
    private _vscode: any;
    
    constructor(vscode: any) {
        this._vscode = vscode;
    }
    
    async loadConversation(id: string): Promise<Conversation | null> {
        return new Promise((resolve) => {
            const listener = (event: any) => {
                if (event.data?.type === 'conversationLoaded') {
                    window.removeEventListener('message', listener);
                    resolve(event.data.conversation || null);
                }
            };
            
            window.addEventListener('message', listener);
            this._vscode.postMessage({
                type: 'loadConversation',
                id
            });
        });
    }
    
    async saveConversation(messages: ChatMessage[], title?: string): Promise<string> {
        return new Promise((resolve) => {
            const listener = (event: any) => {
                if (event.data?.type === 'conversationSaved') {
                    window.removeEventListener('message', listener);
                    resolve(event.data.id);
                }
            };
            
            window.addEventListener('message', listener);
            this._vscode.postMessage({
                type: 'saveConversation',
                messages,
                title
            });
        });
    }
    
    async updateConversation(id: string, messages: ChatMessage[], title?: string): Promise<void> {
        return new Promise((resolve) => {
            const listener = (event: any) => {
                if (event.data?.type === 'conversationUpdated') {
                    window.removeEventListener('message', listener);
                    resolve();
                }
            };
            
            window.addEventListener('message', listener);
            this._vscode.postMessage({
                type: 'updateConversation',
                id,
                messages,
                title
            });
        });
    }
    
    async deleteConversation(id: string): Promise<void> {
        return new Promise((resolve) => {
            const listener = (event: any) => {
                if (event.data?.type === 'conversationDeleted') {
                    window.removeEventListener('message', listener);
                    resolve();
                }
            };
            
            window.addEventListener('message', listener);
            this._vscode.postMessage({
                type: 'deleteConversation',
                id
            });
        });
    }
    
    async getConversations(): Promise<ConversationSummary[]> {
        return new Promise((resolve) => {
            const listener = (event: any) => {
                if (event.data?.type === 'conversationsLoaded') {
                    window.removeEventListener('message', listener);
                    resolve(event.data.conversations || []);
                }
            };
            
            window.addEventListener('message', listener);
            this._vscode.postMessage({
                type: 'getConversations'
            });
        });
    }
    
    async createConversation(title?: string): Promise<string> {
        return new Promise((resolve) => {
            const listener = (event: any) => {
                if (event.data?.type === 'conversationCreated') {
                    window.removeEventListener('message', listener);
                    resolve(event.data.id);
                }
            };
            
            window.addEventListener('message', listener);
            this._vscode.postMessage({
                type: 'createConversation',
                title
            });
        });
    }
}