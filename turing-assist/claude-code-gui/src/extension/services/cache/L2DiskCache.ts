/**
 * L2 Disk Cache
 *
 * Level 2 cache implementation using disk storage with intelligent eviction based on importance scoring.
 *
 * @module extension/services/cache/L2DiskCache
 */

import * as fs from 'fs/promises';
import * as path from 'path';

interface L2CacheEntry {
  data: string; // JSON serialized data
  lastModified: number;
  accessCount: number;
  importanceScore: number; // Score based on content importance
  ttl: number; // Time-to-live in milliseconds
  createdAt: number; // Creation time for TTL calculations
}

/**
 * Options for L2 cache entry
 */
export interface L2CacheOptions {
  importance?: number; // Importance score (0-1 scale, higher is more important)
  ttl?: number; // Time-to-live in milliseconds
}

/**
 * Level 2 Disk Cache with intelligent eviction based on importance scoring
 */
export class L2DiskCache {
  private cacheDir: string;
  private maxSize: number;
  private currentSize: number = 0;
  private stats: { hits: number; misses: number; evictions: number } = {
    hits: 0,
    misses: 0,
    evictions: 0
  };

  constructor(cacheDir: string, maxSizeInMB: number = 100) {
    this.cacheDir = cacheDir;
    this.maxSize = maxSizeInMB * 1024 * 1024; // Convert MB to bytes
    this.ensureCacheDirectory();
  }

  /**
   * Get cached data by key
   */
  async get<T>(key: string): Promise<T | null> {
    const filePath = this.getFilePath(key);

    try {
      const fileInfo = await fs.stat(filePath);

      // Check if the file exists and is not expired
      const content = await fs.readFile(filePath, 'utf8');
      const entry: L2CacheEntry = JSON.parse(content);

      if (Date.now() - entry.createdAt > entry.ttl) {
        await this.deleteFile(key);
        return null;
      }

      // Update access stats
      entry.accessCount++;
      entry.lastModified = Date.now();

      // Update the stored entry with new access count
      await this.updateEntry(key, entry);

      this.stats.hits++;
      return JSON.parse(entry.data) as T;
    } catch (error) {
      this.stats.misses++;
      return null;
    }
  }

  /**
   * Set cached data
   */
  async set<T>(key: string, value: T, options?: L2CacheOptions): Promise<void> {
    const now = Date.now();
    const ttl = options?.ttl ?? 3600000; // Default 1 hour
    const importanceScore = options?.importance ?? 0.5; // Default medium importance

    // Calculate approximate size of the data
    const dataStr = JSON.stringify(value);
    const entry: L2CacheEntry = {
      data: dataStr,
      lastModified: now,
      accessCount: 1,
      importanceScore,
      ttl,
      createdAt: now
    };

    // Check if we need to evict items before adding new one
    const estimatedSize = Buffer.byteLength(JSON.stringify(entry));
    await this.checkAndEvictIfNeeded(estimatedSize);

    // Write the entry to disk
    const filePath = this.getFilePath(key);
    await fs.writeFile(filePath, JSON.stringify(entry), 'utf8');

    // Update current size
    this.currentSize += estimatedSize;
  }

  /**
   * Update an existing entry's metadata
   */
  private async updateEntry(key: string, entry: L2CacheEntry): Promise<void> {
    const filePath = this.getFilePath(key);
    await fs.writeFile(filePath, JSON.stringify(entry), 'utf8');
  }

  /**
   * Check if we need to evict items and evict if necessary
   */
  private async checkAndEvictIfNeeded(newEntrySize: number): Promise<void> {
    // Get current cache size
    this.currentSize = await this.getCurrentCacheSize();

    // If adding the new entry would exceed the max size, evict some entries
    if (this.currentSize + newEntrySize > this.maxSize) {
      // Calculate how much space we need to free
      const spaceToFree = (this.currentSize + newEntrySize) - this.maxSize;

      // Evict entries until we have enough space
      await this.evict(spaceToFree);
    }
  }

  /**
   * Intelligent eviction based on importance scoring
   */
  private async evict(spaceToFree: number): Promise<void> {
    const allFiles = await this.getAllCacheFiles();

    if (allFiles.length === 0) return;

    // Sort files by their eviction score (lower scores get evicted first)
    // The eviction score is calculated as: (1 - importanceScore) * accessRecencyFactor
    const sortedFiles = allFiles.sort((a, b) => {
      const scoreA = this.calculateEvictionScore(a.entry);
      const scoreB = this.calculateEvictionScore(b.entry);
      return scoreA - scoreB;
    });

    // Evict files until we free up enough space
    let freedSpace = 0;
    for (const file of sortedFiles) {
      try {
        const stats = await fs.stat(file.filePath);
        const fileSize = stats.size;

        await this.deleteFile(path.basename(file.filePath, '.json'));
        freedSpace += fileSize;
        this.stats.evictions++;

        if (freedSpace >= spaceToFree) {
          break;
        }
      } catch (error) {
        console.error(`Error deleting cache file:`, error);
      }
    }
  }

