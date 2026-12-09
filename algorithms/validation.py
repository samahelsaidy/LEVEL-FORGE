"""Level validation. A level is *valid* only if it has no ``error`` issues.

Errors can never be silently ignored: ``LevelValidator.validate`` returns a
:class:`ValidationResult` whose ``valid`` flag is False when the exit is unreachable, a puzzle is
unsolvable, an enemy is placed unfairly, or entities are misplaced.
"""
from __future__ import annotations

from collections import Counter
from dataclasses import dataclass, field
from typing import Dict, List, Optional

from algorithms.bfs import bfs_reachable
from algorithms.dfs import connected_components
from algorithms.level_graph import level_graph
from algorithms.solver import SolveResult, enemy_block_cells, enemy_threat_cells, solve_level
from game.level import Level
from game.tiles import EnemyType, Pos

ERROR, WARNING, INFO = "error", "warning", "info"

#: Minimum path distance from the start for an enemy to be considered fair.
SAFE_DISTANCE: Dict[EnemyType, int] = {EnemyType.PATROL: 4, EnemyType.CHASER: 8, EnemyType.GUARD: 4}


@dataclass
class Issue:
    code: str
    severity: str
    message: str
    pos: Optional[Pos] = None

    def to_dict(self) -> Dict[str, object]:
        return {"code": self.code, "severity": self.severity, "message": self.message,
                "pos": list(self.pos) if self.pos else None}


@dataclass
class ValidationResult:
    issues: List[Issue] = field(default_factory=list)
    solve: Optional[SolveResult] = None
    dist_open: Dict[Pos, int] = field(default_factory=dict)  # BFS distance from start, all doors open

    @property
    def errors(self) -> List[Issue]:
        return [i for i in self.issues if i.severity == ERROR]

    @property
    def warnings(self) -> List[Issue]:
        return [i for i in self.issues if i.severity == WARNING]

    @property
    def valid(self) -> bool:
        return not self.errors

    def codes(self) -> List[str]:
        return [i.code for i in self.issues]

    def has(self, code: str) -> bool:
        return any(i.code == code for i in self.issues)


