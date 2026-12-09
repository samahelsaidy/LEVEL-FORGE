"""Puzzle Agent: keys, locked doors, objective orbs and coins - always solvable by construction."""
from __future__ import annotations

import random
from typing import Dict, List, Set

from agents.base_agent import AgentStatus, BaseAgent
from agents.names import PUZZLE
from algorithms.bfs import bfs_reachable, bfs_shortest_path
from algorithms.level_graph import level_graph
from algorithms.solver import blocking_zone, enemy_threat_cells, solve_level
from communication.message import Message, MessageType
from communication.message_bus import MessageBus
from game.level import Level
from game.tiles import Pos, manhattan
from generation.placement import chokepoints, corridor_cells, free_cells, multi_source_distance, pick_weighted, \
    reach_from_start


class PuzzleAgent(BaseAgent):
    """Places locked doors on route chokepoints, hides each key in the region reachable *before* its
    door (so the dependency chain is solvable), then places objective orbs and coins."""

    def __init__(self, bus: MessageBus) -> None:
        super().__init__(PUZZLE,
                         "Creates keys, locked doors, objectives and collectibles and guarantees every "
                         "puzzle is solvable.", bus)
        self.on(MessageType.PLACE_PUZZLES, self._on_place)
        self.on(MessageType.REQUEST_CHANGE, self._on_change)

    # ------------------------------------------------------------------ handlers
    def _on_place(self, msg: Message) -> Message:
        level: Level = msg.payload["level"].copy()
        rng = random.Random(msg.payload.get("seed", 0))
        s = level.settings
        self.set_state(AgentStatus.WORKING, f"Placing {s.n_puzzles} puzzle(s), {s.n_objectives} objectives")
        info = self.place_puzzles(level, rng, s.n_puzzles, s.n_objectives, s.resolved_coins)
        solved = solve_level(level, plan=False).solvable
        self.decide(f"{info['doors']} door(s), {info['orbs']} orb(s), {info['coins']} coin(s); "
                    f"solvable={solved}")
        self.set_state(AgentStatus.DONE, "Puzzles placed")
        return self.reply(msg, MessageType.PUZZLES_PLACED, {"level": level, **info, "solvable": solved})

    def _on_change(self, msg: Message) -> Message:
        level: Level = msg.payload["level"].copy()
        rng = random.Random(msg.payload.get("seed", 0))
        self.set_state(AgentStatus.WORKING, "Repairing puzzles on optimizer request")
        changed = self.repair(level, rng)
        self.decide("Re-built puzzle chain" if changed else "Puzzles already solvable - no change")
        self.set_state(AgentStatus.DONE, "Puzzle repair finished")
        return self.reply(msg, MessageType.CHANGE_DONE, {"level": level, "changed": int(changed)})

    # ------------------------------------------------------------------ logic
    def repair(self, level: Level, rng: random.Random) -> bool:
        """Rebuild puzzle elements if the level is not solvable; returns True if it changed anything."""
        if solve_level(level, plan=False).solvable and not self._unopenable(level):
            return False
        s = level.settings
        self.place_puzzles(level, rng, s.n_puzzles, s.n_objectives, s.resolved_coins)
        return True

    @staticmethod
    def _unopenable(level: Level) -> bool:
        return bool(set(level.doors.values()) - set(level.keys.values()))

    def place_puzzles(self, level: Level, rng: random.Random, n_puzzles: int, n_orbs: int,
                      n_coins: int) -> Dict[str, int]:
        """(Re)place all puzzle elements. Returns counts of what was placed."""
        level.keys.clear(); level.doors.clear(); level.orbs.clear(); level.coins.clear()
        open_graph = level_graph(level, open_all_doors=True)
        route = bfs_shortest_path(open_graph, level.start, level.exit).path
        lanes: Set[Pos] = {p for e in level.enemies for p in e.patrol}
        forbidden = lanes | level.traps | {e.pos for e in level.enemies}
        threat = enemy_threat_cells(level)
        safe_region = set(bfs_reachable(level_graph(level, open_all_doors=True, blocked=blocking_zone(level)),
                                        level.start).dist) if level.enemies else None

        # ---- doors on route chokepoints, ordered along the route
        cuts = [p for p in chokepoints(level, route) if p not in forbidden and
                manhattan(p, level.start) >= 3 and manhattan(p, level.exit) >= 2]
        corridors = set(corridor_cells(level))
        preferred = [p for p in cuts if p in corridors] or cuts
        door_cells: List[Pos] = []
        if preferred and n_puzzles > 0:
            # spread doors evenly along the route
            step = max(1, len(preferred) // n_puzzles)
            for i in range(n_puzzles):
                idx = min(len(preferred) - 1, i * step + step // 2)
                cand = preferred[idx]
                if all(manhattan(cand, d) >= 3 for d in door_cells) and cand not in door_cells:
                    door_cells.append(cand)
        door_cells.sort(key=lambda p: route.index(p) if p in route else 0)
        for i, d in enumerate(door_cells):
            level.doors[d] = i
        # fallback vault: door(s) on every neighbour of the exit
        if not door_cells and n_puzzles > 0:
            nb = [p for p in level.neighbors4(level.exit) if p not in forbidden]
            if 0 < len(nb) <= 3 and level.exit != level.start:
                for p in nb:
                    level.doors[p] = 0
                door_cells = [nb[0]]

        # ---- keys: each key lies in the region reachable before its own door
        n_ids = len(set(level.doors.values()))
        route_set = set(route)
        for kid in range(n_ids):
            region = reach_from_start(level, keys=range(kid))  # doors < kid open, kid and later closed
            occupied = level.occupied()
            region_cells = [p for p in region if p not in occupied and p not in threat
                            and (safe_region is None or p in safe_region)]
            if not region_cells:
                level.doors = {p: i for p, i in level.doors.items() if i < kid}
                break
            maxd = max(region[p] for p in region_cells) or 1
            scores = [region[p] / maxd + (0.5 if p not in route_set else 0.0) + rng.random() * 0.2
                      for p in region_cells]
            pos = pick_weighted(rng, region_cells, scores)
            level.keys[pos] = kid

        # ---- orbs (required objectives): far from the start, spread out, one behind the first door
        all_open = bfs_reachable(level_graph(level, keys=set(level.keys.values())), level.start).dist
        cells = [p for p in free_cells(level) if p in all_open and p not in threat
                 and (safe_region is None or p in safe_region)]
        before_first = set(reach_from_start(level, keys=())) if level.doors else set()
        placed = 0
        chosen: List[Pos] = []
        if cells:
            maxd = max(all_open[p] for p in cells) or 1
            for i in range(n_orbs):
                pool = [p for p in cells if p not in chosen]
                if not pool:
                    break
                scores = []
                for p in pool:
                    spread = min((manhattan(p, q) for q in chosen + list(level.keys)), default=10)
                    s = 0.6 * all_open[p] / maxd + 0.5 * min(spread, 12) / 12 + rng.random() * 0.15
                    if i == 0 and before_first and p not in before_first:
                        s += 0.8   # first orb sits behind the first door
                    scores.append(s)
                pos = pick_weighted(rng, pool, scores)
                chosen.append(pos)
                level.orbs.add(pos)
                placed += 1

        # ---- coins: optional collectibles scattered over the reachable area
        coins = 0
        for _ in range(n_coins):
            pool = [p for p in free_cells(level) if p in all_open and manhattan(p, level.start) >= 2
                    and p not in threat and (safe_region is None or p in safe_region)]
            if not pool:
                break
            scores = [min((manhattan(p, q) for q in level.coins), default=8) / 8 + rng.random() * 0.3 for p in pool]
            level.coins.add(pick_weighted(rng, pool, scores))
            coins += 1
        return {"doors": len(level.doors), "keys": len(level.keys), "orbs": placed, "coins": coins}
