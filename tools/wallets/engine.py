"""One exploration engine; a card and a tap per wallet.

The engine is what ``tools/crawl_legacy.py`` does on the Specter-DIY simulator, without the
simulator and without Specter in it: it walks a device by sessions, takes at each screen the
first action not yet taken there (the unseen first, the error paths before the ordinary, the
Back-like after, the terminal last, and what the device must never be asked for never), walks
back when a screen has nothing left, and ends the session when the device resets or dies. What
it learns is a graph: a node per state it could tell apart, an edge per (state, action).

Three things are the wallet's, in its **card**: how an observation is told from another
(``key``), what a user can do on it and in what order the engine tries it (``candidates``),
what is an error path, what is Back, and which records of the catalogue an observation shows
(``recognizes``). Three things are the executor's, in its **tap**: booting into a named setup,
playing an action, saying whether the device is still there.

Everything is deterministic: no clock, no randomness except the seeded walks.

Vocabulary of an action (one for the three wallets; a card maps it to its console or its story
format): ``click`` (a control by its label), ``tap`` (x, y on the panel), ``button`` (a physical
button or a joystick direction, by name), ``key`` (a key of an on-screen keyboard), ``pin``,
``text``, ``mnemonic``, ``digits``, ``host`` (a request of a host), ``scan`` (a frame the camera
read), ``tick`` (time passing).
"""
from __future__ import annotations

import json
import random
from collections import deque
from dataclasses import dataclass, field


@dataclass(frozen=True)
class Action:
    do: str
    value: str | None = None
    label: str | None = None
    args: tuple = ()

    def key(self) -> str:
        return json.dumps([self.do, self.label, self.value, list(self.args)], ensure_ascii=False, sort_keys=True)

    def cmd(self) -> dict:
        """The console line of the loopback (``{"cmd": …}``)."""
        if self.do == "click":
            return {"cmd": "click", "text": self.label}
        if self.do == "tap":
            return {"cmd": "tap", "x": self.args[0], "y": self.args[1]}
        if self.do == "host":
            return {"cmd": "host", "request": self.value, "confirm": self.label or "Confirm"}
        if self.do == "scan":
            return {"cmd": "qr", "frame": self.value}
        if self.label is not None and self.do in ("click", "button", "key"):
            return {"cmd": self.do, "value": self.label}
        return {"cmd": self.do, "value": self.value}

    def step(self) -> dict:
        """A step of a story, as the stories of ``spec/stories`` write one."""
        out = {"action": self.do}
        if self.label is not None:
            out["label"] = self.label
        if self.value is not None:
            out["value"] = self.value
        if self.args:
            out["args"] = list(self.args)
        return out

    @classmethod
    def from_step(cls, step: dict) -> "Action":
        return cls(step.get("do") or step.get("action") or "click", step.get("value"), step.get("label"), tuple(step.get("args", ())))

    def __str__(self) -> str:
        return self.label if self.label is not None else f"{self.do}:{self.value}"


class TapError(Exception):
    """The executor refused an action or did not answer; ``fatal`` ends the session."""


@dataclass
class Obs:
    """What the device shows, as every executor says it (a projection of the screen event)."""

    raw: dict = field(default_factory=dict)
    screen: str | None = None
    title: str | None = None
    note: str | None = None
    message: str | None = None
    buttons: list = field(default_factory=list)   # [{"text", "key", "ina", "enabled", ...}]
    labels: list = field(default_factory=list)
    popup: bool = False
    error: bool | None = None

    @classmethod
    def from_event(cls, ev: dict) -> "Obs":
        buttons = [{"text": b} if isinstance(b, str) else dict(b) for b in (ev.get("buttons") or [])]
        return cls(raw=ev, screen=ev.get("screen"), title=ev.get("title"), note=ev.get("note"), message=ev.get("message"),
                   buttons=buttons, labels=list(ev.get("labels") or []), popup=bool(ev.get("popup")), error=ev.get("error"))

    def controls(self) -> list[str]:
        """The labels a user can act on: the buttons that are not key glyphs nor inactive."""
        out = []
        for b in self.buttons:
            if b.get("key") or b.get("ina"):
                continue
            t = b.get("text")
            if isinstance(t, str) and t and t not in out:
                out.append(t)
        return out

    def same(self, other: "Obs") -> bool:
        return (self.screen, self.title, self.note, self.message, self.controls(), self.popup) == \
            (other.screen, other.title, other.note, other.message, other.controls(), other.popup)

    def show(self) -> str:
        return f"{self.screen}{' +popup' if self.popup else ''} {str(self.title)[:40]!r}"


