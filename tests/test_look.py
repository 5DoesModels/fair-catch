"""The stylesheet keeps to one set of text sizes and corners, and nothing is too small to read."""
import os
import re

CSS = open(os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "site", "static", "style.css"), encoding="utf-8").read()


def test_text_sizes_come_from_the_scale():
    raw = [m for m in re.findall(r"(?<![\w-])font(?:-size)?:[^;}]*", CSS) if re.search(r"\dpx", m)]
    assert not raw, raw


def test_nothing_under_12px():
    sizes = [float(x) for x in re.findall(r"--t\d: ([\d.]+)px", CSS)]
    assert len(sizes) == 9 and min(sizes) >= 12


def test_corners_come_from_the_scale():
    raw = [m for m in re.findall(r"border-radius:[^;}]*", CSS) if re.search(r"\d(?<!999)px", m)]
    assert not raw, raw


def test_full_sentences_are_not_in_capitals():
    rule = re.search(r"^\.opinion \{([^}]*)\}", CSS, re.M)[1]
    assert "uppercase" not in rule
