from sunward.features.explorer.domain.concurrency import DEFAULT_CONCURRENCY, MAX_CONCURRENCY, AdaptiveWindow


def test_auto_probes_faster_limits_and_caps_parallelism() -> None:
    window = AdaptiveWindow()
    assert window.limit == DEFAULT_CONCURRENCY
    for expected in (16, 32, 32):
        for _ in range(2 * window.limit):
            window.published(batches=1, days=window.limit, elapsed=1, waiting=0.8)
        assert window.limit == expected
    assert window.limit == MAX_CONCURRENCY


def test_auto_reverts_unproductive_increase_and_holds_before_retrying() -> None:
    window = AdaptiveWindow()
    initial = window.limit
    window.published(batches=16, days=160, elapsed=2, waiting=1.5)
    assert window.limit > initial
    window.published(batches=32, days=320, elapsed=4, waiting=3)
    assert window.limit == initial
    window.published(batches=16, days=160, elapsed=2, waiting=1.5)
    assert window.limit == initial


def test_auto_reduces_backlog_and_backs_off_once_per_burst() -> None:
    window = AdaptiveWindow()
    initial = window.limit
    window.published(batches=16, days=160, elapsed=4, waiting=0.01)
    assert 1 < window.limit < initial
    before_failure = window.limit
    for _ in range(10):
        window.throttled()
    assert window.limit == before_failure // 2
    for _ in range(5):
        window.published(batches=16, days=160, elapsed=2, waiting=1.5)
        window.throttled()
    assert window.limit == 1