class Tap:
    """An executor: the device under test, behind three calls."""

    wallet: str = "?"

    def reset(self, setup: str | None = None) -> Obs:
        raise NotImplementedError

    def act(self, action: Action) -> Obs:
        raise NotImplementedError

    def observe(self) -> Obs | None:
        """What the device shows now, or None when the executor cannot say without acting."""
        return None

    @property
    def alive(self) -> bool:
        return True

    def close(self) -> None:
        pass


class Card:
    """What is the wallet's: the state identity, the candidates, the classes of the catalogue."""

    wallet: str = "?"
    setups: dict[str, list[Action]] = {}
    never: tuple = ()          # labels the engine must not press (a reboot, a wipe)
    back_words: tuple = ("back", "cancel", "close", "exit", "no")
    terminal_words: tuple = ("reboot", "shutdown", "power off", "restart", "wipe", "reset")
    error_words: tuple = ("error", "invalid", "failed", "wrong", "not found", "warning", "are you sure")
    test_phrase = "abandon abandon abandon abandon abandon abandon abandon abandon abandon abandon abandon about"
    wrong_pin = "9999"
    pin = "1234"

    def __init__(self, catalogue: dict | None = None):
        self.cat = catalogue
        self._views_by_name = {v["id"].split(":", 1)[1]: v["id"] for v in (catalogue or {}).get("views", [])}
        self._controls = {c["id"]: c for c in (catalogue or {}).get("controls", [])}
        self._edges = {}
        for tr in (catalogue or {}).get("transitions", []):
            if tr.get("action", "").startswith("ctl:"):
                self._edges.setdefault(tr["action"], []).append(tr["to"])

    # ---------------------------------------------------------------- the state identity
    def key(self, obs: Obs) -> str:
        return json.dumps([obs.screen, obs.popup, obs.title, obs.note, obs.message, obs.controls()], ensure_ascii=False)

    def is_reset(self, obs: Obs) -> bool:
        return False

    def is_error_path(self, obs: Obs) -> bool:
        text = " ".join(str(x or "").lower() for x in (obs.title, obs.note, obs.message, obs.screen))
        return any(w in text for w in self.error_words)

    def is_back(self, action: Action, obs: Obs) -> bool:
        return action.do == "click" and action.label is not None and norm_label(action.label) in self.back_words

    def is_key(self, button: dict) -> bool:
        return bool(button.get("key"))

    def is_terminal(self, action: Action) -> bool:
        return action.do == "click" and action.label is not None and \
            any(w in action.label.lower() for w in self.terminal_words)

    def recognizes(self, obs: Obs) -> list[str]:
        """The views of the catalogue this observation shows: by the name of its screen, or by
        its controls when the executor names screens its own way."""
        out = []
        if obs.screen and obs.screen in self._views_by_name:
            out.append(self._views_by_name[obs.screen])
        if not out and self.cat:
            have = set(obs.controls())
            for v in self.cat.get("views", []):
                labels = {self._controls[c]["label"] for c in v.get("controls", []) if c in self._controls}
                if len(labels) >= 2 and labels <= have:
                    out.append(v["id"])
        return out

    # ---------------------------------------------------------------- the candidates
    def candidates(self, obs: Obs) -> list[tuple[int, Action]]:
        """(class, action) for everything a user can do here, the engine trying the lowest class first.

        0: leads, by the catalogue, to a view not seen yet;  1: an error path (a wrong PIN, an empty
        answer);  2: an ordinary control;  3: Back-like;  4: terminal (a reboot, a shutdown).
        """
        out: list[tuple[int, Action]] = []
        for label in obs.controls():
            a = Action("click", label=label)
            if any(n.lower() == label.strip().lower() for n in self.never):
                continue
            if self.is_terminal(a):
                cls = 4
            elif self.is_back(a, obs):
                cls = 3
            else:
                cls = 2
            out.append((cls, a))
        return out

    def unseen_through(self, obs: Obs, action: Action, seen_views: set[str]) -> bool:
        """Whether the catalogue says this action opens a view the graph does not have yet."""
        if not self.cat or action.label is None:
            return False
        views = set(self.recognizes(obs))
        for v in self.cat["views"]:
            if v["id"] not in views:
                continue
            for cid in v.get("controls", []):
                ctl = self._controls.get(cid)
                if ctl and ctl["label"] == action.label:
                    if any(to.startswith("view:") and to not in seen_views for to in self._edges.get(cid, [])):
                        return True
        return False


