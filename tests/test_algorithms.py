"""Tests for BFS, DFS, A*, Dijkstra, solver and level validation."""
import pytest

from algorithms.astar import astar
from algorithms.bfs import bfs_reachable, bfs_shortest_path, is_reachable
from algorithms.dfs import connected_components, count_simple_paths, dfs_explore, find_dead_ends
from algorithms.dijkstra import alternative_routes, dijkstra, dijkstra_all
from algorithms.level_graph import level_graph
from algorithms.solver import solve_level
from algorithms.validation import LevelValidator
from tests.helpers import DETOUR, LOCKED_BAD, LOCKED_OK, OPEN_ROOM, SEALED, level_from_ascii


# ------------------------------------------------------------------ BFS
def test_bfs_reachability_open_room():
    lv = level_from_ascii(OPEN_ROOM)
    g = level_graph(lv)
    res = bfs_reachable(g, lv.start)
    assert lv.exit in res.dist
    assert res.dist[lv.exit] == abs(lv.exit[0] - lv.start[0]) + abs(lv.exit[1] - lv.start[1])
    assert len(res.dist) == lv.n_floor()


def test_bfs_detects_sealed_exit():
    lv = level_from_ascii(SEALED)
    g = level_graph(lv)
    assert not is_reachable(g, lv.start, lv.exit)
    assert not bfs_shortest_path(g, lv.start, lv.exit).found


def test_bfs_shortest_path_length():
    lv = level_from_ascii(DETOUR)
    res = bfs_shortest_path(level_graph(lv), lv.start, lv.exit)
    assert res.found and res.length == res.cost
    assert res.path[0] == lv.start and res.path[-1] == lv.exit


def test_bfs_respects_doors():
    lv = level_from_ascii(LOCKED_OK)
    assert not is_reachable(level_graph(lv), lv.start, lv.exit)
    assert is_reachable(level_graph(lv, keys={0}), lv.start, lv.exit)
    assert is_reachable(level_graph(lv, open_all_doors=True), lv.start, lv.exit)


# ------------------------------------------------------------------ A*
def test_astar_matches_bfs_cost_and_explores_less():
    lv = level_from_ascii(OPEN_ROOM)
    g = level_graph(lv)
    a, b = astar(g, lv.start, lv.exit), bfs_shortest_path(g, lv.start, lv.exit)
    assert a.found and a.cost == b.cost
    assert a.nodes_explored <= b.nodes_explored


def test_astar_optimal_on_weighted_grid():
    lv = level_from_ascii(OPEN_ROOM)
    weights = {(r, c): 20 for r in range(1, 5) for c in range(1, 14) if r in (2, 3) and c < 12}
    g = level_graph(lv, weights=weights)
    a, d = astar(g, lv.start, lv.exit), dijkstra(g, lv.start, lv.exit)
    assert a.found and abs(a.cost - d.cost) < 1e-9


def test_astar_no_path():
    lv = level_from_ascii(SEALED)
    assert not astar(level_graph(lv), lv.start, lv.exit).found


# ------------------------------------------------------------------ Dijkstra
def test_dijkstra_avoids_expensive_cells_bfs_does_not():
    lv = level_from_ascii(OPEN_ROOM)
    # make the straight row-1 corridor very expensive
    weights = {(1, c): 30 for c in range(2, 13)}
    g = level_graph(lv, weights=weights)
    d = dijkstra(g, lv.start, lv.exit)
    b = bfs_shortest_path(g, lv.start, lv.exit)
    assert d.cost <= b.cost
    assert d.cost < 30


def test_dijkstra_all_distances():
    lv = level_from_ascii(OPEN_ROOM)
    dist, _ = dijkstra_all(level_graph(lv), lv.start)
    assert dist[lv.exit] == 16 and dist[lv.start] == 0


def test_alternative_routes_are_distinct():
    lv = level_from_ascii(OPEN_ROOM)
    routes = alternative_routes(level_graph(lv), lv.start, lv.exit, k=3)
    assert len(routes) >= 2
    assert len({tuple(r.path) for r in routes}) == len(routes)


# ------------------------------------------------------------------ DFS
def test_dfs_explore_and_components():
    lv = level_from_ascii(SEALED)
    g = level_graph(lv)
    assert lv.exit not in dfs_explore(g, lv.start)
    comps = connected_components(g, lv.floor_cells())
    assert len(comps) == 2


def test_count_simple_paths_open_room_has_many_paths():
    lv = level_from_ascii(DETOUR)
    g = level_graph(lv)
    short = bfs_shortest_path(g, lv.start, lv.exit).length
    n = count_simple_paths(g, lv.start, lv.exit, max_length=short + 4, max_paths=50)
    assert n.count >= 2


def test_count_simple_paths_corridor_is_one():
    lv = level_from_ascii(["#######", "#S...X#", "#######"])
    n = count_simple_paths(level_graph(lv), lv.start, lv.exit, max_length=20)
    assert n.count == 1 and not n.truncated
    assert len(find_dead_ends(level_graph(lv), lv.floor_cells())) == 2


# ------------------------------------------------------------------ solver / validation
def test_solver_unlocks_with_key():
    lv = level_from_ascii(LOCKED_OK)
    s = solve_level(lv)
    assert s.solvable and 0 in s.keys_obtained and s.route[-1] == lv.exit


def test_solver_rejects_key_behind_own_door():
    lv = level_from_ascii(LOCKED_BAD)
    s = solve_level(lv)
    assert not s.solvable
    v = LevelValidator().validate(lv)
    assert not v.valid and v.has("DOOR_UNOPENABLE")


def test_validation_never_passes_unreachable_exit():
    v = LevelValidator().validate(level_from_ascii(SEALED))
    assert not v.valid and v.has("EXIT_UNREACHABLE")


def test_validation_accepts_good_level():
    lv = level_from_ascii(OPEN_ROOM)
    assert LevelValidator().validate(lv).valid


def test_validation_flags_enemy_next_to_start():
    rows = [r for r in OPEN_ROOM]
    rows[1] = "#SC...........#"[:15]
    lv = level_from_ascii(rows)
    v = LevelValidator().validate(lv)
    assert v.has("ENEMY_NEAR_START") and not v.valid


def test_validation_flags_overlap_and_walls():
    lv = level_from_ascii(OPEN_ROOM)
    lv.coins.add((2, 2)); lv.traps.add((2, 2))
    lv.coins.add((0, 0))
    v = LevelValidator().validate(lv)
    assert v.has("ENTITY_OVERLAP") and v.has("ENTITY_IN_WALL")


def test_orb_in_unreachable_region_is_error():
    rows = ["###############",
            "#S.....#.....X#",
            "#......#......#",
            "#......#.o....#",
            "###############"]
    lv = level_from_ascii(rows)
    v = LevelValidator().validate(lv)
    assert v.has("EXIT_UNREACHABLE") and v.has("OBJECTIVE_UNREACHABLE")
