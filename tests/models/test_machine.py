"""What «Tải về Ollama» says about this computer before 6 GB are downloaded (app/core/models/machine.py)."""
import sys

import pytest

from app.core.models.machine import Machine, advice, look


@pytest.mark.parametrize("card, memory, level", [
    ("NVIDIA GeForce RTX 4060 Laptop GPU", 8.0, "good"),
    ("NVIDIA GeForce RTX 4050 Laptop GPU", 6.0, "slow"),
    ("NVIDIA GeForce RTX 3050 Laptop GPU", 4.0, "no"),
    (None, 0.0, "no"),
])
def test_the_card_decides(card, memory, level):
    told = advice(Machine(15.6, card, memory))
    assert told["level"] == level
    assert "RAM 16 GB" in told["why"] and (card or "không có card đồ họa rời") in told["why"]
    assert ("nên dùng một model có key" in told["why"]) is (level == "no")


def test_an_unknown_computer_is_not_called_strong():
    assert advice(None)["level"] == "slow"


@pytest.mark.skipif(sys.platform != "win32", reason="reads the Windows registry")
def test_this_computer_can_be_read():
    found = look()
    assert found.ram > 1 and found.card_memory >= 0
