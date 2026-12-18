import asyncio, hashlib, time, random
from dataclasses import dataclass
from typing import Optional

@dataclass
class Frame:
    frame_id: int
    ts: float
    pixels: bytes
    region_hash: str

@dataclass
class Intent:
    version: int
    text: str
    ts: float

class Metrics:
    def __init__(self):
        self.frames_seen = 0
        self.frames_dropped_backpressure = 0
        self.frames_skipped_unchanged = 0
        self.infer_calls = 0
        self.infer_preempted = 0
        self.actions_executed = 0
        self.actions_blocked_stale = 0
        self.latencies_ms = []

class DecoupledAsyncAgent:
    """4-loop concurrent computer-use agent with safety gating & zero backpressure queue."""
    def __init__(self, model_latency_s=0.45, duration_s=4.0):
        self.model_latency_s = model_latency_s
        self.duration_s = duration_s
        self.running = True
        self.metrics = Metrics()

        # Single-slot mailbox (prevents 30 FPS vs 2 FPS queue buildup)
        self.latest_frame: Optional[Frame] = None
        self.last_inferred_hash: Optional[str] = None
        self.current_intent = Intent(version=0, text="idle", ts=time.monotonic())
        self.action_queue: asyncio.Queue = asyncio.Queue(maxsize=4)
        self.state_changed = asyncio.Event()
        self.inflight_infer: Optional[asyncio.Task] = None

    def _compute_hash(self, pixels: bytes) -> str:
        return hashlib.blake2b(pixels, digest_size=8).hexdigest()

    async def observe(self):
        """Simulates 30 FPS screen capture with local pixel-diff gating."""
        fid = 0
        current_scene = b"button_submit_at_420_310"
        start = time.monotonic()
        while self.running and (time.monotonic() - start) < self.duration_s:
            await asyncio.sleep(1 / 30)
            fid += 1
            self.metrics.frames_seen += 1

            # 80% of frames are static (no credit burn), 20% have UI changes
            if random.random() < 0.06:
                current_scene = f"ui_state_{fid // 5}_{random.randint(0,1)}".encode()
            h = self._compute_hash(current_scene)

            if self.latest_frame is not None and self.latest_frame.region_hash != h:
                self.metrics.frames_dropped_backpressure += 1

            self.latest_frame = Frame(fid, time.monotonic(), current_scene, h)

            if h != self.last_inferred_hash:
                self.state_changed.set()
            else:
                self.metrics.frames_skipped_unchanged += 1
        self.running = False
        self.state_changed.set()

    async def listen(self):
        """Simulates streaming STT with mid-sentence intent preemption."""
        commands = ["click submit", "cancel click", "open settings", "click save"]
        v = 0
        start = time.monotonic()
        while self.running and (time.monotonic() - start) < self.duration_s:
            await asyncio.sleep(random.uniform(0.6, 1.2))
            v += 1
            self.current_intent = Intent(v, random.choice(commands), time.monotonic())
            # Preempt any stale in-flight inference immediately
            if self.inflight_infer and not self.inflight_infer.done():
                self.inflight_infer.cancel()
                self.metrics.infer_preempted += 1
            self.state_changed.set()

    async def _run_model(self, frame: Frame, intent: Intent):
        self.metrics.infer_calls += 1
        await asyncio.sleep(self.model_latency_s)
        return {
            "cmd": f"CLICK({intent.text})",
            "target_hash": frame.region_hash,
            "intent_version": intent.version,
            "origin_ts": max(frame.ts, intent.ts),
        }

    async def infer(self):
        while self.running:
            await self.state_changed.wait()
            self.state_changed.clear()
            if not self.running or self.latest_frame is None:
                break
            snap_frame = self.latest_frame
            snap_intent = self.current_intent
            if snap_frame.region_hash == self.last_inferred_hash and snap_intent.version == 0:
                continue
            self.last_inferred_hash = snap_frame.region_hash
            self.inflight_infer = asyncio.create_task(self._run_model(snap_frame, snap_intent))
            try:
                cmd = await self.inflight_infer
                if not self.action_queue.full():
                    await self.action_queue.put(cmd)
            except asyncio.CancelledError:
                continue

    async def execute(self):
        """Deterministic safety gate: drops stale coordinates before running."""
        while self.running or not self.action_queue.empty():
            try:
                cmd = await asyncio.wait_for(self.action_queue.get(), timeout=0.1)
            except asyncio.TimeoutError:
                continue
            cur_hash = self.latest_frame.region_hash if self.latest_frame else None
            if cmd["target_hash"] != cur_hash or cmd["intent_version"] != self.current_intent.version:
                self.metrics.actions_blocked_stale += 1
                continue
            latency_ms = (time.monotonic() - cmd["origin_ts"]) * 1000
            self.metrics.latencies_ms.append(latency_ms)
            self.metrics.actions_executed += 1

    async def run(self):
        await asyncio.gather(self.observe(), self.listen(), self.infer(), self.execute())
        return self.metrics
