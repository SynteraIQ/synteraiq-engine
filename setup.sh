#!/bin/bash
# Cross-platform setup script for macOS/Linux
# SynteraIQ Engine Setup

echo "=========================================="
echo "SynteraIQ Engine - Setup"
echo "=========================================="
echo ""

# Check if Python is installed
if ! command -v python3 &> /dev/null; then
    echo "ERROR: Python 3 is not installed"
    echo "Please install Python 3.11+ first"
    exit 1
fi

# Run the cross-platform setup script
python3 scripts/setup_cross_platform.py "$@"

if [ $? -ne 0 ]; then
    echo ""
    echo "Setup failed! Please check the errors above."
    exit 1
fi

echo ""
echo "Setup completed successfully!"