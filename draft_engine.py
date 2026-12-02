"""Draft engine: state machine for the ban/pick phase, bot logic, and minimax.

This module contains:
    - DraftState: tracks the current draft (bans, picks, turns)
    - DraftBot: algorithms for banning, picking, and recommending heroes using bipartite matching
"""
from __future__ import annotations
import copy
import math
import random

from graph import HeroGraph

# Expanded sequences to avoid PEP8 line break and continuation indentation errors
_BAN_SEQUENCE: list[str] = [
    'blue', 'blue', 'blue', 'red', 'red', 'red', 'blue', 'blue', 'red', 'red'
]

_PICK_SEQUENCE: list[str] = [
    'blue', 'red', 'red', 'blue', 'blue', 'red', 'red', 'blue', 'blue', 'red'
]

TURN_SEQUENCE: list[tuple[str, str]] = [
    ('ban', side) for side in _BAN_SEQUENCE
] + [
    ('pick', side) for side in _PICK_SEQUENCE
]


class DraftState:
    """Tracks the state of a competitive draft (bans and picks)."""
    user_side: str
    bot_side: str
    blue_bans: list[str]
    red_bans: list[str]
    blue_picks: list[str]
    red_picks: list[str]
    turn_index: int

    def __init__(self, user_side: str) -> None:
        """Initialize the draft state."""
        self.user_side = user_side
        self.bot_side = 'red' if user_side == 'blue' else 'blue'
        self.blue_bans = []
        self.red_bans = []
        self.blue_picks = []
        self.red_picks = []
        self.turn_index = 0

    @property
    def is_draft_complete(self) -> bool:
        """Return True if the draft process has finished."""
        return self.turn_index >= len(TURN_SEQUENCE)

    def copy(self) -> DraftState:
        """Return a deep copy of the current draft state."""
        return copy.deepcopy(self)

    def get_current_turn(self) -> tuple[str, str]:
        """Return the current action and side for the active turn."""
        return TURN_SEQUENCE[self.turn_index]

    def is_user_turn(self) -> bool:
        """Return True if it is currently the user's turn."""
        if self.is_draft_complete:
            return False
        _, side = self.get_current_turn()
        return side == self.user_side

    def is_bot_turn(self) -> bool:
        """Return True if it is currently the bot's turn."""
        if self.is_draft_complete:
            return False
        _, side = self.get_current_turn()
        return side == self.bot_side

    def get_phase(self) -> str:
        """Return the current phase of the draft (ban, pick, or complete)."""
        if self.is_draft_complete:
            return 'complete'
        action, _ = self.get_current_turn()
        return action

    def get_available_heroes(self, graph: HeroGraph) -> list[str]:
        """Return a list of hero names that are neither banned nor picked."""
        banned = set(self.blue_bans + self.red_bans)
        picked = set(self.blue_picks + self.red_picks)
        unavailable = banned | picked
        return [name for name in graph.get_all_nodes() if name not in unavailable]

    def ban_hero(self, id_name: str) -> None:
        """Record a hero ban for the current active side."""
        _, side = self.get_current_turn()
        if side == 'blue':
            self.blue_bans.append(id_name)
        else:
            self.red_bans.append(id_name)
        self._advance()

    def pick_hero(self, id_name: str) -> None:
        """Record a hero pick for the current active side."""
        _, side = self.get_current_turn()
        if side == 'blue':
            self.blue_picks.append(id_name)
        else:
            self.red_picks.append(id_name)
        self._advance()

    def _advance(self) -> None:
        """Advance the turn index tracker."""
        self.turn_index += 1

    def get_user_team(self) -> list[str]:
        """Return the list of heroes picked by the user."""
        if self.user_side == 'blue':
            return self.blue_picks
        return self.red_picks

    def get_bot_team(self) -> list[str]:
        """Return the list of heroes picked by the bot."""
        if self.bot_side == 'blue':
            return self.blue_picks
        return self.red_picks

    def remaining_pick_turns(self) -> int:
        """Calculate and return the number of pick turns remaining in the draft."""
        count = 0
        for i in range(self.turn_index, len(TURN_SEQUENCE)):
            if TURN_SEQUENCE[i][0] == 'pick':
                count += 1
        return count


