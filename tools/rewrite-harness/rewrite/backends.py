"""Completion backends. Each turns (system, user) into text, with tools off."""

from __future__ import annotations

import json
import os
import shutil
import subprocess
import time
import urllib.error
import urllib.parse
import urllib.request
from dataclasses import dataclass, field
from pathlib import Path
from typing import Callable

from .config import BackendConfig


@dataclass
class Completion:
    text: str = ""
    model: str = ""
    tokens_in: int = 0
    tokens_out: int = 0
    seconds: float = 0.0
    error: str | None = None
    tools: int = 0  # tool calls the model made; a completion is supposed to make none

    @property
    def ok(self) -> bool:
        return self.error is None and bool(self.text.strip())


# Tools of a coding agent that must be switched off for a pure completion. opencode 1.19.3
# offers this set for a model; the live list is fetched from the server when it answers.
TOOL_NAMES = ("bash", "read", "glob", "grep", "edit", "write", "patch", "list", "task", "webfetch",
              "websearch", "todowrite", "todoread", "skill", "question", "invalid")


def _http(method: str, url: str, body=None, timeout: float = 300, headers=None) -> dict:
    data = json.dumps(body).encode("utf-8") if body is not None else None
    req = urllib.request.Request(url, data=data, method=method, headers={
        "Content-Type": "application/json", **(headers or {})})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        raw = r.read()
    return json.loads(raw) if raw else {}


class OpenCodeServeBackend:
    """`opencode serve` as a plain completion endpoint (tools disabled)."""

    name = "opencode"

    def __init__(self, model: str | None = None, provider: str | None = None,
                 base_url: str = "http://127.0.0.1:4196", variant: str | None = None,
                 timeout: int = 300, autostart: bool = True, opencode_bin: str | None = None,
                 agent: str | None = None, lean: bool = False):
        self.base_url = base_url.rstrip("/")
        self.model = model
        self.provider = provider
        self.variant = variant
        self.timeout = timeout
        self.autostart = autostart
        self.bin = opencode_bin
        self.lean = lean
        self.agent = agent or ("rw" if lean else None)

    LEAN_AGENT_PROMPT = ("You are a deterministic text transformation tool. Do exactly what the user "
                         "message says. Output only the requested content, nothing else.")

    def _lean_config(self) -> Path:
        """A config that turns the coding agent into a bare completion endpoint:
        every MCP server from the user's config disabled, one agent with a
        one-line prompt and no tools. Measured: ~13.3k -> ~8.2k input tokens of
        fixed overhead per call (the rest is opencode's own base prompt)."""
        import json
        mcp: dict = {}
        try:
            user_cfg = json.loads((Path.home() / ".config" / "opencode" / "opencode.json").read_text("utf-8"))
            mcp = {k: {"enabled": False} for k in (user_cfg.get("mcp") or {})}
        except Exception:
            pass
        cfg = {"$schema": "https://opencode.ai/config.json", "mcp": mcp,
               "agent": {"rw": {"prompt": self.LEAN_AGENT_PROMPT,
                                # An empty `tools` object means "no restriction" to opencode, not
                                # "no tools": every tool has to be switched off by name.
                                "tools": {name: False for name in TOOL_NAMES},
                                "description": "rewrite-harness completion lane"}}}
        p = Path.home() / ".cache" / "rewrite-harness" / "opencode-lean.json"
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(json.dumps(cfg, indent=1), encoding="utf-8")
        return p

    def tool_mask(self) -> dict:
        """{tool: False} for every tool the server would offer this model. `tools: {}` in the
        request leaves them all enabled; an agent that is handed a big porting task WILL reach
        for bash and write (measured: 35 tool calls in one session)."""
        key = (self.provider, self.model)
        cached = _TOOL_MASKS.get(key)
        if cached is not None:
            return cached
        mask = {name: False for name in TOOL_NAMES}
        try:
            q = urllib.parse.urlencode({"provider": self.provider or "", "model": self.model or ""})
            listed = _http("GET", f"{self.base_url}/experimental/tool?{q}", timeout=20)
            for t in listed if isinstance(listed, list) else []:
                if isinstance(t, dict) and t.get("id"):
                    mask[t["id"]] = False
        except Exception:
            pass  # the static list stands when the endpoint is unavailable
        _TOOL_MASKS[key] = mask
        return mask

    def healthy(self) -> bool:
        try:
            _http("GET", f"{self.base_url}/global/health", timeout=5)
            return True
        except Exception:
            return False

    def ensure_server(self) -> None:
        if self.healthy():
            return
        if not self.autostart:
            raise RuntimeError(f"opencode serve is not healthy at {self.base_url}")
        binary = self.bin or shutil.which("opencode") or str(Path.home() / ".opencode" / "bin" / "opencode")
        port = urllib.parse.urlparse(self.base_url).port or 4096
        env = dict(os.environ)
        if self.lean:
            env["OPENCODE_CONFIG"] = str(self._lean_config())
        subprocess.Popen([binary, "serve", "--port", str(port), "--hostname", "127.0.0.1"],
                         stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                         stderr=subprocess.DEVNULL, start_new_session=True, env=env)
        deadline = time.time() + 60
        while time.time() < deadline:
            if self.healthy():
                return
            time.sleep(1)
        raise RuntimeError(f"opencode serve did not come up on {self.base_url}")

    def complete(self, system: str, user: str) -> Completion:
        t0 = time.time()
        try:
            self.ensure_server()
            s = _http("POST", f"{self.base_url}/session", {"title": "rewrite-harness"}, timeout=30)
            sid = s.get("id") or (s.get("data") or {}).get("id")
            if not sid:
                return Completion(error=f"no session id in {json.dumps(s)[:200]}",
                                  seconds=time.time() - t0)
            # Tools off: an empty object does NOT disable them (opencode reads `{}` as "no
            # restriction"); every tool the server offers is switched off by name instead.
            body: dict = {"tools": self.tool_mask(), "parts": [{"type": "text", "text": user}]}
            if system:
                body["system"] = system
            if self.provider or self.model:
                body["model"] = {"providerID": self.provider or "", "modelID": self.model or ""}
            if self.variant:
                body["variant"] = self.variant
            if self.agent:
                body["agent"] = self.agent
            try:
                r = _http("POST", f"{self.base_url}/session/{sid}/message", body, timeout=self.timeout)
            finally:
                try:
                    _http("DELETE", f"{self.base_url}/session/{sid}", timeout=15)
                except Exception:
                    pass
        except urllib.error.HTTPError as e:
            detail = e.read()[:600].decode("utf-8", "replace")
            return Completion(error=f"HTTP {e.code}: {detail}", seconds=time.time() - t0)
        except Exception as e:
            return Completion(error=f"{type(e).__name__}: {e}", seconds=time.time() - t0)

        info = r.get("info") or {}
        parts = r.get("parts") or []
        texts = [p.get("text", "") for p in parts if p.get("type") == "text"]
        text = texts[-1] if texts else ""
        tools_used = sum(1 for p in parts if p.get("type") == "tool")
        toks = info.get("tokens") or {}
        cache = toks.get("cache") or {}
        comp = Completion(
            text=text,
            model=f"{info.get('providerID', '?')}/{info.get('modelID', '?')}",
            tokens_in=int(toks.get("input") or 0) + int(cache.get("read") or 0),
            tokens_out=int(toks.get("output") or 0) + int(toks.get("reasoning") or 0),
            seconds=time.time() - t0,
            tools=tools_used,
        )
        if info.get("error"):
            comp.error = json.dumps(info["error"])[:600]
        if tools_used and comp.error is None:
            # Fail closed: a reply produced with tools is not the pure completion this
            # harness measures, and the tools may already have touched the filesystem.
            comp.error = f"the model made {tools_used} tool call(s) although tools are off"
        return comp


