"""Driver registry. To add hardware: write a Device subclass with a match() classmethod and list it here."""
from .ga2lcd import GalahadLCD
from .msi761 import MSI761
from .slinf import SLInfinity
from .strimer import StrimerWireless

DRIVERS = [SLInfinity, MSI761, GalahadLCD, StrimerWireless]
