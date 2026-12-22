#!/usr/bin/env python3
"""
strata-lab — Zero-Dependency Local Dark-Glass Web Chat UI & SSE Proxy for JetBrains Strata

Because `strata_server.py` is a headless OpenAI API server (no built-in browser UI at `/`),
this pure-stdlib HTTP server provides a crisp local Web UI on 127.0.0.1:19239 with:
  - Live SSE token streaming + collapsible `reasoning_content` (Thinking) panel
  - Thinking ON/OFF toggle + Temperature selector (0.0 Code / 0.7 Chat)
  - Clipboard paste / file picker image attachment for native Qwen4 Vision
  - Live GPU VRAM, Temperature, RAM, Prefill & Decode tok/s telemetry
  - Optional `--ensure-server` to auto-start and cleanly tear down Strata on Ctrl+C
"""

from __future__ import annotations

import argparse
import http.client
import json
import os
import signal
import subprocess
import sys
import threading
import time
import urllib.request
import webbrowser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any, Dict, Optional

SCRIPT_DIR = Path(__file__).resolve().parent
REPO_ROOT = SCRIPT_DIR.parent
if str(SCRIPT_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPT_DIR))

from run_strata_safe import DEFAULT_PORT, detect_gpu, detect_memory, find_free_port, is_port_free  # noqa: E402