_TOOL_MASKS: dict = {}


class CopilotCliBackend:
    """GitHub Copilot CLI as a plain completion endpoint (tools never approved).

    Flags verified against `copilot --help` (GitHub Copilot CLI 1.0.121):
        -s, --silent               output only the agent response
        --no-ask-user              disable the ask_user tool
        --model <model>
        --reasoning-effort <level> none | minimal | low | medium | high | xhigh | max
                                   (supported levels depend on the model)
    The prompt goes in on stdin, which GitHub documents for programmatic use.
    In the CLI's own words, "non-interactive mode cannot ask, so it denies tool
    requests that no allow rule approves": with no --allow-* flag a tool call is
    denied and the run degrades to a completion. The call itself is unexecuted
    here (no Copilot login on this host): run `rw probe` once before trusting it."""

    name = "copilot"

    def __init__(self, model: str | None = None, timeout: int = 600, extra_args: list[str] | None = None,
                 binary: str | None = None, cwd: str | None = None, variant: str | None = None):
        self.model = model
        self.timeout = timeout
        self.extra_args = list(extra_args or [])
        self.binary = binary or "copilot"
        self.cwd = cwd
        self.variant = variant

    def complete(self, system: str, user: str) -> Completion:
        t0 = time.time()
        prompt = (system + "\n\n" if system else "") + user
        cmd = [self.binary, "-s", "--no-ask-user", *(["--model", self.model] if self.model else []),
               *(["--reasoning-effort", self.variant] if self.variant else []), *self.extra_args]
        try:
            proc = subprocess.run(cmd, input=prompt, capture_output=True, text=True,
                                  timeout=self.timeout, cwd=self.cwd)
        except FileNotFoundError as e:
            return Completion(error=f"copilot binary not found: {e}", seconds=time.time() - t0)
        except subprocess.TimeoutExpired:
            return Completion(error=f"copilot timed out after {self.timeout}s", seconds=time.time() - t0)
        text = proc.stdout.strip()
        if proc.returncode != 0 and not text:
            return Completion(error=f"copilot exit {proc.returncode}: {proc.stderr.strip()[-400:]}",
                              seconds=time.time() - t0)
        return Completion(text=text, model=self.model or "copilot-default", seconds=time.time() - t0)


