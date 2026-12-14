"""Allocation properties (build.md 5.4 and 16): sums exact, caps respected, shares follow weight."""
from hypothesis import given, settings
from hypothesis import strategies as st

from app.domain.allocation import Candidate, allocate

cand = st.builds(Candidate, order_id=st.uuids().map(str), weight=st.integers(0, 10**12), cap=st.integers(0, 50_000))


@settings(max_examples=400, deadline=None)
@given(r=st.integers(0, 200_000), cands=st.lists(cand, max_size=30, unique_by=lambda c: c.order_id),
       off=st.integers(0, 10**12))
def test_allocations_plus_unattributed_equal_recovered(r, cands, off):
    alloc, unattributed = allocate(r, cands, off)
    assert sum(alloc.values()) + unattributed == r
    assert unattributed >= 0 and all(v >= 0 for v in alloc.values())


@settings(max_examples=400, deadline=None)
@given(r=st.integers(0, 200_000), cands=st.lists(cand, min_size=1, max_size=30, unique_by=lambda c: c.order_id),
       off=st.integers(0, 10**12))
def test_no_order_gets_more_than_its_cap(r, cands, off):
    alloc, _ = allocate(r, cands, off)
    for c in cands:
        assert alloc[c.order_id] <= max(c.cap, 0)


@settings(max_examples=200, deadline=None)
@given(r=st.integers(1000, 100_000), w=st.integers(1, 10**9))
def test_equal_weights_get_equal_shares_within_a_milligram(r, w):
    cands = [Candidate("a", w, 10**9), Candidate("b", w, 10**9)]
    alloc, unattributed = allocate(r, cands)
    assert abs(alloc["a"] - alloc["b"]) <= 1 and unattributed <= 1


def test_nothing_to_share_with_goes_unattributed():
    assert allocate(500, []) == ({}, 500)
    assert allocate(500, [Candidate("a", 10, 0)]) == ({"a": 0}, 500)          # no loss left to explain


def test_excess_over_caps_is_unattributed_not_forced_onto_orders():
    alloc, un = allocate(10_000, [Candidate("a", 1, 300), Candidate("b", 3, 900)])
    assert alloc == {"a": 300, "b": 900} and un == 8_800


def test_off_platform_work_takes_its_proportional_share():
    alloc, un = allocate(1_000, [Candidate("a", 3, 10_000)], off_platform_weight=1)
    assert un == 250 and alloc["a"] == 750


def test_orders_from_two_shops_share_one_lot():
    # same karigar, two jewellers: a filigree order (shop 1) and a casting order (shop 2), weights by dust rate
    from app.domain.allocation import weight
    a = Candidate("shop1:A", weight(18_235, "filigree"), 1_185)
    b = Candidate("shop2:B", weight(30_000, "casting"), 2_000)
    alloc, un = allocate(1_200, [a, b])
    assert alloc["shop1:A"] > 0 and alloc["shop2:B"] > 0
    assert sum(alloc.values()) + un == 1_200
    # shares follow weight: 18 235 x 40 000 vs 30 000 x 15 000
    assert abs(alloc["shop1:A"] / alloc["shop2:B"] - (18_235 * 40) / (30_000 * 15)) < 0.01
