from ai.classifier_counter import (
    assign_approach,
    count_by_approach_and_type
)


def test_assign_approach_left_side():
    box = [100, 50, 200, 150]

    result = assign_approach(
        box,
        1000
    )

    assert result == "Approach A"


def test_assign_approach_right_side():
    box = [600, 50, 800, 150]

    result = assign_approach(
        box,
        1000
    )

    assert result == "Approach B"


def test_count_by_approach_and_type():

    detections = [
        {
            "box": [100, 50, 200, 150],
            "class": "car"
        },
        {
            "box": [150, 60, 250, 160],
            "class": "car"
        },
        {
            "box": [200, 70, 300, 170],
            "class": "bus"
        },
        {
            "box": [600, 50, 800, 150],
            "class": "truck"
        },
        {
            "box": [650, 60, 750, 160],
            "class": "motorcycle"
        }
    ]

    result = count_by_approach_and_type(
        detections,
        1000
    )

    assert result["Approach A"]["car"] == 2
    assert result["Approach A"]["bus"] == 1
    assert result["Approach B"]["truck"] == 1
    assert result["Approach B"]["motorcycle"] == 1