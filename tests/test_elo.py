from copy import deepcopy

from deepmine.rules import standings


def duel(sides="ab", winner=0, style=0, forfeit=()):
    return dict(sides=list(sides), style=style, winner=winner, forfeit=forfeit, damage=[8, 4])


def cup(*fixtures, entrants="ab"):
    return dict(
        entries={name: {} for name in entrants},
        scenarios=[{"name": "Sword"}, {"name": "Bow"}],
        fixtures=fixtures,
    )


def test_only_completed_duels_are_rated_and_repeated_reads_do_not_compound():
    pending = dict(sides=["a", "b"], style=0)
    c = cup(pending)
    assert [(s["rank"], s["elo"]) for s in standings(c)] == [(None, 1500), (None, 1500)]
    c = cup(duel(), pending, entrants="cba")
    original = deepcopy(c)
    rows = standings(c)
    assert [(s["name"], s["rank"], s["elo"]) for s in rows] == [
        ("a", 1, 1516),
        ("b", 2, 1484),
        ("c", None, 1500),
    ]
    assert standings(c) == rows and c == original
    reverse = dict(duel("ba", 1), damage=[4, 8])
    assert standings(cup(reverse, entrants="abc")) == rows


def test_upset_and_draw_against_a_favourite():
    high, low = standings(cup(duel(), duel(), duel(winner=1)))
    assert high["eloHistory"] == [1500, 1516, 1531, 1512]
    assert low["eloHistory"] == [1500, 1484, 1469, 1488]
    high, low = standings(cup(duel(), duel(winner=None, style=1)))
    assert high["elo"] == 1515 and low["elo"] == 1485
    assert high["score"] == 75 and high["styles"] == {"Sword": 100, "Bow": 50}
    assert high["against"] == {"b": 75}


def test_mirrored_duels_are_rated_in_order_even_when_points_are_tied():
    first, second = standings(cup(duel(), duel("ba")))
    assert first["score"] == second["score"] == 50
    assert (first["name"], first["elo"], second["elo"]) == ("b", 1501, 1499)


def test_ranking_uses_elo_even_if_style_percentages_favour_the_other_agent():
    first, second = standings(cup(duel(), duel(), duel(winner=1), duel(), duel(winner=1, style=1)))
    assert first["name"] == "a" and first["elo"] > second["elo"]
    assert first["score"] == 37.5 and second["score"] == 62.5


def test_equal_ratings_share_rank_and_skip_the_next_place():
    rows = standings(cup(duel(), duel("cd"), entrants="dcba"))
    assert [(r["name"], r["rank"]) for r in rows] == [("a", 1), ("c", 1), ("b", 3), ("d", 3)]
    assert [s["rank"] for s in standings(cup(duel(winner=None)))] == [1, 1]


def test_single_forfeit_rates_as_a_win_double_forfeit_only_counts_losses():
    both = duel(winner=None, forfeit=[0, 1])
    first, second = standings(cup(duel(winner=1, forfeit=[0]), both))
    assert first["name"] == "b" and first["eloHistory"] == [1500, 1516]
    assert second["eloHistory"] == [1500, 1484]
    assert (first["losses"], second["losses"]) == (1, 2)
    assert all(s["rank"] is None and s["draws"] == 0 for s in standings(cup(both)))


def test_long_series_keeps_precision_and_bounds_the_dashboard_history():
    first, second = standings(cup(*([duel()] * 20)))
    assert (first["elo"], second["elo"]) == (1665, 1335)
    assert len(first["eloHistory"]) == len(second["eloHistory"]) == 13
    assert first["wins"] == second["losses"] == 20