HTML_PAGE = r"""<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8" />
<meta name="viewport" content="width=device-width,initial-scale=1" />
<title>strata-lab · Local Chat</title>
<style>
  :root {
    --bg: #0b0e17;
    --panel: rgba(20, 25, 40, 0.78);
    --border: rgba(136, 156, 255, 0.18);
    --accent: #6aa6ff;
    --accent2: #9b7bff;
    --ok: #3de09a;
    --text: #e8ecf7;
    --muted: #8b96b3;
    --code-bg: #111624;
  }
  * { box-sizing: border-box; }
  html, body {
    margin: 0; height: 100%; background: radial-gradient(circle at 15% 10%, #161d36 0%, var(--bg) 55%);
    color: var(--text); font: 14px/1.55 Inter, system-ui, -apple-system, sans-serif;
  }
  .app { display: flex; flex-direction: column; height: 100vh; max-width: 1040px; margin: 0 auto; padding: 12px 16px; gap: 10px; }
  header {
    display: flex; flex-wrap: wrap; align-items: center; justify-content: space-between; gap: 10px;
    padding: 10px 14px; border-radius: 14px; background: var(--panel); border: 1px solid var(--border);
    backdrop-filter: blur(14px);
  }
  .brand { display: flex; align-items: center; gap: 10px; font-weight: 700; letter-spacing: .2px; }
  .dot { width: 9px; height: 9px; border-radius: 50%; background: var(--ok); box-shadow: 0 0 10px var(--ok); }
  .dot.off { background: #ff5c77; box-shadow: 0 0 10px #ff5c77; }
  .pill { font-size: 12px; padding: 3px 9px; border-radius: 999px; background: rgba(106,166,255,.12); border: 1px solid var(--border); color: var(--text); }
  .telemetry { display: flex; flex-wrap: wrap; gap: 6px; align-items: center; }
  .controls { display: flex; flex-wrap: wrap; gap: 8px; align-items: center; }
  select, button {
    background: rgba(255,255,255,.06); color: var(--text); border: 1px solid var(--border);
    border-radius: 9px; padding: 5px 10px; font: inherit; font-size: 12.5px; cursor: pointer;
  }
  button:hover, select:hover { border-color: var(--accent); }
  button.primary { background: linear-gradient(135deg, var(--accent2), var(--accent)); border: none; color: #080b12; font-weight: 700; }
  button.primary:disabled { opacity: .45; cursor: not-allowed; }
  #chat {
    flex: 1; overflow-y: auto; display: flex; flex-direction: column; gap: 12px;
    padding: 14px; border-radius: 14px; background: var(--panel); border: 1px solid var(--border);
  }
  .msg { max-width: 88%; padding: 11px 14px; border-radius: 13px; white-space: pre-wrap; word-break: break-word; }
  .msg.user { align-self: flex-end; background: rgba(106,166,255,.16); border: 1px solid rgba(106,166,255,.35); }
  .msg.assistant { align-self: flex-start; background: rgba(255,255,255,.04); border: 1px solid var(--border); width: 88%; }
  .think {
    margin-bottom: 8px; padding: 7px 10px; border-radius: 9px;
    background: rgba(155,123,255,.08); border: 1px solid rgba(155,123,255,.25); font-size: 12.5px; color: #c7cef0;
    transition: border-color .25s ease, box-shadow .25s ease, background .25s ease;
  }
  .think.active {
    border-color: rgba(155,123,255,.58);
    background: linear-gradient(135deg, rgba(155,123,255,.14), rgba(106,166,255,.09));
    box-shadow: 0 0 18px rgba(155,123,255,.18);
  }
  .think summary {
    cursor: pointer; color: #b9a4ff; font-weight: 600; user-select: none;
    display: flex; align-items: center; gap: 8px; list-style: none;
  }
  .think summary::-webkit-details-marker { display: none; }
  .think summary::before {
    content: '▸'; font-size: 11px; color: var(--muted); transition: transform .18s ease;
  }
  .think[open] summary::before { transform: rotate(90deg); }
  .think-spinner {
    width: 13px; height: 13px; border-radius: 50%; flex-shrink: 0;
    border: 2px solid rgba(155,123,255,.28); border-top-color: #c4b5fd; border-right-color: var(--accent);
    animation: strata-spin .75s linear infinite;
    display: none;
  }
  .think.active .think-spinner { display: inline-block; }
  .think-label { display: inline-block; }
  .think.active .think-label {
    background: linear-gradient(90deg, #a78bfa 0%, #e0e7ff 40%, #67e8f9 60%, #a78bfa 100%);
    background-size: 220% 100%;
    -webkit-background-clip: text; background-clip: text; color: transparent;
    animation: strata-shimmer 1.8s linear infinite;
  }
  .think-timer { margin-left: auto; font-size: 11px; font-weight: 500; color: var(--muted); font-variant-numeric: tabular-nums; }
  .think-body { margin-top: 6px; padding-top: 6px; border-top: 1px solid rgba(155,123,255,.16); }
  .typing-indicator {
    display: inline-flex; align-items: center; gap: 8px; color: var(--muted); font-size: 12.5px; padding: 2px 0;
  }
  .typing-dots { display: inline-flex; gap: 4px; align-items: center; }
  .typing-dots span {
    width: 6px; height: 6px; border-radius: 50%; background: var(--accent);
    animation: strata-bounce 1.2s infinite ease-in-out;
  }
  .typing-dots span:nth-child(2) { animation-delay: .18s; background: var(--accent2); }
  .typing-dots span:nth-child(3) { animation-delay: .36s; background: var(--ok); }
  @keyframes strata-spin { to { transform: rotate(360deg); } }
  @keyframes strata-shimmer { 0% { background-position: 100% 0; } 100% { background-position: -120% 0; } }
  @keyframes strata-bounce {
    0%, 80%, 100% { transform: scale(.65); opacity: .38; }
    40% { transform: scale(1.1); opacity: 1; }
  }
  @media (prefers-reduced-motion: reduce) {
    .think-spinner, .think.active .think-label, .typing-dots span { animation: none; }
    .think.active .think-label { color: #c4b5fd; background: none; }
  }
  .meta { margin-top: 8px; font-size: 11.5px; color: var(--muted); display: flex; gap: 12px; flex-wrap: wrap; }
  pre { background: var(--code-bg); padding: 10px 12px; border-radius: 9px; overflow-x: auto; border: 1px solid rgba(255,255,255,.08); margin: 8px 0; }
  code { font-family: ui-monospace, SFMono-Regular, Menlo, monospace; font-size: 12.5px; }
  .thumb { max-height: 90px; border-radius: 8px; border: 1px solid var(--border); margin-top: 6px; display: block; }
  .composer {
    display: flex; flex-direction: column; gap: 8px; padding: 10px 12px; border-radius: 14px;
    background: var(--panel); border: 1px solid var(--border);
  }
  .row { display: flex; gap: 8px; align-items: flex-end; }
  textarea {
    flex: 1; resize: none; min-height: 44px; max-height: 180px; background: rgba(0,0,0,.28); color: var(--text);
    border: 1px solid var(--border); border-radius: 10px; padding: 10px 12px; font: inherit; outline: none;
  }
  textarea:focus { border-color: var(--accent); }
  .img-bar { display: none; align-items: center; gap: 10px; font-size: 12px; color: var(--muted); }
  .img-bar.show { display: flex; }
  .chat-wrap { position: relative; flex: 1; min-height: 0; display: flex; flex-direction: column; }
  #chat { flex: 1; min-height: 0; }
  #jumpBottomBtn {
    position: absolute; right: 16px; bottom: 14px; z-index: 5; display: none;
    background: rgba(16, 22, 38, 0.92); color: var(--text);
    border: 1px solid rgba(106,166,255,.45); border-radius: 999px; padding: 5px 12px;
    font-size: 12px; font-weight: 600; box-shadow: 0 6px 18px rgba(0,0,0,.45);
    backdrop-filter: blur(10px);
  }
  #jumpBottomBtn.show { display: inline-flex; align-items: center; gap: 5px; }
</style>
</head>
<body>
<div class="app">
  <header>
    <div class="brand">
      <span id="statusDot" class="dot off"></span>
      <span>strata-lab</span>
      <span id="modelPill" class="pill">connecting…</span>
    </div>
    <div class="telemetry">
      <span id="vramPill" class="pill">VRAM —</span>
      <span id="ramPill" class="pill">RAM —</span>
      <span id="tempPill" class="pill">—°C</span>
    </div>
    <div class="controls">
      <label class="pill" style="cursor:pointer"><input id="thinkToggle" type="checkbox" checked /> Think</label>
      <select id="tempSel" title="Temperature">
        <option value="0.0">temp 0.0 (Code)</option>
        <option value="0.6">temp 0.6 (Balanced)</option>
        <option value="0.8" selected>temp 0.8 (Chat)</option>
      </select>
      <button id="clearBtn" type="button">Clear</button>
    </div>
  </header>

  <div class="chat-wrap">
    <main id="chat"></main>
    <button id="jumpBottomBtn" type="button" title="Jump to latest">↓ Latest</button>
  </div>

  <div class="composer">
    <div id="imgBar" class="img-bar">
      <img id="imgPreview" class="thumb" />
      <span id="imgName"></span>
      <button id="imgRemove" type="button">Remove</button>
    </div>
    <div class="row">
      <input id="fileInput" type="file" accept="image/png,image/jpeg,image/webp" hidden />
      <button id="attachBtn" type="button" title="Attach image (or paste with Ctrl+V)">📷</button>
      <textarea id="prompt" rows="2" placeholder="Message Qwen4 on Strata… (Enter to send, Shift+Enter for newline, Ctrl+V to paste image)"></textarea>
      <button id="sendBtn" class="primary" type="button">Send</button>
    </div>
  </div>
</div>

<script>
const chatEl = document.getElementById('chat');
const jumpBottomBtn = document.getElementById('jumpBottomBtn');
const promptEl = document.getElementById('prompt');
const sendBtn = document.getElementById('sendBtn');
const thinkEl = document.getElementById('thinkToggle');
const tempSel = document.getElementById('tempSel');
const fileInput = document.getElementById('fileInput');
const imgBar = document.getElementById('imgBar');
const imgPreview = document.getElementById('imgPreview');
const imgName = document.getElementById('imgName');
let activeModel = 'qwen4-35b-a3b';
let history = [];
let pendingImageDataUrl = null;
let abortCtrl = null;
let autoScroll = true;
let lastScrollTop = 0;

function isNearBottom() {
  return (chatEl.scrollHeight - chatEl.scrollTop - chatEl.clientHeight) < 24;
}
function updateJumpButton() {
  const canScroll = chatEl.scrollHeight > chatEl.clientHeight + 48;
  jumpBottomBtn.classList.toggle('show', canScroll && !autoScroll);
}
function scrollToBottomIfFollowing() {
  if (autoScroll) {
    chatEl.scrollTop = chatEl.scrollHeight;
    lastScrollTop = chatEl.scrollTop;
  }
  updateJumpButton();
}
chatEl.addEventListener('wheel', e => {
  if (e.deltaY < 0) {
    autoScroll = false;
    updateJumpButton();
  }
}, {passive: true});
chatEl.addEventListener('touchstart', () => {
  if (!isNearBottom()) {
    autoScroll = false;
    updateJumpButton();
  }
}, {passive: true});
chatEl.addEventListener('scroll', () => {
  const cur = chatEl.scrollTop;
  if (cur < lastScrollTop - 2) {
    autoScroll = false;
  } else if (isNearBottom()) {
    autoScroll = true;
  }
  lastScrollTop = cur;
  updateJumpButton();
}, {passive: true});
jumpBottomBtn.onclick = () => {
  autoScroll = true;
  chatEl.scrollTop = chatEl.scrollHeight;
  lastScrollTop = chatEl.scrollTop;
  updateJumpButton();
};

function escHtml(s) {
  return s.replace(/[&<>]/g, c => ({'&':'&amp;','<':'&lt;','>':'&gt;'}[c]));
}
function renderMarkdownLite(txt) {
  const parts = txt.split(/```(\w*)\n([\s\S]*?)```/g);
  let out = '';
  for (let i = 0; i < parts.length; i += 3) {
    out += escHtml(parts[i] || '').replace(/`([^`]+)`/g, '<code>$1</code>');
    if (i + 2 < parts.length) {
      out += `<pre><code>${escHtml(parts[i+2])}</code></pre>`;
    }
  }
  return out;
}

async function pollTelemetry() {
  try {
    const r = await fetch('/api/telemetry');
    const d = await r.json();
    const dot = document.getElementById('statusDot');
    dot.classList.toggle('off', !d.online);
    if (d.model) { activeModel = d.model; document.getElementById('modelPill').textContent = d.model; }
    else { document.getElementById('modelPill').textContent = d.online ? 'online' : 'offline'; }
    if (d.vram_total_gb) document.getElementById('vramPill').textContent = `VRAM ${d.vram_used_gb.toFixed(2)}/${d.vram_total_gb.toFixed(0)}G`;
    if (d.ram_total_gb) document.getElementById('ramPill').textContent = `RAM ${(d.ram_total_gb - d.ram_available_gb).toFixed(1)}/${d.ram_total_gb.toFixed(0)}G`;
    if (d.temp_c != null) document.getElementById('tempPill').textContent = `${d.temp_c}°C`;
  } catch {}
}
pollTelemetry();
setInterval(pollTelemetry, 3000);

function attachFile(file) {
  if (!file) return;
  const rd = new FileReader();
  rd.onload = () => {
    pendingImageDataUrl = rd.result;
    imgPreview.src = pendingImageDataUrl;
    imgName.textContent = `${file.name || 'pasted-image'} (${Math.round(file.size/1024)} KB)`;
    imgBar.classList.add('show');
  };
  rd.readAsDataURL(file);
}
document.getElementById('attachBtn').onclick = () => fileInput.click();
fileInput.onchange = e => attachFile(e.target.files[0]);
document.getElementById('imgRemove').onclick = () => { pendingImageDataUrl = null; fileInput.value = ''; imgBar.classList.remove('show'); };
promptEl.addEventListener('paste', e => {
  for (const it of (e.clipboardData?.items || [])) {
    if (it.type.startsWith('image/')) { attachFile(it.getAsFile()); e.preventDefault(); break; }
  }
});
document.getElementById('clearBtn').onclick = () => { history = []; chatEl.innerHTML = ''; autoScroll = true; updateJumpButton(); };

async function send() {
  if (abortCtrl) { abortCtrl.abort(); abortCtrl = null; sendBtn.textContent = 'Send'; return; }
  const text = promptEl.value.trim();
  if (!text && !pendingImageDataUrl) return;

  const userDiv = document.createElement('div');
  userDiv.className = 'msg user';
  userDiv.textContent = text;
  if (pendingImageDataUrl) {
    const im = document.createElement('img'); im.src = pendingImageDataUrl; im.className = 'thumb'; userDiv.appendChild(im);
  }
  chatEl.appendChild(userDiv);

  const contentPayload = pendingImageDataUrl
    ? [{type:'text', text: text || 'Describe this image.'}, {type:'image_url', image_url:{url: pendingImageDataUrl}}]
    : text;
  history.push({role:'user', content: contentPayload});
  promptEl.value = '';
  pendingImageDataUrl = null; fileInput.value = ''; imgBar.classList.remove('show');

  const botDiv = document.createElement('div');
  botDiv.className = 'msg assistant';
  const thinkBox = document.createElement('details');
  thinkBox.className = 'think'; thinkBox.style.display = 'none';
  thinkBox.innerHTML = '<summary><span class="think-spinner" aria-hidden="true"></span><span class="think-label">Thinking…</span><span class="think-timer"></span></summary><div class="think-body"></div>';
  const thinkLabel = thinkBox.querySelector('.think-label');
  const thinkTimer = thinkBox.querySelector('.think-timer');
  const thinkBody = thinkBox.querySelector('.think-body');
  const typingEl = document.createElement('div');
  typingEl.className = 'typing-indicator';
  typingEl.innerHTML = '<span class="typing-dots" aria-hidden="true"><span></span><span></span><span></span></span><span class="typing-text">Processing prompt…</span>';
  const typingText = typingEl.querySelector('.typing-text');
  const bodyEl = document.createElement('div');
  const metaEl = document.createElement('div');
  metaEl.className = 'meta';
  botDiv.append(thinkBox, typingEl, bodyEl, metaEl);
  chatEl.appendChild(botDiv);
  autoScroll = true;
  scrollToBottomIfFollowing();

  abortCtrl = new AbortController();
  sendBtn.textContent = 'Stop';
  let fullContent = '', fullThink = '', timings = null;
  let thinkStartMs = null, thinkDone = false;
  const t0 = performance.now();
  const statusInterval = setInterval(() => {
    const elapsed = ((performance.now() - t0) / 1000).toFixed(1);
    if (typingEl.style.display !== 'none') {
      typingText.textContent = `${thinkEl.checked ? 'Thinking…' : 'Generating…'} (${elapsed}s)`;
    }
    if (thinkStartMs !== null && !thinkDone) {
      const tSec = ((performance.now() - thinkStartMs) / 1000).toFixed(1);
      thinkTimer.textContent = `${tSec}s`;
    }
  }, 100);

  function finishThinking(stoppedEarly = false) {
    if (thinkDone) return;
    thinkDone = true;
    thinkBox.classList.remove('active');
    if (fullThink) {
      const tSec = thinkStartMs !== null ? ((performance.now() - thinkStartMs) / 1000).toFixed(1) : '0.0';
      thinkLabel.textContent = stoppedEarly ? 'Thinking (stopped)' : `Thought for ${tSec}s`;
      thinkTimer.textContent = '';
    }
  }

  try {
    const resp = await fetch('/api/v1/chat/completions', {
      method: 'POST',
      headers: {'Content-Type':'application/json'},
      signal: abortCtrl.signal,
      body: JSON.stringify({
        model: activeModel,
        messages: history,
        stream: true,
        temperature: parseFloat(tempSel.value),
        max_tokens: 4096,
        chat_template_kwargs: {enable_thinking: thinkEl.checked}
      })
    });
    if (!resp.ok) {
      throw new Error(`HTTP ${resp.status}: ${(await resp.text()).slice(0, 240)}`);
    }
    const reader = resp.body.getReader();
    const dec = new TextDecoder();
    let buf = '';
    while (true) {
      const {done, value} = await reader.read();
      if (done) break;
      buf += dec.decode(value, {stream: true});
      const lines = buf.split('\n');
      buf = lines.pop() || '';
      for (const raw of lines) {
        const line = raw.trim();
        if (!line.startsWith('data:')) continue;
        const payload = line.slice(5).trim();
        if (payload === '[DONE]') continue;
        try {
          const ev = JSON.parse(payload);
          if (ev.timings) timings = ev.timings;
          const delta = ev.choices?.[0]?.delta || {};
          if (delta.reasoning_content) {
            if (thinkStartMs === null) {
              thinkStartMs = performance.now();
              thinkBox.style.display = 'block';
              thinkBox.classList.add('active');
              typingEl.style.display = 'none';
            }
            fullThink += delta.reasoning_content;
            thinkBody.textContent = fullThink;
          }
          if (delta.content) {
            typingEl.style.display = 'none';
            if (fullThink && !thinkDone) finishThinking(false);
            fullContent += delta.content;
            bodyEl.innerHTML = renderMarkdownLite(fullContent);
          }
          scrollToBottomIfFollowing();
        } catch {}
      }
    }
    typingEl.style.display = 'none';
    if (fullThink && !thinkDone) finishThinking(false);
    history.push({role:'assistant', content: fullContent});
    const dt = ((performance.now() - t0)/1000).toFixed(2);
    if (timings) {
      const tg = (timings.predicted_per_second || 0).toFixed(1);
      const pp = (timings.prompt_per_second || 0).toFixed(0);
      const cn = timings.cache_n || 0;
      metaEl.textContent = `Decode: ${tg} tok/s · Prefill: ${pp} tok/s · CacheHit: ${cn} · ${dt}s`;
    } else {
      metaEl.textContent = `Done in ${dt}s`;
    }
  } catch (err) {
    typingEl.style.display = 'none';
    if (fullThink && !thinkDone) finishThinking(err.name === 'AbortError');
    if (err.name !== 'AbortError') {
      history.pop();
      bodyEl.textContent += `\n[Error: ${err.message}]`;
    }
  } finally {
    clearInterval(statusInterval);
    typingEl.style.display = 'none';
    if (fullThink && !thinkDone) finishThinking(false);
    abortCtrl = null;
    sendBtn.textContent = 'Send';
    pollTelemetry();
  }
}

sendBtn.onclick = send;
promptEl.addEventListener('keydown', e => {
  if (e.key === 'Enter' && !e.shiftKey) { e.preventDefault(); send(); }
});
</script>
</body>
</html>
"""


