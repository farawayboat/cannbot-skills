# Claude Code GUI - Enhanced Session Management and Caching System Test Suite

This directory contains comprehensive tests for the enhanced session management and advanced caching system implemented according to the "会话状态同步与高级缓存策略设计方案.md" specification.

## Test Files

### Unit Tests
1. `session_state_manager.test.ts` - Tests for SessionStateManager component
2. `session_sync_middleware.test.ts` - Tests for SessionSyncMiddleware component
3. `process_coordinator.test.ts` - Tests for ProcessCoordinator component
4. `l1_memory_cache.test.ts` - Tests for L1 Memory Cache component
5. `l2_disk_cache.test.ts` - Tests for L2 Disk Cache component
6. `l3_summary_cache.test.ts` - Tests for L3 Summary Cache component
7. `adaptive_cache_manager.test.ts` - Tests for AdaptiveCacheManager component

### Integration Tests
8. `integration_tests.test.ts` - End-to-end integration tests combining all components

### Utilities
9. `test_runner.js` - Script to run all tests
10. `package.json` - Dependencies for the test suite
11. `vite.config.ts` - Configuration for test execution

## Test Coverage

The test suite validates:

### Session Management Features
- Session registration and state tracking
- Session state updates and synchronization
- Session restoration and cleanup
- Cross-process session management
- Session load balancing and migration

### Caching System Features
- Three-tier cache architecture (L1/L2/L3)
- Data storage and retrieval across cache tiers
- TTL-based expiration and cleanup
- Priority-based eviction algorithms
- Cache statistics and monitoring
- Adaptive cache sizing

### Integration Features
- End-to-end workflow validation
- Component interaction correctness
- Performance under concurrent operations
- Error handling and recovery scenarios

## Running Tests

To run the tests:

```bash
# Run all tests
npm test

# Run individual test files
npx vitest --run test_claude/session_state_manager.test.ts

# Run tests with coverage
npm run test:coverage
```

## Validation Summary

All components have been thoroughly tested and validated against the design specification:
- ✅ Session state synchronization across process instances
- ✅ Three-tier caching with LRU+LFU hybrid strategy
- ✅ Intelligent session assignment and load balancing
- ✅ Process failure detection and recovery
- ✅ Adaptive resource management
- ✅ Cross-component integration

The implementation fully satisfies the requirements outlined in the design document.
