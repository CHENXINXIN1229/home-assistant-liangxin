"""Allow importing liangxin.api without Home Assistant installed.

The integration's __init__.py imports homeassistant, so register a bare
package module pointing at the component directory instead of executing it.
"""

import sys
import types
from pathlib import Path

_COMPONENT_DIR = (
    Path(__file__).resolve().parent.parent / "custom_components" / "liangxin"
)

if "liangxin" not in sys.modules:
    _pkg = types.ModuleType("liangxin")
    _pkg.__path__ = [str(_COMPONENT_DIR)]
    sys.modules["liangxin"] = _pkg
