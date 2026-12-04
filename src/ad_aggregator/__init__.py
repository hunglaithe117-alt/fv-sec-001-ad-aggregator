"""Streaming ad-performance aggregator.

Reads one campaign CSV pass, totals impressions, clicks, spend and conversions
per campaign, and writes the strongest campaigns by click-through rate and by
cost per acquisition.

Money is held as integer cents and every ratio is a `fractions.Fraction`; the
package never converts an amount or a ratio to binary floating point.
"""

from __future__ import annotations

from ad_aggregator import cli, errors, models, ranking, reader, writer

__all__ = [
    "cli",
    "errors",
    "models",
    "ranking",
    "reader",
    "writer",
]
__version__ = "0.1.0"