# --------------------------------------------------------------------------- the graph
@dataclass
class Edge:
    frm: str
    action: Action
    to: str | None
    obs: Obs | None
    error: str | None = None
    session: int = 0

    def key(self) -> str:
        return edge_key(self.frm, self.action)


def norm_label(label: str | None) -> str:
    """A label as it is compared: lower case, without the arrow a menu puts before Back."""
    s = (label or "").strip().lower()
    while s[:1] in ("<", "«", "‹"):
        s = s[1:].strip()
    return s


def edge_key(frm: str, action: Action) -> str:
    return frm + " " + action.key()


@dataclass
class Node:
    key: str
    obs: Obs
    views: list[str] = field(default_factory=list)
    order: int = 0
    session: int = 0


@dataclass
class Graph:
    wallet: str
    setup: str | None = None
    nodes: dict[str, Node] = field(default_factory=dict)
    edges: dict[str, Edge] = field(default_factory=dict)
    sessions: int = 0
    steps: int = 0
    resets: int = 0
    errors: int = 0
    refused: int = 0
    never: list = field(default_factory=list)

    def remember(self, obs: Obs, card: Card, session: int) -> str:
        k = card.key(obs)
        if k not in self.nodes:
            self.nodes[k] = Node(k, obs, card.recognizes(obs), len(self.nodes), session)
        return k

    def out_edges(self, key: str) -> list[Edge]:
        return [e for e in self.edges.values() if e.frm == key]

    def seen_views(self) -> set[str]:
        return {v for n in self.nodes.values() for v in n.views}

    def summary(self) -> dict:
        return {"wallet": self.wallet, "setup": self.setup, "sessions": self.sessions, "steps": self.steps,
                "nodes": len(self.nodes), "edges": len(self.edges), "edges_to_new": sum(1 for e in self.edges.values() if e.to),
                "dead_ends": sum(1 for e in self.edges.values() if e.to is None), "errors": self.errors,
                "resets": self.resets, "refused": self.refused, "catalogue_views_seen": len(self.seen_views())}


# --------------------------------------------------------------------------- budgets and journeys
@dataclass
class Budget:
    steps: int = 400
    depth: int = 30
    sessions: int = 4
    seconds: float | None = None


@dataclass
class Journey:
    """A reproducible path: a setup, its actions, and what the device shows at each step."""

    setup: str | None
    actions: list[Action]
    obs: list[Obs]
    reaches: str | None = None    # the key of the node it ends on
    kind: str = "shortest"        # shortest | edge | walk | shrunk

    def __len__(self) -> int:
        return len(self.actions)

    def steps(self) -> list[dict]:
        return [{"action": a.step(), "screen": o.screen, "title": o.title, "buttons": o.controls()} for a, o in zip(self.actions, self.obs)]

    def show(self) -> str:
        return " > ".join(str(a) for a in self.actions)


