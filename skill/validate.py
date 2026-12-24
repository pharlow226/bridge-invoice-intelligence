#!/usr/bin/env python3
"""Wrapper for CLI to work from skill directory."""

import sys
from pathlib import Path

# Add lib directory to path so it can find 'core' module
sys.path.insert(0, str(Path(__file__).parent / "lib"))

# Now import and run CLI
from cli import main

if __name__ == "__main__":
    sys.exit(main())
