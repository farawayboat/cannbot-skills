/**
 * Session State Manager
 *
 * Centralized manager for session state synchronization across process pool instances.
 * Provides real-time session state management and coordination.
 *
 * @module extension/services/SessionStateManager
 */

import { EventEmitter } from "events";

/**
 * Session state definition
 */
export interface SessionState {
  sessionId: string;
  processInstanceId: string; // Current process instance handling this session
  status: 'idle' | 'processing' | 'paused' | 'error';
  lastActive: number;
  contextTokens: number;
  metadata: Record<string, any>;
  lastUpdated: number;
}

/**
 * Central session state manager for coordinating sessions across process pool instances
 */
export class SessionStateManager {
  private sessions: Map<string, SessionState> = new Map();
  private subscribers: Array<(sessionId: string, state: SessionState) => void> = [];
  private eventEmitter: EventEmitter = new EventEmitter();

  /**
   * Register a session to a specific process instance
   */
  registerSession(sessionId: string, processInstanceId: string): void {
    const existingState = this.sessions.get(sessionId);

    const newState: SessionState = {
      sessionId,
      processInstanceId,
      status: 'idle',
      lastActive: Date.now(),
      contextTokens: 0,
      metadata: {},
      lastUpdated: Date.now()
    };

    if (existingState) {
      // Preserve existing metadata if it exists
      newState.metadata = { ...existingState.metadata, ...newState.metadata };
    }

    this.sessions.set(sessionId, newState);
    this.notifySubscribers(sessionId, newState);
    this.eventEmitter.emit('sessionRegistered', sessionId, newState);
  }

  /**
   * Update session state
   */
  updateSessionState(sessionId: string, newState: Partial<SessionState>): void {
    const currentState = this.sessions.get(sessionId);
    if (!currentState) {
      throw new Error(`Session ${sessionId} not found`);
    }

    // Merge the new state with current state
    const updatedState: SessionState = {
      ...currentState,
      ...newState,
      lastUpdated: Date.now()
    };

    this.sessions.set(sessionId, updatedState);
    this.notifySubscribers(sessionId, updatedState);
    this.eventEmitter.emit('stateUpdated', sessionId, updatedState);
  }

  /**
   * Get current session state
   */
  getSessionState(sessionId: string): SessionState | null {
    return this.sessions.get(sessionId) || null;
  }

  /**
   * Subscribe to session state changes
   */
  subscribe(callback: (sessionId: string, state: SessionState) => void): void {
    this.subscribers.push(callback);
  }

  /**
   * Unsubscribe from session state changes
   */
  unsubscribe(callback: (sessionId: string, state: SessionState) => void): void {
    const index = this.subscribers.indexOf(callback);
    if (index !== -1) {
      this.subscribers.splice(index, 1);
    }
  }

  /**
   * Publish state change notifications to all subscribers
   */
  private notifySubscribers(sessionId: string, state: SessionState): void {
    for (const subscriber of this.subscribers) {
      try {
        subscriber(sessionId, state);
      } catch (error) {
        console.error('Error in session state subscriber:', error);
      }
    }
  }

  /**
   * Restore session state from persistence
   */
  async restoreSession(sessionId: string): Promise<boolean> {
    // In a real implementation, this would restore from a persistent store
    // For now, just verify the session exists and is in a valid state
    const state = this.sessions.get(sessionId);
    if (!state) {
      return false;
    }

    // If the session was processing but the process instance is no longer active,
    // we might need to reassign it or pause it
    if (state.status === 'processing') {
      // Here we'd check if the process instance is still alive
      // For now, just mark it as paused for manual intervention
      this.updateSessionState(sessionId, { status: 'paused' });
    }

    this.eventEmitter.emit('sessionRestored', sessionId, state);
    return true;
  }

  /**
   * Clear session and remove from tracking
   */
  clearSession(sessionId: string): void {
    const state = this.sessions.get(sessionId);
    if (state) {
      this.sessions.delete(sessionId);
      this.eventEmitter.emit('sessionCleared', sessionId, state);

      // Notify subscribers that session was cleared
      for (const subscriber of this.subscribers) {
        try {
          subscriber(sessionId, { ...state, status: 'cleared' } as any);
        } catch (error) {
          console.error('Error in session clear notification:', error);
        }
      }
    }
  }

  /**
   * Get all active sessions for a process instance
   */
  getSessionsForProcess(processInstanceId: string): SessionState[] {
    if (processInstanceId === '*') {
      return Array.from(this.sessions.values());
    }
    return Array.from(this.sessions.values()).filter(
      session => session.processInstanceId === processInstanceId
    );
  }

  /**
   * Get all sessions with a specific status
   */
  getSessionsByStatus(status: SessionState['status']): SessionState[] {
    return Array.from(this.sessions.values()).filter(
      session => session.status === status
    );
  }

  /**
   * Cleanup stale sessions (older than timeout)
   */
  cleanupStaleSessions(timeoutMs: number = 30 * 60 * 1000): void { // 30 minutes default
    const now = Date.now();
    const expiredSessions: string[] = [];

    for (const [sessionId, state] of Array.from(this.sessions.entries())) {
      if (now - state.lastUpdated > timeoutMs) {
        expiredSessions.push(sessionId);
      }
    }

    for (const sessionId of expiredSessions) {
      this.clearSession(sessionId);
    }

    if (expiredSessions.length > 0) {
      this.eventEmitter.emit('staleSessionsCleared', expiredSessions);
    }
  }

  /**
   * Listen to specific events
   */
  on(event: 'sessionRegistered' | 'stateUpdated' | 'sessionRestored' | 'sessionCleared' | 'staleSessionsCleared', listener: (...args: any[]) => void): void {
    this.eventEmitter.on(event, listener);
  }

  /**
   * Remove event listener
   */
  off(event: 'sessionRegistered' | 'stateUpdated' | 'sessionRestored' | 'sessionCleared' | 'staleSessionsCleared', listener: (...args: any[]) => void): void {
    this.eventEmitter.off(event, listener);
  }

  /**
   * Get statistics about session states
   */
  getStats(): { total: number; byStatus: Record<string, number>; byProcess: Record<string, number> } {
    const stats = {
      total: this.sessions.size,
      byStatus: {} as Record<string, number>,
      byProcess: {} as Record<string, number>
    };

    for (const session of Array.from(this.sessions.values())) {
      stats.byStatus[session.status] = (stats.byStatus[session.status] || 0) + 1;
      stats.byProcess[session.processInstanceId] = (stats.byProcess[session.processInstanceId] || 0) + 1;
    }

    return stats;
  }
}