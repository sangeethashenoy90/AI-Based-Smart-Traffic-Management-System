from ai.density_calculator import calculate_density


def test_low_density():
    density, total = calculate_density(
        {
            "car": 2
        }
    )

    assert density == "Low"
    assert total == 2


def test_medium_density():
    density, total = calculate_density(
        {
            "car": 4,
            "bus": 2
        }
    )

    assert density == "Medium"
    assert total == 6


def test_high_density():
    density, total = calculate_density(
        {
            "car": 7,
            "bus": 3
        }
    )

    assert density == "High"
    assert total == 10