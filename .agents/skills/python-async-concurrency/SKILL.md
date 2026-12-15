---
name: python-async-concurrency
description: Implement or review Python asyncio workflows that run multiple operations concurrently. Use for bounded fan-out, worker queues, ordered or partial results, task ownership, external cancellation, deadlines, and shutdown of async resources.
metadata:
  version: "1.0.0"
  last-verified: "2026-12-08T19:56:11Z"
---

# Python Async Concurrency

Use this workflow when implementing or reviewing an asyncio operation that owns
concurrent work. Establish which tasks can run together, what callers receive
on failure, and how the work stops. For a single async call to an existing
client, follow the adapter's contract and resource lifetime.

## 1. Establish the caller's contract

Trace the operation from its entry point. Identify who owns the event loop,
the tasks it starts, and any borrowed client, stream, or connection. Use the
running loop in async code. Create a loop at a synchronous entry point only
when that entry point owns its lifetime.

Inspect the project's supported Python versions, async framework, and test
runner. Determine which operations are independent, their admission limit,
the required result order, and whether one failure should stop siblings or
produce an item-level error. Identify the deadline and what external work
may already have committed when a caller stops waiting.

## 2. Bound work before scheduling it

For a fixed small batch, a task per item may fit. For large or streaming
inputs, limit both active operations and work waiting to start. A semaphore
inside a task per item limits active calls but still schedules the entire
batch. Use a fixed set of workers pulling from an input iterator, or let a
producer await admission to a bounded queue. Choose a
positive limit from the workload and downstream capacity. Define how workers
stop on normal end of input as well as when the producer fails.
[Python asyncio queues](https://docs.python.org/3.14/library/asyncio-queue.html#queue)

For example, this Python 3.11+ batch has one worker task per available slot.
The caller supplies a sequence that stays unchanged for the duration of the
call. Workers share its synchronous iterator on one event loop and claim each
item before awaiting. Retaining the input and results costs space
proportional to the batch. For a stream, also bound buffered results, including
items held behind a slow earlier item when callers require ordered output.

```python
import asyncio
from collections.abc import Awaitable, Callable, Sequence


async def fetch_ordered(
    keys: Sequence[str],
    fetch: Callable[[str], Awaitable[str]],
    limit: int,
) -> list[str]:
    if limit < 1:
        raise ValueError("limit must be positive")

    remaining = iter(enumerate(keys))
    results: dict[int, str] = {}

    async def worker() -> None:
        for index, key in remaining:
            results[index] = await fetch(key)

    async with asyncio.TaskGroup() as group:
        workers = [group.create_task(worker()) for _ in range(min(limit, len(keys)))]

    for task in workers:
        task.result()  # Propagate an individually cancelled worker.
    return [results[index] for index in range(len(keys))]
```

## 3. Own completion and failure

Use the project's structured concurrency primitive. On Python 3.11+,
`asyncio.TaskGroup` waits for its children on scope exit. A child failure
other than cancellation normally cancels siblings and reports grouped
exceptions after cleanup. An individually cancelled child has different
semantics. Define how its caller learns that an item did not complete.
For partial results, catch expected item errors at the item boundary and
return their identities and outcomes. Let unexpected failures and external
cancellation propagate. Preserve relevant causes when translating a group
of exceptions to the public API.
[Python task groups](https://docs.python.org/3.14/library/asyncio-task.html#task-groups)

On a runtime without task groups, use the project's supported equivalent, or
retain explicit references to owned tasks, cancel unfinished children on
failure or parent cancellation, and await their termination before returning.
With default `asyncio.gather`, an exception can reach the caller while siblings
continue. Work meant to outlive a request needs a longer-lived owner that
observes errors and joins tasks during shutdown.
[Python concurrent task execution](https://docs.python.org/3.14/library/asyncio-task.html#running-tasks-concurrently)

## 4. Carry deadlines through cancellation and cleanup

Use a single deadline from the event loop's clock when queue wait, calls and
retries share an end-to-end budget. On Python 3.11+ the owner can wrap the
operation with `asyncio.timeout_at` and handle its timeout outside that scope.
Use the remaining budget with an older runtime's supported timeout mechanism.
Cancellation is cooperative and cleanup can extend elapsed time beyond the
deadline. Close owned resources in `async with` or `finally` and propagate
`CancelledError` after cleanup. Keep borrowed resources open for their owner.
[Python timeouts and cancellation](https://docs.python.org/3.14/library/asyncio-task.html#timeouts)

Keep blocking I/O off the event loop. When a call runs in a thread, cancellation
of its awaiting task can leave that call running. Give the blocking operation
its own stop or timeout policy and identify who observes its eventual result.
For a write with an unknown outcome, reconcile durable state before retrying.
[Python executor cancellation](https://docs.python.org/3.14/library/concurrent.futures.html#concurrent.futures.Future.cancel)

## 5. Verify the observable contract

Run focused checks through the caller using the project's async test runner
or an isolated loop. Coordinate test operations with events, barriers or
controllable futures. Use a watchdog to bound a stuck test.

- Hold several operations open, count active calls and admitted work, then
  release them out of order. Check the configured bounds and caller-visible
  ordering. Include empty input and an invalid limit when part of the API.
- Fail one child while a sibling holds a resource. In fail-fast mode, verify
  the failure reaches the caller after sibling cleanup. For partial results,
  check that successes and expected failures retain the correct item identities.
- Cancel the parent while multiple children are active. Await its terminal
  state, check the caller sees cancellation, and verify the owned tasks are
  finished and resources released when the caller regains control. Exercise
  deadline expiry separately where it changes the caller's outcome.

Report the interpreter, checks, and observed outcomes. With only a design,
diff, or unavailable target runtime, supply the ownership analysis and the
specific checks still needed. Mark those runtime outcomes unverified.