class LevelValidator:
    """Runs all structural, solvability and fairness checks on a level."""

    def validate(self, level: Level, plan_route: bool = True) -> ValidationResult:
        res = ValidationResult()
        add = res.issues.append

        # ---- basic structure
        if not level.is_floor(level.start):
            add(Issue("START_INVALID", ERROR, "Player start is outside the map or inside a wall", level.start))
            return res
        if not level.is_floor(level.exit):
            add(Issue("EXIT_INVALID", ERROR, "Exit is outside the map or inside a wall", level.exit))
            return res
        if level.start == level.exit:
            add(Issue("START_IS_EXIT", ERROR, "Start and exit are the same cell", level.start))
        if level.n_floor() < 30:
            add(Issue("TOO_SMALL", ERROR, "Fewer than 30 floor cells - the level is too small"))

        # ---- entity placement
        cells: Counter = Counter()
        cells.update([level.start, level.exit])
        for coll in (level.traps, level.coins, level.orbs, level.keys, level.doors):
            cells.update(list(coll))
        cells.update(e.pos for e in level.enemies)
        for p in list(level.traps) + list(level.coins) + list(level.orbs) + list(level.keys) \
                + list(level.doors) + [e.pos for e in level.enemies]:
            if not level.is_floor(p):
                add(Issue("ENTITY_IN_WALL", ERROR, f"Entity placed in a wall or outside the map at {p}", p))
        for p, n in cells.items():
            if n > 1:
                add(Issue("ENTITY_OVERLAP", ERROR, f"{n} entities share cell {p}", p))
        if not level.orbs:
            add(Issue("NO_OBJECTIVE", WARNING, "The level has no required objectives"))

        # ---- reachability & puzzle solvability
        open_graph = level_graph(level, open_all_doors=True)
        bfs_open = bfs_reachable(open_graph, level.start)
        res.dist_open = bfs_open.dist
        if level.exit not in bfs_open.dist:
            add(Issue("EXIT_UNREACHABLE", ERROR, "The exit cannot be reached from the start, "
                      "even with every door open", level.exit))
        for o in sorted(level.orbs):
            if o not in bfs_open.dist:
                add(Issue("OBJECTIVE_UNREACHABLE", ERROR, f"Objective orb at {o} is unreachable", o))
        for p in sorted(level.keys):
            if p not in bfs_open.dist:
                add(Issue("KEY_UNREACHABLE", ERROR, f"Key at {p} is in an unreachable region", p))

        solve = solve_level(level, plan=plan_route)
        res.solve = solve
        for d in solve.unopenable_doors:
            add(Issue("DOOR_UNOPENABLE", ERROR, f"Door at {d} can never be opened (its key is locked behind "
                      "it or unreachable)", d))
        if not solve.solvable and not res.has("EXIT_UNREACHABLE") and not res.has("OBJECTIVE_UNREACHABLE"):
            add(Issue("PUZZLE_UNSOLVABLE", ERROR, "The puzzle chain cannot be solved: the exit or an objective "
                      "stays behind a locked door"))
        for k in {kid for kid in level.doors.values()} - set(level.keys.values()):
            add(Issue("DOOR_WITHOUT_KEY", ERROR, f"No key exists for door id {k}"))
        for p, kid in level.keys.items():
            if kid not in level.doors.values():
                add(Issue("KEY_WITHOUT_DOOR", WARNING, f"Key {kid} at {p} opens nothing", p))

        # ---- enemy fairness
        door_cells = set(level.doors)
        for e in level.enemies:
            if e.pos in (level.start, level.exit) or e.pos in door_cells or e.pos in level.traps:
                add(Issue("ENEMY_BAD_TILE", ERROR, f"{e.kind.value} spawns on a special tile at {e.pos}", e.pos))
            cells_e = e.patrol if (e.kind == EnemyType.PATROL and e.patrol) else [e.pos]
            nearest = min((bfs_open.dist.get(p, 999) for p in cells_e), default=999)
            if nearest < SAFE_DISTANCE[e.kind]:
                add(Issue("ENEMY_NEAR_START", ERROR, f"Unfair: {e.kind.value} is only {nearest} steps from the "
                          "player start", e.pos))
            if e.kind == EnemyType.PATROL and e.patrol and any(p in door_cells for p in e.patrol):
                add(Issue("PATROL_THROUGH_DOOR", ERROR, "A patrol lane crosses a door", e.pos))
        targets = {level.exit} | set(level.orbs) | set(level.keys)
        for e in level.enemies:
            zone = enemy_block_cells(level, e) - {level.start}
            if zone and level.start not in enemy_block_cells(level, e):
                cut = bfs_reachable(level_graph(level, open_all_doors=True, blocked=zone), level.start)
                if any(t not in cut.dist and t in bfs_open.dist and t not in zone for t in targets):
                    add(Issue("ENEMY_BLOCKS_PATH", ERROR, f"Unfair: {e.kind.value} at {e.pos} blocks the only "
                              "way to the exit or an objective", e.pos))
        if level.enemies and level.exit in bfs_open.dist:
            threat = enemy_threat_cells(level) - {level.start, level.exit}
            safe = bfs_reachable(level_graph(level, open_all_doors=True, blocked=threat), level.start)
            if level.exit not in safe.dist:
                add(Issue("NO_SAFE_PATH", WARNING, "Every route to the exit crosses an enemy threat zone"))
        if level.traps and level.exit in bfs_open.dist:
            notrap = bfs_reachable(level_graph(level, open_all_doors=True, block_traps=True), level.start)
            if level.exit not in notrap.dist:
                add(Issue("FORCED_TRAP", WARNING, "Every route to the exit crosses a trap"))

        # ---- structure info (DFS components)
        floor = level.floor_cells()
        comps = connected_components(open_graph, floor) if floor else []
        if len(comps) > 1:
            wasted = sum(len(c) for c in comps[1:])
            add(Issue("ISOLATED_AREAS", INFO, f"{len(comps) - 1} disconnected floor region(s), {wasted} cells"))
        return res
