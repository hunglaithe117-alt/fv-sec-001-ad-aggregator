"""Error taxonomy the CLI maps onto its exit codes."""

from __future__ import annotations

import pytest
from ad_aggregator.errors import (
    AggregatorError,
    InputFileError,
    InvalidInputError,
    OutputError,
)


@pytest.mark.parametrize("error_type", [InputFileError, InvalidInputError, OutputError])
def test_specific_errors_subclass_aggregator_error(error_type: type[Exception]) -> None:
    assert issubclass(error_type, AggregatorError)

