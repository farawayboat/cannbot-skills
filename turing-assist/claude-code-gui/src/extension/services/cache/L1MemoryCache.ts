/**
 * L1 Memory Cache
 *
 * Level 1 cache implementation using in-memory storage with LRU+LFU eviction strategy.
 *
 * @module extension/services/cache/L1MemoryCache
 */

interface L1CacheEntry<T = any> {
  data: T;
  accessCount: number;
  lastAccessTime: number;
  ttl: number; // Time-to-live in milliseconds
  priority: number; // Priority based on session importance
  createdAt: number; // Creation time for TTL calculations
}

/**
 * Options for cache entry
 */
export interface L1CacheOptions {
  ttl?: number; // Time-to-live in milliseconds
  priority?: number; // Priority (0-1 scale, higher is more important)
}

/**
 * Level 1 Memory Cache with LRU+LFU hybrid eviction strategy
 */
export class L1MemoryCache {
  private cache: Map<string, L1CacheEntry>;
  private maxSize: number;
  private currentSize: number;

  constructor(maxSize: number = 100) {
    this.cache = new Map();
    this.maxSize = maxSize;
    this.currentSize = 0;
  }

  /**
   * Get cached data
   */
  get<T>(key: string): T | null {
    const entry = this.cache.get(key);

    if (!entry) {
      return null;
    }

    // Check if the entry has expired
    if (Date.now() - entry.createdAt > entry.ttl) {
      this.cache.delete(key);
      this.currentSize--;
      return null;
    }

    // Update access stats
    entry.accessCount++;
    entry.lastAccessTime = Date.now();

    return entry.data as T;
  }

  /**
   * Set cached data
   */
  set<T>(key: string, value: T, options?: L1CacheOptions): void {
    const now = Date.now();
    const ttl = options?.ttl ?? 300000; // Default 5 minutes
    const priority = options?.priority ?? 0.5; // Default medium priority

    // If cache is at max size, evict entries before adding new one
    if (this.currentSize >= this.maxSize) {
      this.evict();
    }

    const entry: L1CacheEntry<T> = {
      data: value,
      accessCount: 1,
      lastAccessTime: now,
      ttl,
      priority,
      createdAt: now
    };

    this.cache.set(key, entry);
    this.currentSize++;
  }

  /**
   * Hybrid LRU+LFU eviction strategy
   */
  evict(): void {
    if (this.cache.size === 0) return;

    // Find the lowest priority item that should be evicted
    let lowestPriorityKey: string | null = null;
    let lowestPriorityScore = Number.POSITIVE_INFINITY;

    for (const [key, entry] of Array.from(this.cache.entries())) {
      // Check if entry is expired first
      if (Date.now() - entry.createdAt > entry.ttl) {
        this.cache.delete(key);
        this.currentSize--;
        return; // Evict expired item immediately
      }

      // Calculate combined score based on recency, frequency, and priority
      const recencyFactor = this.calculateRecencyScore(entry.lastAccessTime);
      const frequencyFactor = this.calculateFrequencyScore(entry.accessCount);
      const priorityFactor = entry.priority;

      // Use weighted formula: 40% recency, 40% frequency, 20% explicit priority
      const score = (recencyFactor * 0.4) + (frequencyFactor * 0.4) + (priorityFactor * 0.2);

      if (score < lowestPriorityScore) {
        lowestPriorityScore = score;
        lowestPriorityKey = key;
      }
    }

    // Remove the lowest priority item
    if (lowestPriorityKey !== null) {
      this.cache.delete(lowestPriorityKey);
      this.currentSize--;
    }
  }

  /**
   * Calculate recency score (more recent = higher score)
   */
  private calculateRecencyScore(lastAccessTime: number): number {
    const now = Date.now();
    const timeDiff = now - lastAccessTime;

    // Higher score for more recent access (inverse relationship with time passed)
    // Using exponential decay to make recency factor significant
    return Math.exp(-timeDiff / (30 * 60 * 1000)); // 30 minute half-life for recency
  }

  /**
   * Calculate frequency score (more access = higher score)
   */
  private calculateFrequencyScore(accessCount: number): number {
    // Logarithmic scaling to prevent very frequently accessed items from dominating
    return Math.log(accessCount + 1);
  }

  /**
   * Get cache statistics
   */
  getStats(): {
    size: number;
    maxSize: number;
    utilization: number;
    hitCount: number;
    missCount: number;
  } {
    // This is a simplified version; in a real implementation you'd track hits/misses
    return {
      size: this.currentSize,
      maxSize: this.maxSize,
      utilization: this.currentSize / this.maxSize,
      hitCount: 0, // Would need to implement counters for actual usage
      missCount: 0
    };
  }

  /**
   * Clear the entire cache
   */
  clear(): void {
    this.cache.clear();
    this.currentSize = 0;
  }

  /**
   * Remove expired entries
   */
  cleanupExpired(): void {
    const now = Date.now();
    const expiredKeys: string[] = [];

    for (const [key, entry] of Array.from(this.cache.entries())) {
      if (now - entry.createdAt > entry.ttl) {
        expiredKeys.push(key);
      }
    }

    for (const key of expiredKeys) {
      this.cache.delete(key);
      this.currentSize--;
    }
  }

  /**
   * Get all cache keys
   */
  keys(): string[] {
    return Array.from(this.cache.keys());
  }
}