class Explorer:
    def __init__(self, tap: Tap, card: Card, budget: Budget | None = None):
        self.tap, self.card, self.budget = tap, card, budget or Budget()
        self.graphs: dict[str | None, Graph] = {}

    # ------------------------------------------------------------------ crawling
    def explore(self, setup: str | None = None) -> Graph:
        g = Graph(self.card.wallet, setup)
        budget = Budget(**{**self.budget.__dict__})
        for session in range(budget.sessions):
            if budget.steps <= 0:
                break
            try:
                obs = self.tap.reset(setup)
            except TapError as e:
                g.errors += 1
                break
            g.sessions += 1
            # what the boot showed, the setup's resting screen last: to land there again is to
            # come back (the session goes on); to land on a screen before it is a lock or a wipe
            shown = list(getattr(self.tap, "boot_observations", []) or [obs])
            boot_keys = {self.card.key(o) for o in shown[:-1]}
            resting = self.card.key(obs)
            g.remember(obs, self.card, session)
            cur = resting
            depth = 0
            while depth < budget.depth and budget.steps > 0 and self.tap.alive:
                node = g.nodes[cur]
                action = self._next(g, node)
                if action is None:
                    # nothing left here: go, through edges the graph already knows, to the nearest
                    # screen that still has something to try (the frontier), as a user would walk
                    path = self._path_to_frontier(g, cur)
                    if path is None:
                        break
                    moved = True
                    for e in path:
                        budget.steps -= 1
                        g.steps += 1
                        try:
                            again = self.tap.act(e.action)
                        except TapError:
                            moved = False
                            break
                        if self.card.key(again) != e.to:
                            moved = False      # the walk did not lead where it did before
                            break
                    if not moved:
                        break
                    cur = path[-1].to
                    depth += len(path)
                    continue
                budget.steps -= 1
                g.steps += 1
                edge = Edge(cur, action, None, None, session=session)
                try:
                    new = self.tap.act(action)
                except TapError as e:
                    edge.error = str(e)[:200]
                    g.errors += 1
                    g.edges[edge.key()] = edge
                    if not self.tap.alive:
                        break
                    g.refused += 1
                    again = self.tap.observe()
                    if again is None or self.card.key(again) != cur:
                        break
                    continue      # refused and still there: the next candidate of this screen
                g.edges[edge.key()] = edge
                nk = g.remember(new, self.card, session)
                edge.to, edge.obs = nk, new
                if nk in boot_keys and nk != cur:
                    g.resets += 1
                    break     # the device was locked, reset or wiped: nothing of this session is left
                cur, depth = nk, depth + 1
        self.graphs[setup] = g
        return g

    def graph_key(self, obs: Obs, card: Card | None = None) -> str:
        return (card or self.card).key(obs)

    def _fresh(self, g: Graph, node: Node) -> bool:
        return self._next(g, node) is not None

    def _path_to_frontier(self, g: Graph, cur: str, max_len: int = 40) -> list[Edge] | None:
        """The shortest walk of known edges from ``cur`` to a screen with an action not yet taken."""
        parent: dict[str, tuple[str, Edge] | None] = {cur: None}
        queue = deque([cur])
        found = None
        while queue:
            k = queue.popleft()
            depth = 0
            probe = k
            while parent[probe] is not None:
                probe, _ = parent[probe]
                depth += 1
            if depth >= max_len:
                continue
            if k != cur and self._fresh(g, g.nodes[k]):
                found = k
                break
            for e in g.out_edges(k):
                if e.to is not None and e.to not in parent:
                    parent[e.to] = (k, e)
                    queue.append(e.to)
        if found is None:
            return None
        path = []
        k = found
        while parent[k] is not None:
            prev, e = parent[k]
            path.append(e)
            k = prev
        return list(reversed(path))

    def _next(self, g: Graph, node: Node) -> Action | None:
        """The first action not yet taken on this screen, by class; none when the screen is done."""
        seen_views = g.seen_views()
        ranked = []
        for order, (cls, action) in enumerate(self.card.candidates(node.obs)):
            if edge_key(node.key, action) in g.edges:
                continue
            if cls == 2 and self.card.unseen_through(node.obs, action, seen_views):
                cls = 0
            ranked.append((cls, len(ranked), action))
        if not ranked:
            return None
        ranked.sort(key=lambda t: (t[0], t[1]))
        return ranked[0][2]

    # ------------------------------------------------------------------ shortest journeys
    def journey_to(self, g: Graph, target: str, root_obs: Obs | None = None) -> Journey | None:
        """The shortest path of the graph from its first node to ``target`` (BFS over the edges)."""
        root = next(iter(g.nodes.values()), None)
        if root is None:
            return None
        parent: dict[str, tuple[str, Edge] | None] = {root.key: None}
        queue = deque([root.key])
        while queue:
            cur = queue.popleft()
            if cur == target:
                break   # the first time a node is reached is by a shortest path
            for e in g.out_edges(cur):
                if e.to is not None and e.to not in parent:
                    parent[e.to] = (cur, e)
                    queue.append(e.to)
        if target not in parent:
            return None
        path = []
        cur = target
        while parent[cur] is not None:
            prev, e = parent[cur]
            path.append(e)
            cur = prev
        path.reverse()
        return Journey(g.setup, [e.action for e in path], [e.obs for e in path if e.obs is not None], target)

    def journeys(self, g: Graph) -> list[Journey]:
        """One shortest journey per node, then one per edge that is on none of them (the journey
        to its source, then the edge). An edge that led nowhere is not replayable and has none."""
        out = []
        node_journeys: dict[str, Journey] = {}
        for key in g.nodes:
            j = self.journey_to(g, key)
            if j is not None:
                node_journeys[key] = j
                out.append(j)
        for e in g.edges.values():
            base = node_journeys.get(e.frm)
            if base is None or e.to is None:
                continue
            actions = base.actions + [e.action]
            if any(j.actions == actions for j in out):
                continue
            obs = base.obs + ([e.obs] if e.obs is not None else [])
            out.append(Journey(g.setup, actions, obs, e.to, "edge"))
        return out

    def error_journeys(self, g: Graph) -> list[Journey]:
        """The journeys that end on an error path (what the card calls one)."""
        return [j for j in self.journeys(g) if j.obs and self.card.is_error_path(j.obs[-1])]

    # ------------------------------------------------------------------ hypotheses: the catalogue against the graph
    def hypotheses(self, g: Graph) -> list[dict]:
        """For every control of the catalogue: was its view shown, was the control offered, was it taken."""
        out = []
        if not self.card.cat:
            return out
        views = self.card.cat.get("views", [])
        controls = self.card.cat.get("controls", [])
        shown: dict[str, list[Node]] = {}
        for n in g.nodes.values():
            for v in n.views:
                shown.setdefault(v, []).append(n)
        for ctl in controls:
            vid = ctl["view"]
            if vid not in shown:
                out.append({"control": ctl["id"], "view": vid, "label": ctl["label"], "verdict": "view-unreached"})
                continue
            offered = [n for n in shown[vid] if ctl["label"] in n.obs.controls()]
            if not offered:
                out.append({"control": ctl["id"], "view": vid, "label": ctl["label"], "verdict": "absent",
                            "why": "the view was shown without this control", "enabled": ctl.get("enabled")})
                continue
            action = Action("click", label=ctl["label"])
            taken = [g.edges[edge_key(n.key, action)] for n in offered if edge_key(n.key, action) in g.edges]
            if not taken:
                out.append({"control": ctl["id"], "view": vid, "label": ctl["label"], "verdict": "offered-not-taken"})
                continue
            dead = all(e.to is None for e in taken)
            out.append({"control": ctl["id"], "view": vid, "label": ctl["label"], "verdict": "dead" if dead else "exercised",
                        "leads_to": sorted({e.to for e in taken if e.to})})
        return out

    # ------------------------------------------------------------------ seeded walks
    def walks(self, setup: str | None = None, count: int = 10, length: int = 40, seed: int = 0) -> list[Journey]:
        rng = random.Random(seed)
        g = self.graphs.get(setup) or Graph(self.card.wallet, setup)
        tried: set[str] = set(g.edges)
        out = []
        for _ in range(count):
            try:
                obs = self.tap.reset(setup)
            except TapError:
                break
            cur = self.card.key(obs)
            actions, seen_obs = [], []
            for _ in range(length):
                cands = [a for _, a in self.card.candidates(obs)]
                fresh = [a for a in cands if edge_key(cur, a) not in tried]
                pool = fresh if fresh and rng.random() < 0.8 else cands
                if not pool:
                    break
                action = rng.choice(pool)
                try:
                    new = self.tap.act(action)
                except TapError:
                    break
                tried.add(edge_key(cur, action))
                actions.append(action)
                seen_obs.append(new)
                cur = self.card.key(new)
                obs = new
            if actions:
                out.append(Journey(setup, actions, seen_obs, cur, "walk"))
        return out

    def close(self) -> None:
        self.tap.close()


