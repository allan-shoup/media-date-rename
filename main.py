#!/usr/bin/env python3
"""Thin shim so 'python main.py' keeps working during development.

For the installed command, see media_organizer/cli.py and pyproject.toml.
"""
from media_organizer.cli import main

if __name__ == '__main__':
    main()
