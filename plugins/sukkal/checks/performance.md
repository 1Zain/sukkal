---
name: performance
description: Slow paths, wasted work and resource problems that will matter in production
severity: major
default: on
---
Find changes that will be noticeably slow or expensive at real data sizes.

Look for:
- N+1 queries: a query or API call inside a loop over records
- Loading whole tables or files into memory when a filter, limit or stream would do
- Missing pagination or limits on user-controlled list sizes
- Missing database indexes for new query patterns (filters, joins, sorts)
- Repeated expensive work in a hot path that could be computed once or cached
- Quadratic algorithms over inputs that can grow (nested loops, `includes` inside loops)
- Blocking calls on an event loop or UI thread
- Unbounded caches, queues or retries

Estimate the impact ("for 10k orders this makes 10k queries") in the finding.

Don't report:
- Micro-optimizations with no measurable effect
- Code that runs once at startup or in scripts, unless it's truly slow