# --------------------------------------------------------------------------- a recorded trace as a graph
def graph_from_trace(card: Card, name: str, steps: list[tuple[Action, Obs | None]], setup: str | None = None,
                     boot: Obs | None = None, origin: str = "") -> Graph:
    """The graph of a recording: a node per observation, an edge per step. A step without an
    observation is an edge to nowhere that is counted (the action was taken, the screen unknown)."""
    g = Graph(card.wallet, setup)
    g.sessions = 1
    g.steps = len(steps)
    cur = None
    if boot is not None:
        cur = g.remember(boot, card, 0)
    for action, obs in steps:
        if obs is None:
            if cur is not None:
                g.edges[edge_key(cur, action)] = Edge(cur, action, None, None, error="not observed")
            continue
        k = g.remember(obs, card, 0)
        if cur is not None:
            g.edges[edge_key(cur, action)] = Edge(cur, action, k, obs)
        cur = k
    return g


def merge_graphs(graphs: list[Graph], wallet: str) -> Graph:
    """Many traces of one wallet as one graph: the nodes are told apart as the card does."""
    out = Graph(wallet)
    out.sessions = sum(g.sessions for g in graphs)
    out.steps = sum(g.steps for g in graphs)
    out.errors = sum(g.errors for g in graphs)
    for g in graphs:
        for key, node in g.nodes.items():
            if key not in out.nodes:
                out.nodes[key] = Node(key, node.obs, node.views, len(out.nodes))
        for key, e in g.edges.items():
            if key not in out.edges:
                out.edges[key] = Edge(e.frm, e.action, e.to, e.obs, e.error)
    return out