  /**
   * Calculate eviction score for an entry
   * Lower scores mean higher likelihood of eviction
   */
  private calculateEvictionScore(entry: L2CacheEntry): number {
    const now = Date.now();
    const timeDiff = now - entry.lastModified;

    // Factors in the eviction score calculation:
    // 1. Inverse of importance score (less important = higher chance of eviction)
    // 2. Recency factor (longer since access = higher chance of eviction)
    // 3. Frequency factor (less accessed = higher chance of eviction)

    const importanceFactor = 1 - entry.importanceScore; // Inverse importance
    const recencyFactor = timeDiff / (24 * 60 * 60 * 1000); // Days since last access
    const frequencyFactor = 1 / (entry.accessCount + 1); // Inverse access frequency

    return (importanceFactor * 0.5) + (recencyFactor * 0.3) + (frequencyFactor * 0.2);
  }

  /**
   * Get all cache files with their entries
   */
  private async getAllCacheFiles(): Promise<Array<{ filePath: string; entry: L2CacheEntry }>> {
    try {
      const files = await fs.readdir(this.cacheDir);
      const cacheFiles = [];

      for (const file of files) {
        if (file.endsWith('.json')) {
          try {
            const filePath = path.join(this.cacheDir, file);
            const content = await fs.readFile(filePath, 'utf8');
            const entry: L2CacheEntry = JSON.parse(content);

            cacheFiles.push({ filePath, entry });
          } catch (error) {
            console.error(`Error reading cache file ${file}:`, error);
          }
        }
      }

      return cacheFiles;
    } catch (error) {
      console.error('Error reading cache directory:', error);
      return [];
    }
  }

  /**
   * Delete a cache file
   */
  private async deleteFile(key: string): Promise<void> {
    const filePath = this.getFilePath(key);
    try {
      const stats = await fs.stat(filePath);
      await fs.unlink(filePath);
      this.currentSize -= stats.size;
    } catch (error) {
      // File might not exist, that's okay
    }
  }

  /**
   * Get the file path for a cache key
   */
  private getFilePath(key: string): string {
    // Sanitize key to be a valid filename
    const sanitizedKey = key.replace(/[^a-z0-9._-]/gi, '_').substring(0, 100);
    return path.join(this.cacheDir, `${sanitizedKey}.json`);
  }

  /**
   * Ensure cache directory exists
   */
  private async ensureCacheDirectory(): Promise<void> {
    try {
      await fs.mkdir(this.cacheDir, { recursive: true });
    } catch (error) {
      console.error('Error creating cache directory:', error);
    }
  }

  /**
   * Cleanup expired entries
   */
  async cleanupExpired(): Promise<void> {
    const allFiles = await this.getAllCacheFiles();
    const now = Date.now();

    for (const file of allFiles) {
      if (now - file.entry.createdAt > file.entry.ttl) {
        await this.deleteFile(path.basename(file.filePath, '.json'));
      }
    }
  }

  /**
   * Get current cache size in bytes
   */
  private async getCurrentCacheSize(): Promise<number> {
    try {
      const files = await fs.readdir(this.cacheDir);
      let totalSize = 0;

      for (const file of files) {
        if (file.endsWith('.json')) {
          const filePath = path.join(this.cacheDir, file);
          const stats = await fs.stat(filePath);
          totalSize += stats.size;
        }
      }

      return totalSize;
    } catch (error) {
      console.error('Error calculating cache size:', error);
      return 0;
    }
  }

  /**
   * Get cache statistics
   */
  getStats(): {
    size: number;
    maxSize: number;
    utilization: number;
    hits: number;
    misses: number;
    evictions: number;
  } {
    return {
      size: this.currentSize,
      maxSize: this.maxSize,
      utilization: this.maxSize > 0 ? this.currentSize / this.maxSize : 0,
      hits: this.stats.hits,
      misses: this.stats.misses,
      evictions: this.stats.evictions
    };
  }

  /**
   * Clear the entire cache
   */
  async clear(): Promise<void> {
    try {
      const files = await fs.readdir(this.cacheDir);
      for (const file of files) {
        if (file.endsWith('.json')) {
          await fs.unlink(path.join(this.cacheDir, file));
        }
      }
      this.currentSize = 0;
    } catch (error) {
      console.error('Error clearing cache:', error);
    }
  }
}