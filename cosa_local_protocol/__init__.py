"""Development test import path; HA distribution uses protocol_core."""
from pathlib import Path
__path__ = [str(Path(__file__).resolve().parent.parent / 'custom_components' / 'cosa_local' / 'protocol_core')]
