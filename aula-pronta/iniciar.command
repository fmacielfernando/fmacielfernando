#!/bin/bash
cd "$(dirname "$0")"
(sleep 1; open http://localhost:8100 2>/dev/null || xdg-open http://localhost:8100) &
python3 servidor.py
