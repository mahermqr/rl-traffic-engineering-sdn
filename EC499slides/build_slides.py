#!/usr/bin/env python3
"""
Build the defense deck: native animated PowerPoint, HTML deck, PDF and preview images.
All of it is produced by build_deck.py (dashboard style, on-click animations, data from the saved results).
The previous image-based builders are kept in archive/old_deck_builder/.

Usage: python EC499slides/build_slides.py
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import build_deck  # noqa: E402

if __name__ == "__main__":
    build_deck.main()
