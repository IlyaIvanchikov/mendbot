# slack/interactions.py — Explained for Node.js Developers

This file handles **user interactions** — parsing approval responses and the thread-based
message waiting mechanism. The `ThreadWaiter` is the most complex part — it's essentially
a **manual Promise implementation using threads**.

---

```python
# slack/interactions.py
from __future__ import annotations

import logging
import threading

logger = logging.getLogger(__name__)
```
Standard imports. `threading` is the key module here — provides thread synchronization primitives.
In Node.js, you almost never need this because of the event loop. In Python, we need it because
the pipeline runs in a thread and needs to wait for a Slack event that arrives on a different thread.

---

## Pure Parsing Functions

```python
_FIX_WORDS = {"fix", "fix it", "yes", "go", "proceed", "approve", "approved", "do it", "y"}
_SKIP_WORDS = {"skip", "no", "cancel", "reject", "pass", "n", "nope"}
```
**Sets** (not arrays!). Like `new Set(["fix", "yes", ...])` in JS.
Sets have O(1) lookup — `"yes" in _FIX_WORDS` is instant, like `Set.has("yes")` in JS.
Leading `_` = private to this module.

```python
def parse_approval(text: str) -> str | None:
    cleaned = text.strip().lower()
    if cleaned in _FIX_WORDS:
        return "fix"
    if cleaned in _SKIP_WORDS:
        return "skip"
    return None
```
Converts user text to a decision:
- `text.strip().lower()` — like `text.trim().toLowerCase()` in JS
- `cleaned in _FIX_WORDS` — like `FIX_WORDS.has(cleaned)` in JS (Set lookup)
- Returns `None` (null) if the text doesn't match any known word

Node.js equivalent:
```javascript
function parseApproval(text) {
  const cleaned = text.trim().toLowerCase();
  if (FIX_WORDS.has(cleaned)) return 'fix';
  if (SKIP_WORDS.has(cleaned)) return 'skip';
  return null;
}
```

```python
def parse_repo_selection(text: str, available_repos: list[str]) -> str | None:
    cleaned = text.strip().lower()
    if cleaned in available_repos:
        return cleaned
    return None
```
Validates user's repo name against the list. `cleaned in available_repos` — the `in` operator
works on lists too (like `available_repos.includes(cleaned)` in JS), but it's O(n) for lists.
For a small list this doesn't matter.

```python
def parse_branch_selection(text: str) -> str:
    return text.strip().lower()
```
Just normalizes the branch name. No validation — accepts whatever the user types.

---

## ThreadWaiter — The Manual Promise

```python
class ThreadWaiter:
    """Waits for a specific reply in a Slack thread. Fully synchronous (threading-based)."""
```

### Why does this exist?

In Node.js, you'd do this with a simple Promise:
```javascript
const reply = await new Promise((resolve) => {
  pendingReplies.set(threadKey, resolve);
});
```
When a Slack event arrives, you call `resolve(replyData)` and the awaiting code continues.

Python doesn't have this luxury. The pipeline runs in a **thread** (not async), and Slack events
arrive on a **different thread**. We need a way for Thread A to say "I'm waiting" and Thread B
to say "here's the data, wake up". This is what `threading.Event` does.

### Constructor

```python
    def __init__(self):
        self._lock = threading.Lock()
        self._waiters: dict[str, threading.Event] = {}
        self._results: dict[str, dict] = {}
```
- `self._lock` — a **mutex** (mutual exclusion lock). Like a `Mutex` in other languages.
  Prevents two threads from modifying `_waiters`/`_results` at the same time.
  Node.js doesn't need this because it's single-threaded.

- `self._waiters` — maps `"channel:thread_ts"` → `threading.Event`.
  An Event is like a traffic light: starts red, can be set to green.

- `self._results` — maps `"channel:thread_ts"` → `{text, user}`.
  Stores the reply data until the waiting thread picks it up.

Node.js mental model:
```javascript
class ThreadWaiter {
  constructor() {
    this.pendingResolves = new Map(); // key → resolve function
    this.results = new Map();         // key → reply data
  }
}
```

### wait_for_reply — "I want to wait for a reply"

```python
    def wait_for_reply(self, channel: str, thread_ts: str, timeout: float = 600.0) -> dict:
        key = f"{channel}:{thread_ts}"
        event = threading.Event()
        with self._lock:
            self._waiters[key] = event
```
**`key = f"{channel}:{thread_ts}"`** — creates a unique key like `"C01ABC:1773041516.921309"`.

**`event = threading.Event()`** — creates a new "traffic light" (starts red/unset).
- `.wait()` — blocks until the light turns green (or timeout)
- `.set()` — turns the light green (wakes up the waiter)

