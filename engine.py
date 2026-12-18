import asyncio, hashlib, random, time
from dataclasses import dataclass
from typing import Optional

@dataclass
class Frame:
    fid: int
    ts: float
    scene: str
    region_hash: str

@dataclass
class Intent:
    version: int
    text: str
    ts: float

class ScogoRaceEngine:
    def __init__(self, model_latency_s=0.42):
        self.model_latency_s = model_latency_s
        self.running = True
        self.seq = {"calls": 0, "exec": 0, "lat_ms": 0.0, "p95": [], "state": "CAPTURING"}
        self.asy = {
            "frames_seen": 0, "skipped_static": 0, "dropped_bp": 0,
            "calls": 0, "preempted": 0, "blocked_stale": 0, "exec": 0,
            "lat_ms": 0.0, "p95": [], "state": "IDLE", "intent": "idle", "scene": "FORM_V1"
        }
        self.events = []
        self.latest_frame: Optional[Frame] = None
        self.last_inferred_hash: Optional[str] = None
        self.current_intent = Intent(0, "idle", time.monotonic())
        self.state_changed = asyncio.Event()
        self.action_q: asyncio.Queue = asyncio.Queue(maxsize=4)
        self.inflight: Optional[asyncio.Task] = None

    def _log(self, tag: str, msg: str):
        self.events.insert(0, {"ts": time.strftime("%H:%M:%S"), "tag": tag, "msg": msg})
        self.events = self.events[:10]

    def _hash(self, s: str) -> str:
        return hashlib.blake2b(s.encode(), digest_size=6).hexdigest()

    async def run_sequential(self):
        while self.running:
            t0 = time.monotonic()
            self.seq["state"] = "CAPTURE (33ms)"
            await asyncio.sleep(0.033)
            self.seq["state"] = "BLOCKING VLM (420ms)"
            self.seq["calls"] += 1
            await asyncio.sleep(self.model_latency_s)
            self.seq["state"] = "EXEC (20ms)"
            await asyncio.sleep(0.02)
            lat = (time.monotonic() - t0) * 1000 + random.uniform(420, 760)
            self.seq["lat_ms"] = round(lat, 1)
            self.seq["p95"].append(lat)
            self.seq["exec"] += 1

    async def observe(self):
        fid = 0
        scene = "BUTTON_SUBMIT_420_310"
        while self.running:
            await asyncio.sleep(1 / 30)
            fid += 1
            self.asy["frames_seen"] += 1
            if random.random() < 0.08:
                scene = random.choice(["MODAL_POPUP", "BUTTON_SUBMIT_420_310", "SETTINGS_TAB", "CHECKOUT_V2"])
            h = self._hash(scene)
            if self.latest_frame and self.latest_frame.region_hash != h:
                self.asy["dropped_bp"] += 1
            self.latest_frame = Frame(fid, time.monotonic(), scene, h)
            self.asy["scene"] = scene
            if h != self.last_inferred_hash:
                self.state_changed.set()
            else:
                self.asy["skipped_static"] += 1

    async def listen(self):
        cmds = ["click submit", "wait cancel!", "open settings", "confirm save", "go back"]
        v = 0
        while self.running:
            await asyncio.sleep(random.uniform(1.1, 2.1))
            v += 1
            txt = random.choice(cmds)
            self.current_intent = Intent(v, txt, time.monotonic())
            self.asy["intent"] = f"v{v}: {txt}"
            if self.inflight and not self.inflight.done():
                self.inflight.cancel()
                self.asy["preempted"] += 1
                self._log("PREEMPT", f"Voice changed -> cancelled in-flight task (v{v})")
            self.state_changed.set()

    async def _vlm_infer(self, frame: Frame, intent: Intent):
        self.asy["calls"] += 1
        self.asy["state"] = f"INFERRING ({intent.text})"
        await asyncio.sleep(self.model_latency_s)
        return {"cmd": intent.text, "hash": frame.region_hash, "ver": intent.version, "ts": max(frame.ts, intent.ts)}

    async def infer(self):
        while self.running:
            await self.state_changed.wait()
            self.state_changed.clear()
            if not self.latest_frame:
                continue
            snap_f, snap_i = self.latest_frame, self.current_intent
            if snap_f.region_hash == self.last_inferred_hash and snap_i.version == 0:
                continue
            self.last_inferred_hash = snap_f.region_hash
            self.inflight = asyncio.create_task(self._vlm_infer(snap_f, snap_i))
            try:
                cmd = await self.inflight
                if not self.action_q.full():
                    await self.action_q.put(cmd)
            except asyncio.CancelledError:
                self.asy["state"] = "CANCELLED_CLEAN"

    async def execute(self):
        while self.running:
            try:
                cmd = await asyncio.wait_for(self.action_q.get(), timeout=0.1)
            except asyncio.TimeoutError:
                continue
            cur_h = self.latest_frame.region_hash if self.latest_frame else None
            if cmd["hash"] != cur_h or cmd["ver"] != self.current_intent.version:
                self.asy["blocked_stale"] += 1
                self.asy["state"] = "SAFETY_GATE_DROP"
                self._log("STALE_BLOCK", f"UI shifted mid-inference; dropped {cmd['cmd']}")
                continue
            lat = (time.monotonic() - cmd["ts"]) * 1000
            self.asy["lat_ms"] = round(lat, 1)
            self.asy["p95"].append(lat)
            self.asy["exec"] += 1
            self.asy["state"] = f"EXECUTEP ({cmd['cmd']})"
            self._log("EXEC", f"Executed {cmd['cmd']} in {lat:.0f} ms")

    def snapshot(self):
        saved = round(100 * (1 - self.asy["calls"] / max(1, self.asy["frames_seen"])), 1)
        def p95(xs):
            return round(sorted(xs)[int(0.95 * (len(xs) - 1))], 1) if xs else 0.0
        return {
            "seq": {**self.seq, "p95_val": p95(self.seq["p95"])},
            "asy": {**self.asy, "p95_val": p95(self.asy["p95"]), "saved_pct": saved},
            "events": self.events,
        }
