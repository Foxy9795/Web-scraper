"""Two board lines of one graphics chip (MSI Shadow vs Ventus, ASUS Prime vs Dual) are different products: different photos, different prices."""
import pytest

from app.scraper.entity_matcher import is_exact_entity_match


@pytest.mark.parametrize("a,b", [
    ("MSI GeForce RTX 5060 Ti 16G SHADOW 2X OC PLUS Graphics Card", "MSI GeForce RTX 5060 Ti Ventus 2X OC Plus 16GB GDDR7 Graphics Card"),
    ("ASUS Prime GeForce RTX 5060 Ti 16GB GDDR7", "ASUS Dual GeForce RTX 5060 Ti 16GB GDDR7"),
])
def test_different_board_lines_do_not_match(a, b):
    assert is_exact_entity_match(a, b)[1] is False


def test_the_same_board_line_still_matches():
    a = "MSI GeForce RTX 5060 Ti 16G SHADOW 2X OC PLUS Graphics Card"
    assert is_exact_entity_match(a, a + " - 16GB")[1] is True
