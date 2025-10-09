# Archived Tests

This directory contains old/obsolete tests that were part of the legacy test structure.

## 📦 Contents

### `assistants/`
Legacy tests for the assistant system. These tests are no longer maintained as the assistant architecture has been refactored.

### `flow/`
Legacy workflow/flow tests. These have been superseded by the new `integration/workflows/` tests.

### `files/`
Test data files that are no longer used.

### `data/`
Old test data fixtures that have been replaced by the new `fixtures/` directory and the centralized `conftest.py` fixtures.

## ⚠️ Important

**These tests are kept for reference only and should not be run.**

If you need to:
- Reference old test patterns → Look here
- Run actual tests → Use the new test structure in `tests/`
- Add new tests → Follow the structure in `tests/README.md`

## 🗑️ Cleanup

This archive can be safely deleted once all functionality has been verified with the new test suite:

```bash
cd tests
rm -rf _archive/
```

## 📅 Archive Date

Archived: 2025-10-09

## 🔍 Migration Notes

All functional tests have been:
1. ✅ Reviewed for relevance
2. ✅ Migrated to new structure (if still needed)
3. ✅ Updated to use new fixtures
4. ✅ Categorized properly (unit/integration/e2e)

See `tests/README.md` for the new test organization.

