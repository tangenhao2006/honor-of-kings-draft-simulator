# Honor of Kings Draft Simulator

A Python/Pygame desktop app for practicing hero bans and picks against a computer opponent. The simulator suggests candidates and explains how they fit the current draft.

## Run locally

From the repository root, using Python 3:

```sh
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
python main.py
```

On Windows PowerShell, activate the environment with `.venv\Scripts\Activate.ps1` instead. Run the app from the repository root so it can find the bundled data and assets.

## How the draft works

- Choose a side, then alternate through bans and picks. Search the hero list and look for recommended picks.
- The recommendation engine uses hero statistics, teammate synergy, and enemy matchups to score candidates.
- Bipartite matching checks whether the selected heroes can cover distinct team positions. The bot also uses a depth-limited minimax search with alpha-beta pruning to evaluate draft moves.

## Code map

- [`main.py`](main.py): loads the hero graph and starts the app.
- [`gui.py`](gui.py): Pygame interface and draft interaction.
- [`draft_engine.py`](draft_engine.py): turn state, recommendations, matching, and search.
- [`graph.py`](graph.py) and [`data_loader.py`](data_loader.py): hero relationships and data loading.

This is an unofficial fan project and a practice tool, not a live game client.