class OpenAICompatBackend:
    """Any OpenAI-compatible /chat/completions endpoint."""

    name = "openai"

    def __init__(self, model: str, base_url: str, api_key_env: str, temperature: float | None = None,
                 timeout: int = 300, max_tokens: int | None = None):
        self.model = model
        self.base_url = base_url.rstrip("/")
        self.api_key_env = api_key_env
        self.temperature = temperature
        self.timeout = timeout
        self.max_tokens = max_tokens

    def complete(self, system: str, user: str) -> Completion:
        t0 = time.time()
        key = os.environ.get(self.api_key_env)
        if not key:
            return Completion(error=f"env var {self.api_key_env} is not set", seconds=time.time() - t0)
        messages = ([{"role": "system", "content": system}] if system else []) + [
            {"role": "user", "content": user}]
        body: dict = {"model": self.model, "messages": messages}
        if self.temperature is not None:
            body["temperature"] = self.temperature
        if self.max_tokens:
            body["max_tokens"] = self.max_tokens
        try:
            r = _http("POST", f"{self.base_url}/chat/completions", body, timeout=self.timeout,
                      headers={"Authorization": f"Bearer {key}"})
        except urllib.error.HTTPError as e:
            detail = e.read()[:600].decode("utf-8", "replace")
            return Completion(error=f"HTTP {e.code}: {detail}", seconds=time.time() - t0)
        except Exception as e:
            return Completion(error=f"{type(e).__name__}: {e}", seconds=time.time() - t0)
        try:
            text = r["choices"][0]["message"]["content"] or ""
        except (KeyError, IndexError, TypeError) as e:
            return Completion(error=f"unexpected response shape: {e}: {json.dumps(r)[:300]}",
                              seconds=time.time() - t0)
        usage = r.get("usage") or {}
        return Completion(text=text, model=self.model, tokens_in=int(usage.get("prompt_tokens") or 0),
                          tokens_out=int(usage.get("completion_tokens") or 0),
                          seconds=time.time() - t0)


class MockBackend:
    """Scripted replies for tests. Repeats the last reply when exhausted."""

    name = "mock"

    def __init__(self, replies: list[str] | None = None, fn: Callable[[str, str], str] | None = None,
                 model: str = "mock"):
        self.replies = list(replies or [])
        self.fn = fn
        self.model = model
        self.calls: list[tuple[str, str]] = []

    def complete(self, system: str, user: str) -> Completion:
        self.calls.append((system, user))
        if self.fn:
            text = self.fn(system, user)
        elif self.replies:
            text = self.replies.pop(0) if len(self.replies) > 1 else self.replies[0]
        else:
            text = ""
        return Completion(text=text, model=self.model, tokens_in=len(system) + len(user), tokens_out=len(text))


def make_backend(cfg: BackendConfig, cwd: str | None = None):
    if cfg.name == "opencode":
        return OpenCodeServeBackend(model=cfg.model, provider=cfg.provider, base_url=cfg.base_url or "",
                                    variant=cfg.variant, timeout=cfg.timeout, autostart=cfg.autostart,
                                    opencode_bin=cfg.opencode_bin, agent=cfg.agent, lean=cfg.lean)
    if cfg.name == "copilot":
        return CopilotCliBackend(model=cfg.model, timeout=cfg.timeout, extra_args=cfg.extra_args,
                                 binary=cfg.binary, cwd=cwd, variant=cfg.variant)
    if cfg.name == "openai":
        if not (cfg.model and cfg.base_url and cfg.api_key_env):
            raise SystemExit("openai backend needs model, base_url and api_key_env")
        return OpenAICompatBackend(model=cfg.model, base_url=cfg.base_url, api_key_env=cfg.api_key_env,
                                   temperature=cfg.temperature, timeout=cfg.timeout)
    if cfg.name == "mock":
        return MockBackend()
    raise SystemExit(f"unknown backend '{cfg.name}'")