def probe_strata_model(api_host: str, api_port: int) -> Optional[str]:
    try:
        opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
        with opener.open(f"http://{api_host}:{api_port}/v1/models", timeout=1.2) as r:
            data = json.loads(r.read().decode("utf-8")).get("data") or []
            if data:
                return str(data[0].get("id") or "qwen4-35b-a3b")
    except Exception:
        pass
    return None


def make_handler(api_host: str, api_port: int):
    class Handler(BaseHTTPRequestHandler):
        def log_message(self, fmt: str, *args: Any) -> None:
            return

        def do_GET(self) -> None:
            if self.path in ("/", "/index.html"):
                body = HTML_PAGE.encode("utf-8")
                self.send_response(200)
                self.send_header("Content-Type", "text/html; charset=utf-8")
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)
                return

            if self.path == "/api/telemetry":
                gpu = detect_gpu()
                mem = detect_memory()
                model = probe_strata_model(api_host, api_port)
                payload = json.dumps(
                    {
                        "online": model is not None,
                        "model": model,
                        "gpu_name": gpu.name,
                        "vram_used_gb": gpu.vram_used_gb,
                        "vram_total_gb": gpu.vram_total_gb,
                        "temp_c": gpu.temp_c,
                        "ram_total_gb": mem.ram_total_gb,
                        "ram_available_gb": mem.ram_available_gb,
                    }
                ).encode("utf-8")
                self.send_response(200)
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(payload)))
                self.end_headers()
                self.wfile.write(payload)
                return

            self.send_error(404)

        def do_POST(self) -> None:
            if not self.path.startswith("/api/v1/"):
                self.send_error(404)
                return
            length = int(self.headers.get("Content-Length") or "0")
            body = self.rfile.read(length) if length > 0 else b""
            target_path = self.path[4:]  # strip /api -> /v1/...
            conn = http.client.HTTPConnection(api_host, api_port, timeout=600)
            try:
                conn.request("POST", target_path, body=body, headers={"Content-Type": "application/json"})
                resp = conn.getresponse()
                self.send_response(resp.status)
                ct = resp.getheader("Content-Type", "text/event-stream")
                self.send_header("Content-Type", ct)
                self.send_header("Cache-Control", "no-cache")
                self.send_header("Connection", "close")
                self.end_headers()
                while True:
                    chunk = resp.read1(512)
                    if not chunk:
                        break
                    self.wfile.write(chunk)
                    self.wfile.flush()
            except Exception as exc:
                err = json.dumps({"error": str(exc)}).encode("utf-8")
                try:
                    self.send_response(502)
                    self.send_header("Content-Type", "application/json")
                    self.send_header("Content-Length", str(len(err)))
                    self.end_headers()
                    self.wfile.write(err)
                except Exception:
                    pass
            finally:
                conn.close()

    return Handler


