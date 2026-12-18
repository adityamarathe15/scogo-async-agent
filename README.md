# scogo-async-agent: Decoupled 4-Loop Computer-Use Agent

A non-blocking **4-loop `asyncio` computer-use agent** prototype built for the **Scogo AI Engineering Challenge**—decoupling perception, voice intent, VLM inference, and execution with robotics-grade safety gating to stay under `< 1 s` latency without changing the underlying model.

## Architecture (4 Concurrent Loops)
1. *`observe()` (30 FPS → Single-Slot Mailbox)** — Captures frames into a single-slot `latest_frame` mailbox (overwriting stale frames instead of queuing them) and runs a `blake2b` region-hash diff gate so unchanged screens skip inference.
2. **listen()` (Streaming Intent + Preemption)** — Tracks an `intent_version` counter. Any mid-sentence instruction update immediately cancels the in-flight inference task (`asyncio.Task.cancel()`).
3. **infer()` (Event-Driven, Zero Polling)** — Sleeps on an `asyncio.Event` until either the UI hash changes or voice intent updates.
4. **execute()` (Optimistic UI-Hash Safety Gate)** — Verifies that both `target_hash` and `intent_version` still match the live state before executing—dropping stale click coordinates if the UI layout shifted mid-inference.

## Live Race Dashboard Results (`bhttp://localhost:8002``)

| Metric | Legacy Sequential (Blocking) | Decoupled 4-Loop Async |
| :--- | :---: | :---:
| | **Current Latency** | `924.8 ms` | **`442.4 ms`** |
| **p95 Latency** | `1216.6 ms` | **`442.4 ms` (2.75× faster)** |
| **Credit Reduction (vs 30 FPS)** | `—` | **`93.4%`** |
| **Preempted Intents (Mid-Sentence)** | `0` | **`8`** |
| **Stale Clicks Blocked (UI Hash)** | `0` | **`12`** |
| **Backpressure Dropped Frames** | `0` | **`32`** |

## Quick Start

```bash
# 1. CLI Benchmark
python3 benchmark.py

# 2. Live Side-by-Side Race Dashboard
python3 -m venv --system-site-packages venv
./venv/bin/pip install fastapi uvicorn
./venv/bin/python server.py
# Open http://localhost:8002
```