# --------------------------------------------------------------------------- differential and shrinking
@dataclass
class Finding:
    journey: Journey
    step: int
    a: Obs
    b: Obs
    kind: str


def mismatch(a: Obs, b: Obs) -> str | None:
    if a.screen != b.screen:
        return "screen"
    if (a.title or "").strip() != (b.title or "").strip():
        return "title"
    if a.controls() != b.controls():
        return "buttons"
    if (a.note or "").strip() != (b.note or "").strip():
        return "note"
    if (a.message or "").strip() != (b.message or "").strip():
        return "message"
    return None


def replay(tap: Tap, setup: str | None, actions: list[Action]) -> list[Obs]:
    """Boot into ``setup`` and play ``actions``: what the device shows after each one."""
    tap.reset(setup)
    return [tap.act(a) for a in actions]


def differential(card: Card, tap_a: Tap, tap_b: Tap, journeys: list[Journey]) -> list[Finding]:
    """Plays every journey on two executors; the first step where they differ is a finding."""
    out = []
    for j in journeys:
        try:
            ra = replay(tap_a, j.setup, j.actions)
            rb = replay(tap_b, j.setup, j.actions)
        except TapError:
            continue
        for i, (x, y) in enumerate(zip(ra, rb)):
            kind = mismatch(x, y)
            if kind:
                out.append(Finding(j, i, x, y, kind))
                break
    return out


def shrink(card: Card, tap_a: Tap, tap_b: Tap, journey: Journey, kind: str) -> Journey:
    """The shortest prefix of actions after which the two executors differ in the same way
    (delta-debugging: halves, then single actions)."""

    def still(actions: list[Action]) -> bool:
        if not actions:
            return False
        try:
            ra = replay(tap_a, journey.setup, actions)
            rb = replay(tap_b, journey.setup, actions)
        except TapError:
            return False
        return any(mismatch(x, y) == kind for x, y in zip(ra, rb))

    actions = list(journey.actions)
    n = 2
    while len(actions) > 1:
        chunk = max(1, len(actions) // n)
        reduced = False
        for start in range(0, len(actions), chunk):
            candidate = actions[:start] + actions[start + chunk:]
            if still(candidate):
                actions = candidate
                reduced = True
                break
        if reduced:
            n = max(n - 1, 2)
        elif chunk > 1:
            n = min(len(actions), n * 2)
        else:
            break
    try:
        ra = replay(tap_a, journey.setup, actions)
        rb = replay(tap_b, journey.setup, actions)
    except TapError:
        ra = rb = []
    return Journey(journey.setup, actions, ra, card.key(ra[-1]) if ra else None, "shrunk")


# --------------------------------------------------------------------------- story formats
def to_seedsigner_story(name: str, journey: Journey) -> dict:
    keys = []
    for a in journey.actions:
        if a.do == "button":
            keys.append((a.value or a.label or "").upper())
        elif a.do == "click":
            keys.append((a.label or "").upper())
    return {"name": name, "keys": keys}


def to_krux_story(name: str, journey: Journey, acknowledged: bool = True) -> dict:
    return {"name": name, "acknowledged": acknowledged, "steps": [{"k": (a.value or a.label)} for a in journey.actions if a.do == "button"]}


def to_specter_story(story_id: str, title: str, journey: Journey, setup: dict) -> dict:
    steps = []
    for a, o in zip(journey.actions, journey.obs):
        step = a.step()
        expect = {}
        if o.screen:
            expect["screen"] = o.screen
        if o.title:
            expect["title"] = o.title
        if o.buttons:
            expect["buttons"] = [b.get("text") for b in o.buttons if isinstance(b, dict) and b.get("text")]
        step["expect"] = expect
        steps.append(step)
    return {"id": story_id, "title": title, "tags": ["generated"], "setup": setup, "steps": steps}
