from decimal import Decimal

import pytest

from app.roi_diagnostics import exact_execution
from tests.test_entry_selection import record
from tests.test_roi import config, packet, result


def test_exact_two_paths_match_hand_calculated_expected_profit_and_risk():
    cfg = config().model_copy(update={"execution": config().execution.model_copy(update={"success_probability": Decimal("0.99")})})
    output = exact_execution([record(packet())], {"example": result()}, cfg)
    assert output["path_count"] == 2
    assert Decimal(output["probability_mass"]) == 1
    assert Decimal(output["expected_profit"]) == Decimal("0.79")  # .99*1 - .01*20
    assert Decimal(output["expected_path_roi_percent"]) == Decimal("3.95")
    assert Decimal(output["loss_probability"]) == Decimal("0.01")
    assert Decimal(output["roi_on_expected_totals_percent"]) == Decimal("3.95")
    with pytest.raises(ValueError, match="path limit"):
        exact_execution([record(packet())], {"example": result()}, cfg, maximum_paths=1)


def test_exact_tree_handles_certain_fills_and_no_turnover_without_inventing_roi():
    output = exact_execution([record(packet())], {"example": result()}, config())
    assert output["path_count"] == 1 and Decimal(output["loss_probability"]) == 0
    empty = exact_execution([], {"example": result()}, config())
    assert empty["expected_path_roi_percent"] is None
    assert empty["roi_on_expected_totals_percent"] is None
    assert Decimal(empty["no_turnover_probability"]) == 1
