#!/bin/bash

echo "🔍 COMPREHENSIVE VIOLATION SCAN"
echo "================================"
echo ""

# Scan for SQL violations
echo "1️⃣ Scanning for Direct SQL Violations..."
echo "━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━"
grep -r "from sqlalchemy import.*select\|self\.session\.execute\|self\.session\.flush\|self\.session\.commit\|self\.session\.scalar" \
  core_platform/services \
  --include="*service*.py" \
  --exclude-dir=__pycache__ \
  | grep -v "from sqlalchemy.ext.asyncio import AsyncSession" \
  | grep -v "# " \
  | wc -l | xargs -I {} echo "Found {} potential SQL violations"

echo ""
echo "2️⃣ Scanning for TODOs..."
echo "━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━"
grep -r "TODO:" core_platform/services --include="*service*.py" --exclude-dir=__pycache__ | wc -l | xargs -I {} echo "Found {} TODOs"

echo ""
echo "3️⃣ Scanning for FIXMEs..."
echo "━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━"
grep -r "FIXME:" core_platform/services --include="*service*.py" --exclude-dir=__pycache__ | wc -l | xargs -I {} echo "Found {} FIXMEs"

echo ""
echo "4️⃣ Scanning for HACKs..."
echo "━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━"
grep -r "HACK:" core_platform/services --include="*service*.py" --exclude-dir=__pycache__ | wc -l | xargs -I {} echo "Found {} HACKs"

echo ""
echo "✅ Scan Complete"
