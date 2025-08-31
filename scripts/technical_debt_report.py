#!/usr/bin/env python3
"""
Technical Debt Report - Track codebase health metrics.

This script runs comprehensive checks and reports on technical debt accumulation.
Run this regularly to prevent issues from growing.
"""

import subprocess
import sys
import json
from datetime import datetime
from pathlib import Path
from typing import Dict, List, Tuple

class TechnicalDebtReporter:
    def __init__(self):
        self.report = {
            "timestamp": datetime.now().isoformat(),
            "summary": {},
            "details": {}
        }
        
    def run_type_check(self) -> Tuple[int, List[str]]:
        """Run mypy and count type errors."""
        print("🔬 Analyzing type errors...")
        cmd = [
            sys.executable, "-m", "mypy",
            "api_gateway", "core_platform",
            "--ignore-missing-imports",
            "--show-error-codes",
            "--no-error-summary"
        ]
        
        result = subprocess.run(cmd, capture_output=True, text=True)
        errors = [line for line in result.stdout.split('\n') if 'error:' in line]
        
        # Categorize errors
        error_types = {}
        for error in errors:
            if '[' in error and ']' in error:
                error_code = error.split('[')[-1].split(']')[0]
                error_types[error_code] = error_types.get(error_code, 0) + 1
        
        return len(errors), error_types
    
    def run_architecture_check(self) -> Dict[str, int]:
        """Run architecture compliance check."""
        print("🏗️  Analyzing architecture violations...")
        cmd = [sys.executable, "scripts/check_architecture.py"]
        result = subprocess.run(cmd, capture_output=True, text=True)
        
        violations = {
            "critical": 0,
            "warnings": 0,
            "recommendations": 0
        }
        
        for line in result.stdout.split('\n'):
            if '❌' in line:
                violations["critical"] += 1
            elif '⚠️' in line:
                violations["warnings"] += 1
            elif '💡' in line:
                violations["recommendations"] += 1
        
        return violations
    
    def run_entity_check(self) -> int:
        """Run entity field validation."""
        print("🔍 Analyzing entity field issues...")
        cmd = [sys.executable, "scripts/validate_entity_usage.py"]
        result = subprocess.run(cmd, capture_output=True, text=True)
        
        if "critical entity field errors" in result.stdout:
            # Extract count
            for line in result.stdout.split('\n'):
                if "Found" in line and "critical" in line:
                    parts = line.split()
                    for i, part in enumerate(parts):
                        if part.isdigit():
                            return int(part)
        return 0
    
    def count_todos(self) -> Dict[str, int]:
        """Count TODO/FIXME/HACK comments in code."""
        print("📝 Counting TODO/FIXME/HACK comments...")
        todos = {"TODO": 0, "FIXME": 0, "HACK": 0, "XXX": 0}
        
        for pattern in todos.keys():
            cmd = ["grep", "-r", f"# {pattern}", "api_gateway", "core_platform"]
            result = subprocess.run(cmd, capture_output=True, text=True)
            todos[pattern] = len(result.stdout.split('\n')) - 1 if result.stdout else 0
        
        return todos
    
    def count_lines_of_code(self) -> Dict[str, int]:
        """Count lines of code."""
        print("📊 Counting lines of code...")
        cmd = ["find", "api_gateway", "core_platform", "-name", "*.py", "-exec", "wc", "-l", "{}", "+"]
        result = subprocess.run(cmd, capture_output=True, text=True)
        
        total = 0
        file_count = 0
        for line in result.stdout.split('\n'):
            parts = line.strip().split()
            if parts and parts[0].isdigit():
                if "total" not in line:
                    file_count += 1
                total = int(parts[0])
        
        return {"total_lines": total, "file_count": file_count}
    
    def generate_report(self) -> None:
        """Generate comprehensive technical debt report."""
        print("\n" + "="*60)
        print("📊 TECHNICAL DEBT REPORT")
        print("="*60)
        print(f"Generated: {self.report['timestamp']}")
        print()
        
        # Type checking
        type_errors, error_categories = self.run_type_check()
        self.report["summary"]["type_errors"] = type_errors
        self.report["details"]["type_error_categories"] = error_categories
        
        # Architecture
        arch_violations = self.run_architecture_check()
        self.report["summary"]["architecture_violations"] = sum(arch_violations.values())
        self.report["details"]["architecture"] = arch_violations
        
        # Entity validation
        entity_errors = self.run_entity_check()
        self.report["summary"]["entity_errors"] = entity_errors
        
        # TODOs
        todos = self.count_todos()
        self.report["summary"]["technical_debt_markers"] = sum(todos.values())
        self.report["details"]["todos"] = todos
        
        # Code metrics
        loc = self.count_lines_of_code()
        self.report["summary"]["lines_of_code"] = loc["total_lines"]
        self.report["summary"]["file_count"] = loc["file_count"]
        
        # Calculate health score (0-100)
        health_score = 100
        health_score -= min(50, type_errors // 50)  # -1 point per 50 type errors, max -50
        health_score -= arch_violations["critical"] * 10  # -10 per critical violation
        health_score -= arch_violations["warnings"] * 2   # -2 per warning
        health_score -= entity_errors * 5  # -5 per entity error
        health_score -= min(10, sum(todos.values()) // 20)  # -1 per 20 TODOs, max -10
        health_score = max(0, health_score)
        
        self.report["summary"]["health_score"] = health_score
        
        # Print summary
        print("📈 SUMMARY")
        print("-" * 40)
        print(f"🏆 Health Score: {health_score}/100 {self._get_grade(health_score)}")
        print(f"📁 Files: {loc['file_count']} Python files")
        print(f"📝 Lines of Code: {loc['total_lines']:,}")
        print()
        
        print("⚠️  ISSUES")
        print("-" * 40)
        print(f"🔴 Type Errors: {type_errors}")
        if type_errors > 0 and error_categories:
            top_errors = sorted(error_categories.items(), key=lambda x: x[1], reverse=True)[:5]
            for error_type, count in top_errors:
                print(f"   - {error_type}: {count}")
        
        print(f"🏗️  Architecture Violations: {sum(arch_violations.values())}")
        if arch_violations["critical"] > 0:
            print(f"   - Critical: {arch_violations['critical']}")
        if arch_violations["warnings"] > 0:
            print(f"   - Warnings: {arch_violations['warnings']}")
        
        print(f"🔍 Entity Field Errors: {entity_errors}")
        print(f"📌 Technical Debt Markers: {sum(todos.values())}")
        if sum(todos.values()) > 0:
            for marker, count in todos.items():
                if count > 0:
                    print(f"   - {marker}: {count}")
        
        # Recommendations
        print()
        print("💡 RECOMMENDATIONS")
        print("-" * 40)
        
        if type_errors > 100:
            print("🚨 CRITICAL: Fix type errors immediately!")
            print("   Run: task validate:types")
        elif type_errors > 50:
            print("⚠️  WARNING: Type errors are accumulating")
            print("   Schedule time to fix type annotations")
        
        if arch_violations["critical"] > 0:
            print("🚨 CRITICAL: Architecture violations detected!")
            print("   Run: task validate:architecture")
        
        if entity_errors > 0:
            print("🚨 CRITICAL: Entity field errors will cause runtime failures!")
            print("   Run: task validate:entities")
        
        if sum(todos.values()) > 50:
            print("📝 High number of TODOs - schedule cleanup sprint")
        
        # Save report
        report_file = Path("technical_debt_report.json")
        with open(report_file, "w") as f:
            json.dump(self.report, f, indent=2)
        
        print()
        print(f"📄 Full report saved to: {report_file}")
        
        # Exit with error if health score is too low
        if health_score < 50:
            print()
            print("❌ CODEBASE HEALTH IS POOR - Action required!")
            sys.exit(1)
        elif health_score < 70:
            print()
            print("⚠️  Codebase health needs attention")
            sys.exit(0)
        else:
            print()
            print("✅ Codebase health is acceptable")
            sys.exit(0)
    
    def _get_grade(self, score: int) -> str:
        """Get letter grade for health score."""
        if score >= 90:
            return "A+ Excellent"
        elif score >= 80:
            return "A Good"
        elif score >= 70:
            return "B Acceptable"
        elif score >= 60:
            return "C Needs Work"
        elif score >= 50:
            return "D Poor"
        else:
            return "F Critical"

if __name__ == "__main__":
    reporter = TechnicalDebtReporter()
    reporter.generate_report()