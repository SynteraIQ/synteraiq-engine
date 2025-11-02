#!/bin/bash

echo "📊 DETAILED VIOLATION REPORT"
echo "============================="
echo ""

echo "🔍 SQL Violations by Service:"
echo "━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━"
grep -r "from sqlalchemy import.*select\|self\.session\.execute\|self\.session\.flush\|self\.session\.commit" \
  core_platform/services \
  --include="*service*.py" \
  --exclude-dir=__pycache__ \
  | grep -v "from sqlalchemy.ext.asyncio import AsyncSession" \
  | grep -v "^\s*#" \
  | cut -d: -f1 \
  | sort | uniq -c | sort -rn | head -20

echo ""
echo "📝 TODOs by Service:"
echo "━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━"
grep -r "TODO:" core_platform/services --include="*service*.py" --exclude-dir=__pycache__ \
  | cut -d: -f1 \
  | sort | uniq -c | sort -rn | head -20

echo ""
echo "📁 Services by Module:"
echo "━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━"
echo "Core Services:"
ls -1 core_platform/services/core/*service*.py 2>/dev/null | wc -l | xargs -I {} echo "  {} services"

echo "Finance Services (non-CapEx):"
find core_platform/services/finance -name "*service*.py" -not -path "*/capex/*" 2>/dev/null | wc -l | xargs -I {} echo "  {} services"

echo "Workflow Services:"
find core_platform/services/workflow -name "*service*.py" 2>/dev/null | wc -l | xargs -I {} echo "  {} services"

echo "Knowledge Services:"
find core_platform/services/knowledge -name "*service*.py" 2>/dev/null | wc -l | xargs -I {} echo "  {} services"

echo "IQ Framework Services:"
find core_platform/services/iq_framework -name "*.py" 2>/dev/null | wc -l | xargs -I {} echo "  {} services"

echo "Other Services:"
find core_platform/services -maxdepth 1 -name "*service*.py" 2>/dev/null | wc -l | xargs -I {} echo "  {} services"
