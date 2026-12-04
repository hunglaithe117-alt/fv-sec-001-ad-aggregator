"""Exception hierarchy for the aggregator.

All failures the CLI reports to the operator derive from `AggregatorError`, so
the command layer can separate expected input problems from genuine bugs.
"""

from __future__ import annotations


class AggregatorError(Exception):
    """Base class for every error the aggregator raises deliberately."""


class InputFileError(AggregatorError):
    """The input file is missing, unreadable or truncated mid-record."""


class InvalidInputError(AggregatorError):
    """The input file exists but its header does not match the contract."""


class OutputError(AggregatorError):
    """The output directory cannot be created or written to."""
