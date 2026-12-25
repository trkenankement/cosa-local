"""Steady-state methane combustion model shared by flow and savings estimates."""

import math

# Methane, 25 C reference (NIST): higher / lower heating value per mole.
HHV, LHV = 890.3, 802.3  # kJ/mol CH4
H2O_PER_FUEL = 2.0  # CH4 + 2 O2 -> CO2 + 2 H2O
N2_PER_O2 = 3.76  # dry air, molar
# Mean molar heat capacities 20-80 C, J/(mol K) (NIST webbook, Shomate).
CP = {'CO2': 37.4, 'H2O': 33.6, 'O2': 29.4, 'N2': 29.1}
PRESSURE = 101.325  # kPa
# BRE STP09/B02 (Hayton 2009) test points: ~9 % dry CO2 (excess air ~1.27),
# flue ~5 K above the return water, casing loss 0.2-0.45 %.
DEFAULTS = {'excess_air': 1.27, 'approach': 5.0, 'other_loss': 0.003, 'air': 20.0}


def saturation_pressure(t: float) -> float:
    """Water vapour saturation pressure, kPa (Magnus, Alduchov & Eskridge 1996)."""
    return 0.61094 * math.exp(17.625 * t / (t + 243.04))


def _dry_moles(excess_air: float) -> float:
    """Dry flue gas per mole CH4: CO2 + excess O2 + N2."""
    return 1.0 + 2.0 * (excess_air - 1.0) + 2.0 * N2_PER_O2 * excess_air


def dew_point(excess_air: float = DEFAULTS['excess_air']) -> float:
    """Flue gas water dew point, C (inverse Magnus at the vapour partial pressure)."""
    p = PRESSURE * H2O_PER_FUEL / (_dry_moles(excess_air) + H2O_PER_FUEL)
    x = math.log(p / 0.61094)
    return 243.04 * x / (17.625 - x)


def latent_heat(t: float) -> float:
    """Water condensation enthalpy at t C, kJ/mol (2501 - 2.37 t kJ/kg)."""
    return (2501.0 - 2.37 * t) * 0.018015


def boiler_efficiency(
    return_temp: float,
    excess_air: float = DEFAULTS['excess_air'],
    approach: float = DEFAULTS['approach'],
    other_loss: float = DEFAULTS['other_loss'],
    air: float = DEFAULTS['air'],
) -> dict:
    """Steady-state efficiency of a gas condensing boiler from its return water.

    Flue gas leaves ``approach`` K above the return water. Below the dew point
    the vapour that exceeds saturation condenses and gives back its latent
    heat; the rest of the flue gas carries sensible heat away.
    """
    flue = return_temp + approach
    dry = _dry_moles(excess_air)
    ps = saturation_pressure(flue)
    vapour = H2O_PER_FUEL if ps >= PRESSURE else min(H2O_PER_FUEL, dry * ps / (PRESSURE - ps))
    condensed = H2O_PER_FUEL - vapour
    # Heat all product water as vapour, then condense the surplus at flue temperature.
    cp = (
        CP['CO2']
        + CP['O2'] * 2.0 * (excess_air - 1.0)
        + CP['N2'] * 2.0 * N2_PER_O2 * excess_air
        + CP['H2O'] * H2O_PER_FUEL
    )
    sensible = cp * max(0.0, flue - air) / 1000.0  # kJ/mol CH4
    useful = LHV - sensible + condensed * latent_heat(flue) - other_loss * LHV
    return {
        'lhv': useful / LHV,
        'hhv': useful / HHV,
        'condensed': condensed / H2O_PER_FUEL,
        'flue': flue,
        'dew_point': dew_point(excess_air),
    }
