---
name: concurrency
description: Races, deadlocks and unsafe shared state
severity: critical
default: off
---
Find bugs that only appear when things run at the same time.

Look for:
- Check-then-act races (read, decide, write) on shared data without a lock or transaction
- Handlers that aren't idempotent but can be retried or delivered twice (webhooks, queues, payments)
- Shared mutable state across requests, threads or goroutines without synchronization
- Locks taken in different orders (deadlock risk), or held across slow I/O
- Missing unique constraints where the code assumes uniqueness
- Async code that assumes ordering it doesn't have

Don't report:
- Single-threaded scripts and code that clearly runs once
