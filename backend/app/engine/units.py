"""Units, and the other consistent unit systems a student may be working in.

The engine compares everything in SI. A student who solves a lens problem in centimetres from start to finish, or a
circuit in volts, kilohms and milliamperes, is right all the same, so a line that fails in SI gets a second chance in
the systems that the problem's own units suggest.
"""

from dataclasses import dataclass
from itertools import product
from typing import Any

import sympy as sp

_R = sp.Rational
Dimensions = tuple[int, int, int, int]

_LENGTH: Dimensions = (1, 0, 0, 0)
_MASS: Dimensions = (0, 1, 0, 0)
_TIME: Dimensions = (0, 0, 1, 0)
_CURRENT: Dimensions = (0, 0, 0, 1)
_VOLUME: Dimensions = (3, 0, 0, 0)
_FORCE: Dimensions = (1, 1, -2, 0)
_ENERGY: Dimensions = (2, 1, -2, 0)
_POWER: Dimensions = (2, 1, -3, 0)
_PRESSURE: Dimensions = (-1, 1, -2, 0)
_CHARGE: Dimensions = (0, 0, 1, 1)
_VOLTAGE: Dimensions = (2, 1, -3, -1)
_RESISTANCE: Dimensions = (2, 1, -3, -2)
_CAPACITANCE: Dimensions = (-2, -1, 4, 2)
_INDUCTANCE: Dimensions = (2, 1, -2, -2)
_FREQUENCY: Dimensions = (0, 0, -1, 0)
_NONE: Dimensions = (0, 0, 0, 0)

# Size in SI, so that the engine (not the language model) does every conversion, and powers of length, mass, time, current.
_TABLE: dict[str, tuple[Any, Dimensions]] = {
    "km": (1000, _LENGTH),
    "m": (1, _LENGTH),
    "cm": (_R(1, 100), _LENGTH),
    "mm": (_R(1, 1000), _LENGTH),
    "um": (_R(1, 10**6), _LENGTH),
    "nm": (_R(1, 10**9), _LENGTH),
    "angstrom": (_R(1, 10**10), _LENGTH),
    "day": (86400, _TIME),
    "h": (3600, _TIME),
    "min": (60, _TIME),
    "s": (1, _TIME),
    "ms": (_R(1, 1000), _TIME),
    "us": (_R(1, 10**6), _TIME),
    "tonne": (1000, _MASS),
    "kg": (1, _MASS),
    "g": (_R(1, 1000), _MASS),
    "mg": (_R(1, 10**6), _MASS),
    "litre": (_R(1, 1000), _VOLUME),
    "mL": (_R(1, 10**6), _VOLUME),
    "J": (1, _ENERGY),
    "kJ": (1000, _ENERGY),
    "MJ": (10**6, _ENERGY),
    "cal": (_R("4.186"), _ENERGY),
    "kcal": (4186, _ENERGY),
    "kWh": (3600000, _ENERGY),
    "eV": (_R("1.602e-19"), _ENERGY),
    "MeV": (_R("1.602e-13"), _ENERGY),
    "erg": (_R(1, 10**7), _ENERGY),
    "N": (1, _FORCE),
    "kN": (1000, _FORCE),
    "dyne": (_R(1, 10**5), _FORCE),
    "Pa": (1, _PRESSURE),
    "kPa": (1000, _PRESSURE),
    "atm": (101325, _PRESSURE),
    "bar": (10**5, _PRESSURE),
    "W": (1, _POWER),
    "kW": (1000, _POWER),
    "MW": (10**6, _POWER),
    "hp": (746, _POWER),
    "A": (1, _CURRENT),
    "mA": (_R(1, 1000), _CURRENT),
    "uA": (_R(1, 10**6), _CURRENT),
    "V": (1, _VOLTAGE),
    "mV": (_R(1, 1000), _VOLTAGE),
    "kV": (1000, _VOLTAGE),
    "ohm": (1, _RESISTANCE),
    "kohm": (1000, _RESISTANCE),
    "C": (1, _CHARGE),
    "uC": (_R(1, 10**6), _CHARGE),
    "nC": (_R(1, 10**9), _CHARGE),
    "F": (1, _CAPACITANCE),
    "uF": (_R(1, 10**6), _CAPACITANCE),
    "nF": (_R(1, 10**9), _CAPACITANCE),
    "pF": (_R(1, 10**12), _CAPACITANCE),
    "H": (1, _INDUCTANCE),
    "mH": (_R(1, 1000), _INDUCTANCE),
    "T": (1, (0, 1, -2, -1)),
    "Wb": (1, (2, 1, -2, -1)),
    "Hz": (1, _FREQUENCY),
    "kHz": (1000, _FREQUENCY),
    "MHz": (10**6, _FREQUENCY),
    "rpm": (sp.pi / 30, _FREQUENCY),
    "dioptre": (1, (-1, 0, 0, 0)),
    "K": (1, _NONE),
    "degC": (1, _NONE),  # a change of temperature, for which it is the same as a kelvin
    "mol": (1, _NONE),
    "rad": (1, _NONE),
    "deg": (sp.pi / 180, _NONE),
}


