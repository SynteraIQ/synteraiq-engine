#!/usr/bin/env python3
import sys
import os

# Prevent Python from writing bytecode
sys.dont_write_bytecode = True
os.environ['PYTHONDONTWRITEBYTECODE'] = '1'

# Clear existing cache
import importlib
importlib.invalidate_caches()

print("✓ Python cache invalidated")
print("✓ Bytecode writing disabled")
print("✓ Ready to import fresh modules")
