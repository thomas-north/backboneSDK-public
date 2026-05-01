from lib.statistics import describe


def test_describe_returns_mean_and_stdev():
    mean, stdev = describe([10.0, 20.0])
    assert mean == 15.0
    assert stdev == 0.0
