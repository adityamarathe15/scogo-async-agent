import asyncio
from fastapi import FastAPI
from fastapi.responses import HTMLResponse
import uvicorn
from engine import ScogoRaceEngine

app = FastAPI()
eng = ScogoRaceEngine()

@app.on_event("startup")
async def start_loops():
    asyncio.create_task(eng.run_sequential())
    asyncio.create_task(eng.observe())
    asyncio.create_task(eng.listen())
    asyncio.create_task(eng.infer())
    asyncio.create_task(eng.execute())

@app.get("/api/state")
def get_state():
    return eng.snapshot()

@app.get("/", response_class=HTMLResponse)
def index():
    return '''<html><head><title>Scogo AI Challenge // Async 4-Loop Agent</title>
<style>
body{background:#05080f;color:#e2e8f0;font-family:ui-monospace,monospace;padding:24px;margin:0}
h1{color:#38bdf8;margin:0 0 4px 0;font-size:22px} .sub{color:#94a3b8;font-size:13px;margin-bottom:20px}
.grid{display:grid;grid-template-columns:1fr 1fr;gap:18px}
.card{background:#0f172a;border:1px solid #1e293b;border-radius:10px;padding:18px}
.bad{border-top:4px solid #ef4444} .good{border-top:4px solid #a3e635}
.big{font-size:38px;font-weight:bold;margin:8px 0}
.bar-bg{height:10px;background:#1e293b;border-radius:6px;overflow:hidden;margin:10px 0}
.bar{height:100%;transition:width 0.25s}
.kpi{display:flex;justify-content:space-between;font-size:13px;padding:5px 0;border-bottom:1px solid #1e293b}
.log{background:#0b1120;border:1px solid #1e293b;border-radius:10px;padding:14px;margin-top:18px;font-size:12px}
.tag{padding:2px 6px;border-radius:4px;margin-right:8px;font-weight:bold}
.PREEMPT{background:#78350f;color:#fde68a} .STALE_BLOCK{background:#7f1d1d;color:#fecaca} .EXEC{background:#14532d;color:#bbf7d0}
</style></head><body>
<h1>SCOGO AI CHALLENGE // DECOUPLED 4-LOOP ASYNC AGENT</h1>
<div class="sub">Side-by-Side Live Race: Sequential Blocking Loop vs. Non-Blocking Mailbox + Preemption + UI-Hash Safety Gate</div>
<div class="grid">
  <div class="card bad">
    <div style="color:#f87171;font-weight:bold">LEGACY: SEQUENTIAL LOOP (BLOCKING)</div>
    <div class="big" id="seq-lat" style="color:#ef4444">-- ms</div>
    <div class="bar-bg"><div id="seq-bar" class="bar" style="background:#ef4444;width:85%"></div></div>
    <div class="kpi"><span>State</span><b id="seq-st">--</b></div>
    <div class="kpi"><span>p95 Latency</span><b id="seq-p95">-- ms</b></div>
    <div class="kpi"><span>Model Calls</span><b id="seq-calls">0</b></div>
    <div class="kpi"><span>Actions Executed</span><b id="seq-exec">0</b></div>
  </div>
  <div class="card good">
    <div style="color:#a3e635;font-weight:bold">OURS: DECOUPLED 4-LOOP ASYNC AGENT</div>
    <div class="big" id="asy-lat" style="color:#a3e635">-- ms</div>
    <div class="bar-bg"><div id="asy-bar" class="bar" style="background:#a3e635;width:35%"></div></div>
    <div class="kpi"><span>State</span><b id="asy-st">--</b></div>
    <div class="kpi"><span>p95 Latency</span><b id="asy-p95">-- ms</b></div>
    <div class="kpi"><span>Credit Reduction (vs 30 FPS)</span><b id="asy-save" style="color:#38bdf8">--%</b></div>
    <div class="kpi"><span>Preempted Intents (Mid-Sentence)</span><b id="asy-pre" style="color:#facc15">0</b></div>
    <div class="kpi"><span>Stale Clicks Blocked (UI Hash)</span><b id="asy-blk" style="color:#f87171">0</b></div>
    <div class="kpi"><span>Backpressure Dropped Frames</span><b id="asy-bp">0</b></div>
  </div>
</div>
<div class="log"><b>LIVE DETERMINISTIC EVENT STREAM</b><div id="ev" style="margin-top:8px"></div></div>
<script>
async function tick(){
  const d = await (await fetch("/api/state")).json();
  document.getElementById("seq-lat").textContent = d.seq.lat_ms + " ms";
  document.getElementById("seq-bar").style.width = Math.min(100, d.seq.lat_ms / 13) + "%";
  document.getElementById("seq-st").textContent = d.seq.state;
  document.getElementById("seq-p95").textContent = d.seq.p95_val + " ms";
  document.getElementById("seq-calls").textContent = d.seq.calls;
  document.getElementById("seq-exec").textContent = d.seq.exec;
  document.getElementById("asy-lat").textContent = d.asy.lat_ms + " ms";
  document.getElementById("asy-bar").style.width = Math.min(100, d.asy.lat_ms / 13) + "%";
  document.getElementById("asy-st").textContent = d.asy.state;
  document.getElementById("asy-p95").textContent = d.asy.p95_val + " ms";
  document.getElementById("asy-save").textContent = d.asy.saved_pct + "%";
  document.getElementById("asy-pre").textContent = d.asy.preempted;
  document.getElementById("asy-blk").textContent = d.asy.blocked_stale;
  document.getElementById("asy-bp").textContent = d.asy.dropped_bp;
  document.getElementById(`ev`).innerHTML = d.events.map(e =>
    `<div style="margin:4px 0"><span style="color:#64748b">${e.ts}</span> <span class="tag ${e.tag}">${e.tag}</span> ${e.msg}</div>`
  ).join("");
}
setInterval(tick, 250); tick();
</script></body></html>'''

if __name__ == "__main__":
    uvicorn.run(app, host="0.0.0.0", port=8002, log_level="error")
