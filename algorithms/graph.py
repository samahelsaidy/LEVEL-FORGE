"""Grid graph abstraction and the common search-result type used by all path-finders."""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Dict, Iterator, List, Optional

from game.tiles import DIRS, Pos


@dataclass
class SearchResult:
    """Outcome of a single path search."""

    algorithm: str
    found: bool
    path: List[Pos] = field(default_factory=list)
    cost: float = float("inf")
    nodes_explored: int = 0
    elapsed_ms: float = 0.0

    @property
    def length(self) -> int:
        """Number of moves in the path (``-1`` when no path exists)."""
        return len(self.path) - 1 if self.found else -1


class GridGraph:
    """A 4-connected grid graph.

    ``walkable[r][c]`` says whether a cell can be entered; ``cost[r][c]`` (optional) is the
    price of *entering* a cell and must be >= 1 so the Manhattan heuristic stays admissible.
    """

    def __init__(self, width: int, height: int, walkable: List[List[bool]],
                 cost: Optional[List[List[float]]] = None) -> None:
        self.width = width
        self.height = height
        self.walkable = walkable
        self.cost = cost

    def in_bounds(self, pos: Pos) -> bool:
        return 0 <= pos[0] < self.height and 0 <= pos[1] < self.width

    def passable(self, pos: Pos) -> bool:
        return self.in_bounds(pos) and self.walkable[pos[0]][pos[1]]

    def step_cost(self, pos: Pos) -> float:
        """Cost of entering ``pos``."""
        return 1.0 if self.cost is None else self.cost[pos[0]][pos[1]]

    def neighbors(self, pos: Pos) -> Iterator[Pos]:
        r, c = pos
        for dr, dc in DIRS:
            nr, nc = r + dr, c + dc
            if 0 <= nr < self.height and 0 <= nc < self.width and self.walkable[nr][nc]:
                yield (nr, nc)

    def path_cost(self, path: List[Pos]) -> float:
        """Total cost of walking ``path`` (the start cell is free)."""
        return float(sum(self.step_cost(p) for p in path[1:]))


def reconstruct_path(parent: Dict[Pos, Optional[Pos]], goal: Pos) -> List[Pos]:
    """Walk the ``parent`` map back from ``goal`` and return the path start -> goal."""
    path: List[Pos] = []
    cur: Optional[Pos] = goal
    while cur is not None:
        path.append(cur)
        cur = parent[cur]
    path.reverse()
    return path
