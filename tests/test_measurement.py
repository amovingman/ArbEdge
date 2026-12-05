import pytest

from app.benchmark import measure, percentiles


def test_short_benchmark_records_complete_output_and_is_not_a_release_claim():
    result = measure(warmup=0, repetitions=2, groups=2)
    assert result["release_protocol"] is False
    assert result["target_met"] is False
    for workload in result["workloads"].values():
        assert workload["candidates"] > 0
        assert workload["coverage"]["markets"] == 2
        assert workload["peak_scan_traced_bytes"] > 0
        assert len(workload["individual_milliseconds"]) == 2
        assert len(workload["output_sha256"]) == 64
    assert percentiles([1, 2, 3])["p50"] == 2


@pytest.mark.parametrize("warmup,repetitions", [(-1, 1), (1, 0)])
def test_invalid_benchmark_configuration_is_rejected(warmup, repetitions):
    with pytest.raises(ValueError):
        measure(warmup=warmup, repetitions=repetitions)
