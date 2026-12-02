"""Honour of Kings Draft Simulator — Entry Point.

This module loads the hero data, builds the hero graph, and launches the
pygame GUI application.

Usage:
    python main.py
"""
from data_loader import load_hero_graph
from gui import App


def main() -> None:
    """Load data and run the draft simulator."""
    graph = load_hero_graph()
    app = App(graph)
    app.run()


if __name__ == '__main__':
    main()