class DraftBot:
    """Bot logic for banning, picking, and recommending heroes."""

    def choose_ban(self, state: DraftState, graph: HeroGraph) -> str:
        """Select a hero to ban based on meta ban rates."""
        available = state.get_available_heroes(graph)
        nodes = [(name, graph.get_node(name)) for name in available]
        nodes.sort(key=lambda x: x[1].ban_rate, reverse=True)

        pool_size = max(1, len(nodes) // 5)
        pool = [name for name, _ in nodes[:pool_size]]
        return random.choice(pool)

    def choose_pick(self, state: DraftState, graph: HeroGraph) -> str:
        """Determine the best optimal pick for the bot's current turn."""
        bot_team = state.get_bot_team()
        user_team = state.get_user_team()

        if not bot_team and not user_team:
            return self._fallback_pick(state, graph)

        remaining = state.remaining_pick_turns()
        depth = min(4, remaining)

        if depth >= 2:
            best_hero = self.get_minimax_move(state, graph, depth)
            if best_hero is not None:
                return best_hero

        return self._greedy_pick(state, graph)

    def get_recommendations(self, state: DraftState,
                            graph: HeroGraph) -> list[tuple[str, float, list[str]]]:
        """Return top recommended hero picks for the user."""
        user_team = state.get_user_team()
        enemy_team = state.get_bot_team()

        if not user_team and not enemy_team:
            return []

        available = state.get_available_heroes(graph)
        scored = self._score_candidates(available, user_team, enemy_team, graph)

        results = []
        for hero_name, score in scored[:3]:
            reasons = self._build_reasons(hero_name, user_team, enemy_team, graph)
            results.append((hero_name, score, reasons))
        return results

    def _can_fit_in_team(self, candidate_name: str, team: list[str], graph: HeroGraph) -> bool:
        """Check if adding a candidate maintains a valid composition using bipartite matching."""
        test_team = team + [candidate_name]
        if len(test_team) > 5:
            return False

        match_dict: dict[str, str] = {}

        def dfs(hero_id: str, visited: set[str]) -> bool:
            node = graph.get_node(hero_id)
            if not node:
                return False

            for pos in node.positions:
                if pos not in visited:
                    visited.add(pos)
                    if pos not in match_dict or dfs(match_dict[pos], visited):
                        match_dict[pos] = hero_id
                        return True
            return False

        matches = 0
        for hero_id in test_team:
            if dfs(hero_id, set()):
                matches += 1

        return matches == len(test_team)

    def compute_team_strength(self, team: list[str], enemy_team: list[str],
                              graph: HeroGraph) -> float:
        """Compute the overall strength index for a team against an enemy team."""
        strength = 0.0

        for hero in team:
            counters = graph.get_counters(hero)
            for enemy in enemy_team:
                if enemy in counters:
                    strength += counters[enemy]

            countered_by = graph.get_countered_by(hero)
            for enemy in enemy_team:
                if enemy in countered_by:
                    strength -= countered_by[enemy]

        pair_total = 0.0
        for hero in team:
            pairs = graph.get_pairs(hero)
            for ally in team:
                if ally != hero and ally in pairs and hero < ally:
                    pair_index, _ = pairs[ally]
                    pair_total += pair_index

        return strength + pair_total

    def _fallback_pick(self, state: DraftState, graph: HeroGraph) -> str:
        """Fallback to a random valid hero when no scoring data is available."""
        available = state.get_available_heroes(graph)
        own_team = state.get_bot_team()

        valid = [h for h in available if self._can_fit_in_team(h, own_team, graph)]
        if not valid:
            valid = available

        return random.choice(valid)

    def _greedy_pick(self, state: DraftState, graph: HeroGraph) -> str:
        """Perform a greedy one-step lookahead pick."""
        bot_team = state.get_bot_team()
        user_team = state.get_user_team()
        available = state.get_available_heroes(graph)
        scored = self._score_candidates(available, bot_team, user_team, graph)
        if scored:
            return scored[0][0]
        return self._fallback_pick(state, graph)

    def _calc_synergy(self, hero: str, team: list[str],
                      graph: HeroGraph, weight: float) -> float:
        """Calculate synergy score for a hero with their team."""
        score = 0.0
        pairs = graph.get_pairs(hero)
        for ally in team:
            if ally in pairs:
                idx, wr = pairs[ally]
                score += idx * weight * (1.0 + wr)
        return score

    def _calc_counter(self, hero: str, enemies: list[str],
                      graph: HeroGraph, weight: float) -> float:
        """Calculate counter score for a hero against the enemy team."""
        score = 0.0
        counters = graph.get_counters(hero)
        for enemy in enemies:
            if enemy in counters:
                score += counters[enemy] * weight
        return score

    def _calc_threat(self, hero: str, enemies: list[str],
                     graph: HeroGraph, weight: float) -> float:
        """Calculate threat penalty for a hero against the enemy team."""
        score = 0.0
        threats = graph.get_countered_by(hero)
        for enemy in enemies:
            if enemy in threats:
                score += threats[enemy] * weight
        return score

    def _calculate_hero_score(self, hero: str, teams: tuple[list[str], list[str]],
                              graph: HeroGraph, weights: tuple[float, float, float]) -> float:
        """Calculate the utility score for a single hero candidate."""
        own_team, enemy_team = teams
        syn_w, ctr_w, thr_w = weights

        syn_score = self._calc_synergy(hero, own_team, graph, syn_w)
        ctr_score = self._calc_counter(hero, enemy_team, graph, ctr_w)
        thr_score = self._calc_threat(hero, enemy_team, graph, thr_w)

        return syn_score + ctr_score - thr_score

    def _score_candidates(self, available: list[str], own_team: list[str],
                          enemy_team: list[str],
                          graph: HeroGraph) -> list[tuple[str, float]]:
        """Score and rank available heroes based purely on team composition math."""
        scored = []
        current_round = len(own_team) + len(enemy_team)
        weights = (2.0, 1.0, 1.5) if current_round < 6 else (1.0, 2.5, 3.0)
        teams = (own_team, enemy_team)

        for hero in available:
            if not self._can_fit_in_team(hero, own_team, graph):
                continue
            if not graph.get_node(hero):
                continue

            score = self._calculate_hero_score(hero, teams, graph, weights)
            scored.append((hero, score))

        scored.sort(key=lambda x: x[1], reverse=True)
        return scored

    def _build_reasons(self, hero_name: str, own_team: list[str],
                       enemy_team: list[str], graph: HeroGraph) -> list[str]:
        """Generate human-readable reasons for recommending a hero."""
        reasons = []
        counters = graph.get_counters(hero_name)
        for enemy in enemy_team:
            if enemy in counters:
                reasons.append(f"counters {enemy}")

        pairs = graph.get_pairs(hero_name)
        for ally in own_team:
            if ally in pairs:
                reasons.append(f"pairs well with {ally}")

        return reasons

    # --- Minimax Subsystem (Encapsulated to resolve local variable & argument limits) ---

    def get_minimax_move(self, state: DraftState, graph: HeroGraph, depth: int) -> str | None:
        """Start the minimax search to find the optimal bot move."""
        _, best_hero = self._max_value(state, graph, depth, (-math.inf, math.inf))
        return best_hero

    def _get_minimax_candidates(self, state: DraftState, graph: HeroGraph,
                                is_maximizing: bool) -> list[str]:
        """Fetch the top candidate moves to limit branching factor."""
        if is_maximizing:
            own_team, enemy_team = state.get_bot_team(), state.get_user_team()
        else:
            own_team, enemy_team = state.get_user_team(), state.get_bot_team()

        available = state.get_available_heroes(graph)
        scored = self._score_candidates(available, own_team, enemy_team, graph)

        if scored:
            return [name for name, _ in scored[:5]]

        valid = [h for h in available if self._can_fit_in_team(h, own_team, graph)]
        return valid[:5] if valid else available[:5]

    def _max_value(self, state: DraftState, graph: HeroGraph, depth: int,
                   bounds: tuple[float, float]) -> tuple[float, str | None]:
        """Evaluate the board to maximize the bot's position."""
        if depth == 0 or state.is_draft_complete:
            return self._evaluate_board(state, graph), None

        candidates = self._get_minimax_candidates(state, graph, True)
        if not candidates:
            return 0.0, None

        alpha, beta = bounds
        best_score = -math.inf
        best_hero = candidates[0]

        for hero in candidates:
            child = state.copy()
            child.pick_hero(hero)
            score, _ = self._min_value(child, graph, depth - 1, (alpha, beta))

            if score > best_score:
                best_score = score
                best_hero = hero
            alpha = max(alpha, best_score)
            if beta <= alpha:
                break

        return best_score, best_hero

    def _min_value(self, state: DraftState, graph: HeroGraph, depth: int,
                   bounds: tuple[float, float]) -> tuple[float, str | None]:
        """Evaluate the board to minimize the opponent's position."""
        if depth == 0 or state.is_draft_complete:
            return self._evaluate_board(state, graph), None

        candidates = self._get_minimax_candidates(state, graph, False)
        if not candidates:
            return 0.0, None

        alpha, beta = bounds
        best_score = math.inf
        best_hero = candidates[0]

        for hero in candidates:
            child = state.copy()
            child.pick_hero(hero)
            score, _ = self._max_value(child, graph, depth - 1, (alpha, beta))

            if score < best_score:
                best_score = score
                best_hero = hero
            beta = min(beta, best_score)
            if beta <= alpha:
                break

        return best_score, best_hero

    def _evaluate_board(self, state: DraftState, graph: HeroGraph) -> float:
        """Evaluate the overall state zero-sum score."""
        bot_team = state.get_bot_team()
        user_team = state.get_user_team()
        bot_strength = self.compute_team_strength(bot_team, user_team, graph)
        user_strength = self.compute_team_strength(user_team, bot_team, graph)
        return bot_strength - user_strength


if __name__ == '__main__':
    import python_ta

    python_ta.check_all(config={
        'max-line-length': 100,
        'extra-imports': ['copy', 'math', 'random', 'graph'],
        'allowed-io': [],
    })
