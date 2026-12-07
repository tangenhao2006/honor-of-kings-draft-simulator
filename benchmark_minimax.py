"""Compare pruned and exhaustive search on 30 seeded draft positions."""
from __future__ import annotations

import math
import random

from data_loader import load_hero_graph
from draft_engine import DraftBot, DraftState, TURN_SEQUENCE
from graph import HeroGraph

SEED = 207
POSITIONS = 30
DEPTH = 4


class CountingBot(DraftBot):
    def __init__(self) -> None:
        self.leaves = 0

    def _evaluate_board(self, state: DraftState, graph: HeroGraph) -> float:
        self.leaves += 1
        return super()._evaluate_board(state, graph)

    def exhaustive(self, state: DraftState, graph: HeroGraph,
                   depth: int) -> tuple[float, str | None]:
        """Use the same evaluation and candidate cap without alpha-beta cutoffs."""
        if depth == 0 or state.is_draft_complete:
            return self._evaluate_board(state, graph), None

        is_maximizing = state.is_bot_turn()
        candidates = self._get_minimax_candidates(state, graph, is_maximizing)
        if not candidates:
            return 0.0, None

        outcomes = []
        for hero in candidates:
            child = state.copy()
            child.pick_hero(hero)
            score, _ = self.exhaustive(child, graph, depth - 1)
            outcomes.append((score, hero))

        select = max if is_maximizing else min
        return select(outcomes, key=lambda outcome: outcome[0])


def generate_positions(graph: HeroGraph) -> list[DraftState]:
    """Sample the same sequence of positions used in the earlier independent audit."""
    randomizer = random.Random(SEED)
    bot = DraftBot()
    starting_turns = [
        index for index, (action, _) in enumerate(TURN_SEQUENCE)
        if action == 'pick' and len(TURN_SEQUENCE) - index >= DEPTH
    ]
    positions = []
    for sample in range(POSITIONS):
        starting_turn = starting_turns[sample % len(starting_turns)]
        _, starting_side = TURN_SEQUENCE[starting_turn]
        state = DraftState(user_side='red' if starting_side == 'blue' else 'blue')
        while state.turn_index < starting_turn:
            action, side = state.get_current_turn()
            available = sorted(state.get_available_heroes(graph))
            if action == 'ban':
                state.ban_hero(randomizer.choice(available))
            else:
                team = state.blue_picks if side == 'blue' else state.red_picks
                eligible = [hero for hero in available if bot._can_fit_in_team(hero, team, graph)]
                state.pick_hero(randomizer.choice(eligible))
        positions.append(state)
    return positions


def main() -> None:
    graph = load_hero_graph()
    positions = generate_positions(graph)
    pruned = CountingBot()
    unpruned = CountingBot()

    for index, state in enumerate(positions, start=1):
        actual = pruned._minimax(state, graph, DEPTH, (-math.inf, math.inf))
        expected = unpruned.exhaustive(state, graph, DEPTH)
        if actual != expected:
            raise SystemExit(f'Position {index}: pruned {actual!r} != exhaustive {expected!r}')

    reduction = 100 * (unpruned.leaves - pruned.leaves) / unpruned.leaves
    print(f'Seed: {SEED}, positions: {len(positions)}, depth: {DEPTH}')
    print(f'Leaf evaluations: {pruned.leaves:,} pruned, {unpruned.leaves:,} unpruned')
    print(f'Reduction: {reduction:.2f}%')
    print(f'Chosen moves and scores agree in all {len(positions)} positions.')


if __name__ == '__main__':
    main()
