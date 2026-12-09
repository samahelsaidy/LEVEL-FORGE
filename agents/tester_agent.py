"""Tester Agent: plays and analyses levels and produces a detailed test report."""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional

from agents.base_agent import AgentStatus, BaseAgent
from agents.names import TESTER
from algorithms.astar import astar
from algorithms.bfs import bfs_reachable, bfs_shortest_path
from algorithms.dfs import count_simple_paths
from algorithms.dijkstra import alternative_routes, dijkstra
from algorithms.graph import SearchResult
from algorithms.level_graph import level_graph
from algorithms.solver import enemy_threat_cells
from communication.message import Message, MessageType
from communication.message_bus import MessageBus
from game.level import Level
from game.simulation import simulate_playthrough
from optimization.fitness import FitnessBreakdown, FitnessEvaluator
from optimization.metrics import LevelAnalysis, analyze_level

SECONDS_PER_STEP = 0.4
PLAYTEST_RUNS = 3
PLAYTEST_PENALTY = 0.85


@dataclass
class TestReport:
    """Result of testing one level (all values are measured, none are placeholders)."""

    __test__ = False  # not a pytest class

    valid: bool
    quality: float                       # 0..100 (fitness * 100)
    fitness: FitnessBreakdown
    issues: List[Dict[str, Any]] = field(default_factory=list)
    reachable_cells: int = 0
    floor_cells: int = 0
    exit_reachable: bool = False
    solvable: bool = False
    dependency_depth: int = 0
    pathfinding: Dict[str, Dict[str, float]] = field(default_factory=dict)
    weighted_pathfinding: Dict[str, Dict[str, float]] = field(default_factory=dict)
    valid_paths: int = 0
    valid_paths_truncated: bool = False
    disjoint_routes: int = 0
    alternative_route_costs: List[float] = field(default_factory=list)
    route_length: int = 0
    estimated_seconds: float = 0.0
    difficulty: float = 0.0
    target_difficulty: float = 0.5
    simulation: Dict[str, float] = field(default_factory=dict)
    counts: Dict[str, int] = field(default_factory=dict)

    @property
    def n_errors(self) -> int:
        return sum(1 for i in self.issues if i["severity"] == "error")

    @property
    def n_issues(self) -> int:
        return sum(1 for i in self.issues if i["severity"] in ("error", "warning"))

    def issue_codes(self) -> List[str]:
        return [i["code"] for i in self.issues]

    def to_dict(self) -> Dict[str, Any]:
        d = {k: v for k, v in self.__dict__.items() if k != "fitness"}
        d["fitness"] = self.fitness.to_dict()
        return d


def _stats(r: SearchResult) -> Dict[str, float]:
    return {"found": float(r.found), "cost": r.cost if r.found else -1.0,
            "nodes": float(r.nodes_explored), "ms": r.elapsed_ms}


