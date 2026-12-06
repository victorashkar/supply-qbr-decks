"""The committed example decks must still match the committed data extract."""

from pathlib import Path

import pytest

from supply_qbr.cli import main

ROOT = Path(__file__).resolve().parent.parent
DECKS = sorted((ROOT / "artifacts").glob("supply-qbr-*.pptx"))


def test_at_least_one_committed_deck():
    assert DECKS


@pytest.mark.parametrize("deck", DECKS, ids=lambda p: p.name)
def test_committed_deck_verifies(deck, capsys):
    assert main(["verify", str(deck), "--data", str(ROOT / "data" / "extract")]) == 0
