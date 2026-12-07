#!/usr/bin/env python3
"""Launcher: ./jane.py [--terminal] [--model KEY] ...  (same as python -m jane)"""
import sys

from jane.__main__ import main

if __name__ == "__main__":
    sys.exit(main())