@dataclass(frozen=True)
class System:
    """How large this system's units of length, mass, time and current are in SI. Every other unit follows."""

    length: Any = sp.S.One
    mass: Any = sp.S.One
    time: Any = sp.S.One
    current: Any = sp.S.One
    mechanical: bool = False
    """Built by rescaling metres, kilograms or seconds, which also yields units nobody means, such as g m/s^2."""


def sizes(system: System) -> dict[str, Any]:
    """Every unit constant, measured in the given system."""
    bases = (system.length, system.mass, system.time, system.current)
    return {
        f"u_{name}": sp.sympify(size) / sp.Mul(*(base**power for base, power in zip(bases, powers, strict=True)))
        for name, (size, powers) in _TABLE.items()
    }


UNITS = sizes(System())

# Solving the problem again in these shows which quantities involve mass, time or current at all.
WITHOUT_MASS = System(mass=sp.Integer(7), current=sp.Integer(11))
WITHOUT_TIME = System(time=sp.Integer(7), current=sp.Integer(11))


def systems_for(used: set[str]) -> list[System]:
    """The consistent systems that a problem stated with these units might be worked in, other than SI."""
    known = {name: _TABLE[name] for name in used if name in _TABLE}

    def choices(dimensions: Dimensions) -> list[Any]:
        return [sp.S.One, *(sp.sympify(size) for size, powers in known.values() if powers == dimensions and size != 1)]

    # A litre is a cube with sides of 10 cm, and a millilitre one of 1 cm.
    sides = [sp.cbrt(volume) for volume in choices(_VOLUME)[1:]]
    lengths, masses, times = list(dict.fromkeys([*choices(_LENGTH), *sides])), choices(_MASS), choices(_TIME)
    systems = [System(length=x, time=t, mechanical=True) for x, t in product(lengths, times)]
    systems += [System(length=x, mass=m, mechanical=True) for x, m in product(lengths, masses)]
    # Heat in calories or kilojoules, photons in eV: pick the unit of time that makes this the unit of energy.
    systems += [System(mass=m, time=sp.sqrt(m / energy)) for energy in choices(_ENERGY)[1:] for m in masses]
    # Gases in litres and atmospheres.
    systems += [System(length=x, mass=p * x) for p in choices(_PRESSURE)[1:] for x in lengths]
    # Volts stay volts while the rest of the circuit is in kilohm and mA, or in microfarad and microcoulomb.
    for prefix, names in (
        (_R(1, 10**3), {"kohm", "mA"}),
        (_R(1, 10**6), {"uA", "uF", "uC"}),
        (_R(1, 10**9), {"nF", "nC"}),
        (_R(1, 10**12), {"pF"}),
    ):
        if names & used:
            systems.append(System(mass=prefix, current=prefix))
    if {"kohm", "uF"} <= used:
        systems.append(System(mass=_R(1, 10**12), time=_R(1, 1000), current=_R(1, 1000)))
    plain = {System(), System(mechanical=True)}
    return [system for system in dict.fromkeys(systems) if system not in plain]