class TesterAgent(BaseAgent):
    """Simulates players and runs every search algorithm on the level."""

    def __init__(self, bus: MessageBus) -> None:
        super().__init__(TESTER, "Simulates a player with pathfinding/search, detects unreachable exits, "
                                 "unfair enemies and unsolvable puzzles, and reports.", bus)
        self.evaluator = FitnessEvaluator()
        self._playtested: Dict[str, bool] = {}
        self.on(MessageType.TEST_REQUEST, self._on_test)
        self.on(MessageType.EVALUATE_POPULATION, self._on_evaluate)

    # ------------------------------------------------------------------ handlers
    def _on_test(self, msg: Message) -> Message:
        level: Level = msg.payload["level"]
        self.evaluator.set_target(level.settings.target_difficulty)
        self.set_state(AgentStatus.WORKING, "Testing level (BFS / A* / Dijkstra / DFS + simulated playthroughs)")
        report = self.test_level(level, simulate=msg.payload.get("simulate", True),
                                 sim_runs=msg.payload.get("sim_runs", 3), seed=msg.payload.get("seed", 0))
        verdict = "PASS" if report.valid else f"FAIL ({report.n_errors} error(s): {', '.join(sorted(set(report.issue_codes()))[:3])})"
        self.decide(f"{verdict}; quality {report.quality:.1f}; difficulty {report.difficulty:.2f}")
        self.set_state(AgentStatus.DONE, "Test finished")
        return self.reply(msg, MessageType.TEST_REPORT, {"report": report, "valid": report.valid,
                                                         "quality": report.quality})

    def _on_evaluate(self, msg: Message) -> Message:
        levels: List[Level] = msg.payload["levels"]
        self.evaluator.set_target(msg.payload.get("target", self.evaluator.target_difficulty))
        self.set_state(AgentStatus.WORKING, f"Evaluating population of {len(levels)} candidate levels")
        fits = self.evaluator.evaluate_many(levels)
        note = ""
        # playtest the current champion: a level the bot can never beat is penalised
        top = max(range(len(levels)), key=lambda i: fits[i].total)
        key = levels[top].fingerprint()
        if fits[top].valid and key not in self._playtested:
            runs = [simulate_playthrough(levels[top], seed=i) for i in range(PLAYTEST_RUNS)]
            ok = any(r.won for r in runs)
            if len(self._playtested) > 5000:
                self._playtested.clear()
            self._playtested[key] = ok
            if not ok:
                self.evaluator.penalties[key] = PLAYTEST_PENALTY
                fits[top] = self.evaluator.evaluate(levels[top])
                note = "; playtest FAILED for the leading candidate (penalised)"
        best = max(f.total for f in fits)
        self.decide(f"Scored {len(levels)} candidates, best fitness {best:.3f}, "
                    f"{sum(f.valid for f in fits)} valid{note}")
        self.set_state(AgentStatus.WAITING, "Waiting for next population")
        return self.reply(msg, MessageType.POPULATION_EVALUATED, {"fitness": fits, "best": best})

    # ------------------------------------------------------------------ analysis
    def test_level(self, level: Level, simulate: bool = True, sim_runs: int = 3, seed: int = 0) -> TestReport:
        self.evaluator.set_target(level.settings.target_difficulty)
        analysis = analyze_level(level, self.evaluator.validator)
        fit = self.evaluator.score(analysis)
        v = analysis.validation
        rep = TestReport(valid=v.valid, quality=fit.total * 100.0, fitness=fit,
                         issues=[i.to_dict() for i in v.issues], floor_cells=level.n_floor(),
                         target_difficulty=level.settings.target_difficulty,
                         counts={"enemies": len(level.enemies), "traps": len(level.traps),
                                 "keys": len(level.keys), "doors": len(level.doors),
                                 "orbs": len(level.orbs), "coins": len(level.coins)})
        open_graph = level_graph(level, open_all_doors=True)
        reach = bfs_reachable(open_graph, level.start)
        rep.reachable_cells = len(reach.dist)
        rep.exit_reachable = level.exit in reach.dist
        if v.solve is not None:
            rep.solvable = v.solve.solvable
            rep.dependency_depth = v.solve.dependency_depth
        if not rep.exit_reachable:
            return rep

        # --- search algorithm comparison on start -> exit (all doors open)
        b = bfs_shortest_path(open_graph, level.start, level.exit)
        a = astar(open_graph, level.start, level.exit)
        d = dijkstra(open_graph, level.start, level.exit)
        rep.pathfinding = {"BFS": _stats(b), "A*": _stats(a), "Dijkstra": _stats(d)}
        weights = {t: 8.0 for t in level.traps}
        for p in enemy_threat_cells(level):
            weights[p] = weights.get(p, 0.0) + 3.0
        wgraph = level_graph(level, open_all_doors=True, weights=weights)
        wb = bfs_shortest_path(wgraph, level.start, level.exit)   # BFS ignores weights -> priced afterwards
        rep.weighted_pathfinding = {"BFS": _stats(wb), "A*": _stats(astar(wgraph, level.start, level.exit)),
                                    "Dijkstra": _stats(dijkstra(wgraph, level.start, level.exit))}
        if b.found:
            pc = count_simple_paths(open_graph, level.start, level.exit, max_length=int(b.length * 1.3) + 2,
                                    max_paths=200, node_budget=40000)
            rep.valid_paths, rep.valid_paths_truncated = pc.count, pc.truncated
            rep.alternative_route_costs = [r.cost for r in alternative_routes(wgraph, level.start, level.exit, k=3)]
        rep.disjoint_routes = analysis.disjoint_routes
        rep.route_length = analysis.route_length
        rep.estimated_seconds = analysis.route_length * SECONDS_PER_STEP
        rep.difficulty = analysis.difficulty

        # --- simulated playthroughs with the bot (real engine, real enemy behaviour)
        if simulate and v.valid and sim_runs > 0:
            runs = [simulate_playthrough(level, seed=seed + i) for i in range(sim_runs)]
            wins = [r for r in runs if r.won]
            rep.simulation = {"runs": float(sim_runs), "win_rate": len(wins) / sim_runs,
                              "avg_ticks": (sum(r.ticks for r in wins) / len(wins)) if wins else -1.0,
                              "avg_lives_lost": sum(r.lives_lost for r in runs) / sim_runs}
        return rep
