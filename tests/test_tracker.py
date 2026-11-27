import pytest

from ai.tracker import VehicleTracker, accumulate_passages


APPROACHES = ("North", "South", "East", "West")


@pytest.mark.parametrize("approach", APPROACHES)
def test_flow_counts_are_initialized_for_every_approach(approach):
    per_approach_state = {
        name: {"flow_counts": {}}
        for name in APPROACHES
    }
    counts = per_approach_state[approach]["flow_counts"]

    # A frame without a line crossing must safely preserve the approach's
    # count mapping; this is the path that previously left flow_counts unset.
    assert list(accumulate_passages(counts, [], [], [])) == []
    assert counts == {}

    car = {"class": "car", "box": (10, 10, 30, 30)}
    bus = {"class": "bus", "box": (50, 50, 80, 90)}
    records = list(accumulate_passages(
        counts,
        [car, bus],
        [101, 202],
        [bus]
    ))

    assert records == [("bus", 202)]
    assert counts == {"bus": 1}


@pytest.mark.parametrize("approach", APPROACHES)
def test_tracker_counts_new_track_crossing_once(approach):
    tracker = VehicleTracker(line_y=0.5, max_distance=100)
    frame_shape = (100, 100, 3)
    above = {"class": "car", "box": (40, 10, 60, 30)}
    crossing = {"class": "car", "box": (40, 40, 60, 60)}
    below = {"class": "car", "box": (40, 55, 60, 75)}

    track_ids, passages = tracker.update([above], frame_shape)
    assert track_ids == [1]
    assert passages == []
    track_ids, passages = tracker.update([crossing], frame_shape)
    assert track_ids == [1]
    assert passages == [crossing]
    flow = {}
    assert list(accumulate_passages(flow, [crossing], track_ids, passages)) == [("car", 1)]
    assert flow == {"car": 1}
    track_ids, passages = tracker.update([below], frame_shape)
    assert track_ids == [1]
    assert passages == []
    assert list(accumulate_passages(flow, [below], track_ids, passages)) == []
    assert flow == {"car": 1}

