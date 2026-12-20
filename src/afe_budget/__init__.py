"""First-pass signal-chain budgets for sensor-to-ADC analog front ends."""

from .analysis import analyze
from .models import (
    AdcSpec,
    AmplifierSpec,
    BudgetResult,
    ChainSpec,
    FilterSpec,
    SensorSpec,
)

__all__ = [
    "AdcSpec",
    "AmplifierSpec",
    "BudgetResult",
    "ChainSpec",
    "FilterSpec",
    "SensorSpec",
    "analyze",
]
__version__ = "0.1.0"