def main() -> int:
    ap = argparse.ArgumentParser(description="Zero-dependency Dark-Glass Web Chat UI for JetBrains Strata")
    ap.add_argument("--api-host", default="127.0.0.1")
    ap.add_argument("--api-port", type=int, default=DEFAULT_PORT)
    ap.add_argument("--web-host", default="127.0.0.1")
    ap.add_argument("--web-port", type=int, default=DEFAULT_PORT + 1)
    ap.add_argument("--quant", default="")
    ap.add_argument("--ctx", type=int, default=0)
    ap.add_argument("--vision", choices=("on", "off"), default="on")
    ap.add_argument("--ensure-server", action="store_true", help="Auto-start Strata if not already running")
    ap.add_argument("--open-browser", action="store_true", help="Open Web UI in default browser")
    args = ap.parse_args()

    proc: Optional[subprocess.Popen[Any]] = None
    if args.ensure_server and probe_strata_model(args.api_host, args.api_port) is None:
        cmd = [
            sys.executable,
            str(SCRIPT_DIR / "run_strata_safe.py"),
            "--host", args.api_host,
            "--port", str(args.api_port),
            "--strict-port",
            "--vision", args.vision,
        ]
        if args.quant:
            cmd.extend(["--quant", args.quant])
        if args.ctx > 0:
            cmd.extend(["--ctx", str(args.ctx)])
        print(f"[INFO] Starting Strata backend on {args.api_host}:{args.api_port} (~35s warmup)...", flush=True)
        proc = subprocess.Popen(cmd, cwd=str(REPO_ROOT))
        for _ in range(180):
            if proc.poll() is not None:
                print(f"[ERROR] Strata exited early with code {proc.returncode}", file=sys.stderr)
                return 1
            if probe_strata_model(args.api_host, args.api_port) is not None:
                break
            time.sleep(1)

    web_port = args.web_port if is_port_free(args.web_port, args.web_host) else find_free_port(args.web_port + 1, args.web_host)
    server = ThreadingHTTPServer((args.web_host, web_port), make_handler(args.api_host, args.api_port))
    url = f"http://{args.web_host}:{web_port}"
    print(f"[OK] strata-lab Web Chat UI ready at {url} (proxying Strata at http://{args.api_host}:{args.api_port}/v1)", flush=True)

    if args.open_browser:
        threading.Timer(0.5, lambda: webbrowser.open(url)).start()

    def _shutdown(*_a: Any) -> None:
        threading.Thread(target=server.shutdown, daemon=True).start()

    signal.signal(signal.SIGINT, _shutdown)
    signal.signal(signal.SIGTERM, _shutdown)
    try:
        server.serve_forever()
    finally:
        server.server_close()
        if proc is not None:
            proc.terminate()
            try:
                proc.wait(timeout=15)
            except subprocess.TimeoutExpired:
                proc.kill()
    return 0


if __name__ == "__main__":
    sys.exit(main())
