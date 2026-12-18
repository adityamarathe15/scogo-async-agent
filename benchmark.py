import asyncio, statistics, time, random
from async_agent import DecoupledAsyncAgent

def run_sequential(duration_s=4.0, model_latency_s=0.45):
    """Traditional blocking loop: capture -> send -> wait -> execute -> repeat."""
    t0 = time.monotonic()
    latencies = []
    calls = 0
    while (time.monotonic() - t0) < duration_s:
        capture_ts = time.monotonic()
        time.sleep(0.033)              # capture screenshot
        time.sleep(model_latency_s)    # blocking VLM inference
        calls += 1
        time.sleep(0.02)               # execute action
        latencies.append((time.monotonic() - capture_ts) * 1000)
    return {"calls": calls, "latencies": latencies}

async def main():
    print("Running benchmark: Sequential vs. Decoupled 4-Loop Async Agent (4.0s)...\n")
    seq = run_sequential()
    agent = DecoupledAsyncAgent()
    m = await agent.run()

    def p50(xs): return round(statistics.median(xs), 1) if xs else 0.0
    def p95(xs): return round(sorted(xs)[int(0.95 * (len(xs)-1))], 1) if xs else 0.0

    credit_saved = round(100 * (1 - m.infer_calls / max(1, m.frames_seen)), 1)
    print(f"TRADITIONAL SEQUENTIAL:")
    print(f"  p50 latency: {p50(seq['latencies'])} ms | p95: {p95(seq['latencies'])} ms | model calls: {seq['calls']}")
    print(f"\nDECOUPLED 4-LOOP ASYNC AGENT:")
    print(f"  p50 latency: {p50(m.latencies_ms)} ms | p95: {p95(m.latencies_ms)} ms | model calls: {m.infer_calls}")
    print(f"  frames seen (30 FPS): {m.frames_seen} | skipped unchanged: {m.frames_skipped_unchanged} | dropped backpressure: {m.frames_dropped_backpressure}")
    print(f"  mid-sentence preempts: {m.infer_preempted} | stale clicks blocked: {m.actions_blocked_stale}")
    print(f"  estimated inference credit reduction vs naive 30 FPS: {credit_saved}%")

if __name__ == "__main__":
    asyncio.run(main())
