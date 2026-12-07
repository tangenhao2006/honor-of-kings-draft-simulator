import unittest

from draft_engine import DraftBot, DraftState
from graph import HeroGraph


class ScenarioBot(DraftBot):
    """Small search trees with known outcomes and real draft turn ordering."""

    def __init__(self, candidates, evaluate):
        self.candidates = candidates
        self.evaluate = evaluate

    def _get_minimax_candidates(self, state, graph, is_maximizing):
        return self.candidates[state.turn_index]

    def _evaluate_board(self, state, graph):
        return self.evaluate(state)


class MinimaxTurnOrderTest(unittest.TestCase):
    def test_two_consecutive_bot_picks_both_maximize(self):
        state = DraftState(user_side='blue')
        state.turn_index = 11  # Red picks on turns 11 and 12.
        state.blue_picks = ['existing-blue']
        scores = {
            ('a', 'c'): 10, ('a', 'd'): 0,
            ('b', 'c'): 4, ('b', 'd'): 4,
        }
        bot = ScenarioBot({11: ['a', 'b'], 12: ['c', 'd']},
                          lambda leaf: scores[tuple(leaf.red_picks)])

        self.assertEqual(bot.get_minimax_move(state, HeroGraph(), 2), 'a')
        self.assertEqual(state.turn_index, 11)
        self.assertEqual(state.red_picks, [])

    def test_two_consecutive_user_picks_both_minimize(self):
        state = DraftState(user_side='red')
        state.turn_index = 14  # Blue picks, then red picks on turns 15 and 16.
        state.blue_picks = ['existing-blue-1', 'existing-blue-2']
        state.red_picks = ['existing-red-1', 'existing-red-2']
        scores = {
            ('a', 'e'): 0, ('a', 'f'): 10,
            ('b', 'e'): 4, ('b', 'f'): 4,
        }
        bot = ScenarioBot({14: ['a', 'b'], 15: ['c'], 16: ['e', 'f']},
                          lambda leaf: scores[(leaf.blue_picks[-1], leaf.red_picks[-1])])

        self.assertEqual(bot.get_minimax_move(state, HeroGraph(), 3), 'b')
