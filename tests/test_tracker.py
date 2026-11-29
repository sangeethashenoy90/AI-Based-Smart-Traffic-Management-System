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


def test_north_tracker_counts_vehicle_crossing_vertical_video_line():
    tracker = VehicleTracker(line_axis="x", line_x=0.5, max_distance=150)
    frame_shape = (720, 1280, 3)
    left = {"class": "car", "box": (500, 290, 600, 350)}
    right = {"class": "car", "box": (620, 290, 720, 350)}

    track_ids, passages = tracker.update([left], frame_shape)
    assert track_ids == [1]
    assert passages == []
    track_ids, passages = tracker.update([right], frame_shape)
    assert track_ids == [1]
    assert passages == [right]


def test_tracker_predicts_box_through_empty_updates_and_counts_reacquisition_once():
    now = [0.0]
    wall = [100.0]
    tracker = VehicleTracker(
        line_y=0.5,
        max_distance=100,
        max_missed=4,
        max_age_seconds=1.5,
        velocity_smoothing=0,
        clock=lambda: now[0],
        wall_clock=lambda: wall[0],
    )
    shape = (100, 100, 3)
    first = {"class": "car", "confidence": 0.9, "box": (40, 20, 60, 40)}
    moved = {"class": "car", "confidence": 0.9, "box": (40, 30, 60, 50)}
    ids, passages = tracker.update([first], shape)
    assert ids == [1] and passages == []

    now[0], wall[0] = 0.5, 100.5
    ids, passages = tracker.update([moved], shape)
    assert ids == [1] and passages == []

    now[0], wall[0] = 0.75, 100.75
    ids, passages = tracker.update([], shape)
    assert ids == [] and passages == []
    predicted = tracker.visible_tracks(now=1.0)
    assert len(predicted) == 1
    assert predicted[0]["track_id"] == 1
    assert predicted[0]["predicted"] is True
    assert predicted[0]["box"] == [40, 40, 60, 60]

    crossing = {"class": "car", "confidence": 0.91, "box": (40, 45, 60, 65)}
    now[0], wall[0] = 1.25, 101.25
    ids, passages = tracker.update([crossing], shape)
    assert ids == [1]
    assert passages == [crossing]
    flow = {}
    assert list(accumulate_passages(flow, [crossing], ids, passages)) == [("car", 1)]

    below = {"class": "car", "confidence": 0.9, "box": (40, 55, 60, 75)}
    now[0], wall[0] = 1.5, 101.5
    ids, passages = tracker.update([below], shape)
    assert ids == [1] and passages == []
    assert flow == {"car": 1}


def test_tracker_drops_lost_track_after_configured_age_and_assigns_unique_ids():
    now = [0.0]
    tracker = VehicleTracker(
        max_age_seconds=0.5,
        clock=lambda: now[0],
        wall_clock=lambda: 100 + now[0],
    )
    shape = (100, 100, 3)
    car = {"class": "car", "box": (10, 10, 30, 30)}
    assert tracker.update([car], shape)[0] == [1]
    now[0] = 0.6
    assert tracker.visible_tracks() == []
    assert tracker.update([car], shape)[0] == [2]

    now[0] = 0.7
    same_class_cars = [
        {"class": "car", "box": (10, 10, 30, 30)},
        {"class": "car", "box": (70, 10, 90, 30)},
    ]
    ids, _ = tracker.update(same_class_cars, shape)
    assert len(ids) == len(set(ids)) == 2

