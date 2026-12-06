"""Realistic local WinForms MPF v7.3 simulator and synthetic test data generator."""

from tools.mpf_simulator.synthetic_records import (
    MPF_CATALOGS,
    SyntheticRecord,
    generate_batch,
    generate_difficult_records,
)

__all__ = [
    "MPF_CATALOGS",
    "SyntheticRecord",
    "generate_batch",
    "generate_difficult_records",
]
