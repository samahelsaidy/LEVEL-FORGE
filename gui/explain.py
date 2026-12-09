"""Translate real agent messages into plain English for the Agents page.

Nothing here is invented: every sentence is built from the payload of an actual message that went over the
:class:`communication.message_bus.MessageBus` (or, as a fallback, from the agent's own ``last_decision`` text).
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Dict, Optional

from agents import names
from communication.message import Message, MessageType

# plain-English responsibilities (one sentence each)
RESPONSIBILITIES: Dict[str, str] = {
    names.COORDINATOR: "The project manager. Starts each step, passes work between the agents and decides when "
                       "the level is good enough.",
    names.GENERATOR: "The architect. Builds the map: walls, rooms and corridors, then picks the start and the exit.",
    names.ENEMY: "Places enemies and traps in fair spots - never right next to the player's start.",
    names.PUZZLE: "Adds keys, locked doors, objectives and coins, and makes sure the puzzle can really be solved.",
    names.TESTER: "The quality inspector. Checks that the exit can be reached, looks for unfair or broken parts, "
                  "and lets a bot play the level.",
    names.OPTIMIZER: "Improves the level with a genetic algorithm: it evolves many candidate levels and keeps the "
                     "best ones.",
}

SHORT_NAMES: Dict[str, str] = {n: n.replace(" Agent", "") for n in RESPONSIBILITIES}

#: Messages that are pure internal plumbing; hidden from the readable log (still shown in the technical view).
HIDDEN_IN_READABLE = {MessageType.EVALUATE_POPULATION, MessageType.POPULATION_EVALUATED}


def short(name: str) -> str:
    return SHORT_NAMES.get(name, name)


def _plural(n: int, word: str) -> str:
    return f"{n} {word}{'' if n == 1 else 's'}"


@dataclass
class Explained:
    """What a message means in plain English."""

    readable: str                 # one line for the communication log
    action: Optional[str] = None  # what the *sender* has just done (shown as its "latest action")
    failed: bool = False


def explain_message(msg: Message) -> Explained:
    """Return a readable description of ``msg`` built from its real payload."""
    p, t = msg.payload, msg.type
    who_from, who_to = short(msg.sender), short(msg.receiver)

    if t == MessageType.GENERATE_REQUEST:
        s = p.get("settings")
        size = f"{s.width}x{s.height} " if s is not None else ""
        return Explained(f"{who_from} asked {who_to} to create a {size}map.",
                         "Started the generation workflow and asked the Generator for a map.")
    if t == MessageType.LEVEL_READY:
        return Explained(f"{who_from} returned the finished map to {who_to}.",
                         f"Created the map ({p.get('style', '?')} style, {p.get('floor_cells', '?')} floor tiles) "
                         "and selected the start and exit positions.")
    if t == MessageType.PLACE_ENEMIES:
        return Explained(f"{who_from} asked {who_to} to place enemies and traps.",
                         "Asked the Enemy Agent to place enemies and traps.")
    if t == MessageType.ENEMIES_PLACED:
        kinds = p.get("kinds", {})
        kinds_text = ", ".join(f"{n} {k}" for k, n in kinds.items())
        return Explained(f"{who_from} placed the enemies and told {who_to}.",
                         f"Placed {_plural(p.get('enemies', 0), 'enemy')}"
                         f"{' (' + kinds_text + ')' if kinds_text else ''} and {_plural(p.get('traps', 0), 'trap')}, "
                         "keeping a safe distance from the player's start.")
    if t == MessageType.PLACE_PUZZLES:
        return Explained(f"{who_from} asked {who_to} to add the puzzle elements.",
                         "Asked the Puzzle Agent to add keys, doors and objectives.")
    if t == MessageType.PUZZLES_PLACED:
        solvable = "and checked that it can be solved" if p.get("solvable", True) else "but it is NOT solvable"
        return Explained(f"{who_from} placed the puzzle elements and told {who_to}.",
                         f"Placed {_plural(p.get('keys', 0), 'key')}, {_plural(p.get('doors', 0), 'locked door')}, "
                         f"{_plural(p.get('orbs', 0), 'objective')} and {_plural(p.get('coins', 0), 'coin')} "
                         f"{solvable}.", failed=not p.get("solvable", True))
    if t == MessageType.TEST_REQUEST:
        return Explained(f"{who_from} asked {who_to} to test the level.",
                         "Asked the Tester Agent to test the level.")
    if t == MessageType.TEST_REPORT:
        rep = p.get("report")
        if rep is None:
            return Explained(f"{who_from} sent a test report to {who_to}.", "Sent a test report.")
        reach = "the player can reach the exit" if rep.exit_reachable else "the exit can NOT be reached"
        verdict = "valid" if rep.valid else "INVALID"
        return Explained(f"{who_from} sent the test report to {who_to}: level is {verdict}.",
                         f"Checked the level: {verdict}, quality {rep.quality:.0f}/100, {reach}, "
                         f"{_plural(rep.n_issues, 'issue')} found.", failed=not rep.valid)
    if t == MessageType.OPTIMIZE_REQUEST:
        gens = p.get("generations", "?")
        return Explained(f"{who_from} asked {who_to} to improve the level (up to {gens} generations).",
                         "Asked the Optimizer to improve the level.")
    if t == MessageType.OPTIMIZED_LEVEL:
        fit = p.get("fitness")
        best = f", best fitness {fit.total:.3f}" if fit is not None else ""
        return Explained(f"{who_from} returned an improved level to {who_to}.",
                         f"Generated and evaluated improved level candidates over "
                         f"{_plural(p.get('generations_run', 0), 'generation')}{best}.")
    if t == MessageType.EVALUATE_POPULATION:
        return Explained(f"{who_from} sent {_plural(len(p.get('levels', [])), 'candidate level')} to {who_to} "
                         "for scoring.", None)
    if t == MessageType.POPULATION_EVALUATED:
        return Explained(f"{who_from} scored the candidates (best fitness {p.get('best', 0):.3f}).",
                         f"Scored {_plural(len(p.get('fitness', [])), 'candidate level')} for the Optimizer.")
    if t == MessageType.REQUEST_CHANGE:
        return Explained(f"{who_from} asked {who_to} to repair a broken candidate level.",
                         f"Asked the {who_to} to repair a candidate level that had problems.")
    if t == MessageType.CHANGE_DONE:
        return Explained(f"{who_from} repaired the candidate and sent it back to {who_to}.",
                         f"Repaired a candidate level ({_plural(int(p.get('changed', 0)), 'change')}).")
    if t == MessageType.PROGRESS:
        return Explained(f"Generation {int(p.get('generation', 0))}: best fitness {p.get('best_ever', 0):.3f}, "
                         f"average {p.get('average', 0):.3f}.",
                         f"Finished generation {int(p.get('generation', 0))} of the genetic algorithm.")
    if t == MessageType.DECISION:
        verdict = str(p.get("verdict", ""))
        return Explained(f"{who_from} told {who_to}: {verdict}", f"Decided: {verdict}",
                         failed=verdict.startswith("REJECT"))
    if t == MessageType.ERROR:
        return Explained(f"{who_from} reported a problem: {p.get('error', 'unknown error')}",
                         f"Failed: {p.get('error', 'unknown error')}", failed=True)
    return Explained(f"{who_from} sent {t.value} to {who_to}.")


#: Friendly wording for validator issue codes (anything else falls back to the validator's own message).
PLAIN_ISSUES: Dict[str, str] = {
    "EXIT_UNREACHABLE": "The player cannot reach the exit.",
    "OBJECTIVE_UNREACHABLE": "An objective is in a place the player cannot reach.",
    "KEY_UNREACHABLE": "A key is in a place the player cannot reach.",
    "DOOR_UNOPENABLE": "A locked door can never be opened - its key is locked away.",
    "PUZZLE_UNSOLVABLE": "The key and door puzzle cannot be solved.",
    "DOOR_WITHOUT_KEY": "A locked door has no key.",
    "KEY_WITHOUT_DOOR": "A key does not open any door.",
    "ENEMY_NEAR_START": "An enemy is too close to the player's start (unfair).",
    "ENEMY_BLOCKS_PATH": "An enemy blocks the only way to the exit or an objective (unfair).",
    "ENEMY_BAD_TILE": "An enemy starts on a special tile (start, exit, door or trap).",
    "PATROL_THROUGH_DOOR": "A patrolling enemy walks through a door.",
    "NO_SAFE_PATH": "Every route to the exit passes close to an enemy (hard, but possible).",
    "FORCED_TRAP": "Every route to the exit crosses a trap.",
    "ENTITY_OVERLAP": "Two items were placed on the same tile.",
    "ENTITY_IN_WALL": "An item was placed inside a wall.",
    "START_INVALID": "The player's start position is not valid.",
    "EXIT_INVALID": "The exit position is not valid.",
    "TOO_SMALL": "The map is too small.",
    "NO_OBJECTIVE": "The level has no objective to collect.",
    "ISOLATED_AREAS": "Part of the map is cut off from the rest.",
}


def plain_issue(issue: Dict[str, object]) -> str:
    """Plain-English text for one issue dict from a :class:`TestReport`."""
    return PLAIN_ISSUES.get(str(issue.get("code")), str(issue.get("message", issue.get("code", ""))))