**`with self._lock:`** — acquires the mutex lock for the block inside.
Like `mutex.lock(); try { ... } finally { mutex.unlock(); }` — but Python's `with` statement
handles the unlock automatically (even if an exception occurs). `with` is like a try/finally
for resources — similar to `using` in C# or try-with-resources in Java.

Node.js equivalent of this part:
```javascript
async waitForReply(channel, threadTs, timeout = 600000) {
  const key = `${channel}:${threadTs}`;
  const { promise, resolve } = Promise.withResolvers();
  this.pendingResolves.set(key, resolve);
```

```python
        logger.info(f"Waiting for reply in {key} (timeout={timeout}s)")
        got_reply = event.wait(timeout=timeout)
```
**`event.wait(timeout=timeout)`** — THIS IS THE BLOCKING CALL.
The thread **stops here** and waits up to 600 seconds for someone to call `event.set()`.
Returns `True` if the event was set (got a reply), `False` if it timed out.

Node.js equivalent: `const reply = await Promise.race([promise, timeoutPromise(600000)]);`

```python
        with self._lock:
            self._waiters.pop(key, None)
            result = self._results.pop(key, None)
```
After waking up (either by reply or timeout), clean up:
- `.pop(key, None)` — removes and returns the value. Like `Map.get(key)` + `Map.delete(key)`.
  The second arg `None` is the default if key doesn't exist (prevents `KeyError`).

```python
        if not got_reply or result is None:
            raise TimeoutError(f"No reply received in thread {key} within {timeout}s")
```
**`raise`** = `throw` in JS. `TimeoutError` is a built-in Python exception.
```javascript
throw new Error(`No reply received in thread ${key} within ${timeout}ms`);
```

```python
        logger.info(f"Got reply in {key}: {result['text']!r}")
        return result
```
`!r` inside an f-string — calls `repr()` on the value, which adds quotes and escapes special chars.
Like `JSON.stringify(result.text)` but for a single value. Useful for logging to see exact content.

### receive_reply — "A reply arrived!"

```python
    def receive_reply(self, channel: str, thread_ts: str, text: str, user: str) -> bool:
        key = f"{channel}:{thread_ts}"
        with self._lock:
            event = self._waiters.get(key)
            if event is None:
                return False
            self._results[key] = {"text": text, "user": user}
            event.set()
        return True
```
This is called by `bot.py` when a Slack thread reply arrives (from the event handler thread).

Step by step:
1. Build the key from channel + thread_ts
2. Acquire the lock (so we safely access shared data)
3. Look up if anyone is waiting for this key — `self._waiters.get(key)` returns `None` if no one is waiting
4. If no one is waiting → return `False` (this reply wasn't for us)
5. Store the reply data: `{"text": text, "user": user}` — like `{ text, user }` in JS
6. **`event.set()`** — turns the traffic light GREEN! This wakes up the thread that called `event.wait()`
7. Return `True` (reply was delivered)

Node.js equivalent:
```javascript
receiveReply(channel, threadTs, text, user) {
  const key = `${channel}:${threadTs}`;
  const resolve = this.pendingResolves.get(key);
  if (!resolve) return false;
  resolve({ text, user });  // ← resolves the Promise!
  this.pendingResolves.delete(key);
  return true;
}
```

### The full flow visualized:

```
Thread A (pipeline)              Thread B (Slack event handler)
│                                │
├─ wait_for_reply()              │
│  ├─ creates Event              │
│  ├─ stores in _waiters         │
│  ├─ event.wait() ← BLOCKS     │
│  │                             │
│  │   (10 seconds pass...)      │
│  │                             ├─ User types "fix" in Slack
│  │                             ├─ receive_reply("fix")
│  │                             │  ├─ finds Event in _waiters
│  │                             │  ├─ stores {"text":"fix"} in _results
│  │                             │  └─ event.set() ← WAKES UP Thread A
│  │                             │
│  ├─ event.wait() returns True  │
│  ├─ reads result from _results │
│  └─ returns {"text":"fix"}     │
│                                │
├─ continues pipeline...         │
```

### cancel — "Stop waiting"

```python
    def cancel(self, channel: str, thread_ts: str) -> None:
        key = f"{channel}:{thread_ts}"
        with self._lock:
            event = self._waiters.pop(key, None)
            self._results.pop(key, None)
        if event is not None:
            event.set()
```
Cancels a pending wait. Cleans up the waiter and result, then calls `event.set()` to wake up
the waiting thread. The waiting thread will see `result is None` and raise `TimeoutError`.

Like calling `reject(new Error('cancelled'))` on a pending Promise.
