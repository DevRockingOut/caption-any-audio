import sys
from pathlib import Path

if sys.stderr is None:  # started without a console, so keep errors in a file
    sys.stderr = open(Path(__file__).parents[1] / "errors.txt", "w", encoding="utf-8", buffering=1)

from .window import main

sys.exit(main())
