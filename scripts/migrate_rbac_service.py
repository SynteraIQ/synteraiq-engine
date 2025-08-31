#!/usr/bin/env python3
"""
Migration script to replace RbacService with new focused services.

This script helps migrate existing routers and services from the old
monolithic RbacService to the new distributed authorization framework.
"""

import os
import re
from pathlib import Path


class RbacMigrationHelper:
    """Helper class for migrating RbacService usage."""
    
    def __init__(self):
        self.base_path = Path(__file__).parent.parent
        self.patterns = {
            # Import replacements
            "old_import": r"from core_platform\.services\.core\.rbac_service import RbacService",
            "new_imports": [
                "from core_platform.services.auth.permission_service import PermissionService",
                "from core_platform.services.auth.user_role_service import UserRoleService"
            ],
            
            # Service instantiation replacements
            "rbac_instantiation": r"RbacService\(\s*session=([^,)]+)(?:,\s*current_user_id=([^,)]+))?(?:,\s*request_id=([^,)]+))?\s*\)",
            
            # Method call patterns
            "check_permission": r"(\w+)\.check_permission\(\s*user_id=([^,)]+),\s*permission_key=([^,)]+)(?:,\s*account_id=([^,)]+))?(?:,\s*workspace_id=([^,)]+))?\s*\)",
            "get_user_roles": r"(\w+)\.get_user_roles\(\s*user_id=([^,)]+)(?:,\s*account_id=([^,)]+))?(?:,\s*request_id=([^,)]+))?\s*\)",
            "check_user_permission": r"(\w+)\.check_user_permission\(\s*user_id=([^,)]+),\s*permission_key=([^,)]+)\s*\)"
        }
    
    def analyze_file(self, file_path: Path) -> dict:
        """Analyze a file for RbacService usage."""
        try:
            with open(file_path, 'r', encoding='utf-8') as f:
                content = f.read()
                
            analysis = {
                "file": str(file_path),
                "has_rbac_import": bool(re.search(self.patterns["old_import"], content)),
                "rbac_instantiations": len(re.findall(self.patterns["rbac_instantiation"], content)),
                "check_permission_calls": len(re.findall(self.patterns["check_permission"], content)),
                "get_user_roles_calls": len(re.findall(self.patterns["get_user_roles"], content)),
                "check_user_permission_calls": len(re.findall(self.patterns["check_user_permission"], content)),
                "needs_migration": False
            }
            
            # Determine if file needs migration
            analysis["needs_migration"] = (
                analysis["has_rbac_import"] or
                analysis["rbac_instantiations"] > 0 or
                analysis["check_permission_calls"] > 0 or
                analysis["get_user_roles_calls"] > 0 or
                analysis["check_user_permission_calls"] > 0
            )
            
            return analysis
            
        except Exception as e:
            return {"file": str(file_path), "error": str(e)}
    
    def generate_migration_suggestions(self, file_path: Path) -> str:
        """Generate migration suggestions for a file."""
        try:
            with open(file_path, 'r', encoding='utf-8') as f:
                content = f.read()
        except:
            return "Error reading file"
        
        suggestions = []
        
        # Import replacement
        if re.search(self.patterns["old_import"], content):
            suggestions.append("1. Replace import:")
            suggestions.append("   OLD: from core_platform.services.core.rbac_service import RbacService")
            suggestions.append("   NEW: from core_platform.services.auth.permission_service import PermissionService")
            suggestions.append("        from core_platform.services.auth.user_role_service import UserRoleService")
            suggestions.append("")
        
        # Service instantiation
        instantiations = re.findall(self.patterns["rbac_instantiation"], content)
        if instantiations:
            suggestions.append("2. Replace service instantiation:")
            for match in instantiations[:3]:  # Show first 3 examples
                session = match[0] if match[0] else "session"
                suggestions.append(f"   OLD: RbacService(session={session}, ...)")
                suggestions.append(f"   NEW: permission_service = PermissionService({session})")
                suggestions.append(f"        user_role_service = UserRoleService({session})")
            suggestions.append("")
        
        # Method calls
        permission_calls = re.findall(self.patterns["check_permission"], content)
        if permission_calls:
            suggestions.append("3. Replace check_permission calls:")
            for match in permission_calls[:2]:  # Show first 2 examples
                service_var, user_id, permission_key = match[0], match[1], match[2]
                suggestions.append(f"   OLD: {service_var}.check_permission(user_id={user_id}, permission_key={permission_key})")
                suggestions.append(f"   NEW: result = await permission_service.check_permission(user_id={user_id}, permission_key={permission_key})")
                suggestions.append(f"        has_permission = result.success and result.data")
            suggestions.append("")
        
        role_calls = re.findall(self.patterns["get_user_roles"], content)
        if role_calls:
            suggestions.append("4. Replace get_user_roles calls:")
            for match in role_calls[:2]:  # Show first 2 examples
                service_var, user_id = match[0], match[1]
                suggestions.append(f"   OLD: {service_var}.get_user_roles(user_id={user_id})")
                suggestions.append(f"   NEW: result = await user_role_service.get_user_roles(user_id={user_id})")
                suggestions.append(f"        roles = result.data if result.success else []")
            suggestions.append("")
        
        return "\n".join(suggestions)
    
    def scan_project(self):
        """Scan entire project for RbacService usage."""
        files_to_check = [
            "api_gateway/routers/**/*.py",
            "core_platform/services/**/*.py"
        ]
        
        all_files = []
        for pattern in files_to_check:
            all_files.extend(self.base_path.glob(pattern))
        
        results = []
        for file_path in all_files:
            if file_path.name.endswith('.py') and not file_path.name.endswith('.backup'):
                analysis = self.analyze_file(file_path)
                if analysis.get("needs_migration", False):
                    results.append(analysis)
        
        return results
    
    def generate_migration_report(self):
        """Generate a comprehensive migration report."""
        results = self.scan_project()
        
        if not results:
            return "✅ No files require RbacService migration!"
        
        report = ["🔍 RbacService Migration Report", "=" * 50, ""]
        
        # Summary
        total_files = len(results)
        total_instantiations = sum(r.get("rbac_instantiations", 0) for r in results)
        total_permission_calls = sum(r.get("check_permission_calls", 0) for r in results)
        total_role_calls = sum(r.get("get_user_roles_calls", 0) for r in results)
        
        report.extend([
            f"📊 Summary:",
            f"  • Files needing migration: {total_files}",
            f"  • RbacService instantiations: {total_instantiations}",
            f"  • check_permission calls: {total_permission_calls}",
            f"  • get_user_roles calls: {total_role_calls}",
            ""
        ])
        
        # File details
        report.append("📁 Files requiring migration:")
        report.append("")
        
        for result in results:
            rel_path = os.path.relpath(result["file"], self.base_path)
            report.extend([
                f"🔧 {rel_path}",
                f"   • Import: {'✓' if result.get('has_rbac_import') else '✗'}",
                f"   • Instantiations: {result.get('rbac_instantiations', 0)}",
                f"   • Permission calls: {result.get('check_permission_calls', 0)}",
                f"   • Role calls: {result.get('get_user_roles_calls', 0)}",
                ""
            ])
        
        # Migration suggestions
        report.extend([
            "🛠️  Migration Steps:",
            "",
            "1. For each file above, apply these changes:",
            "   a) Update imports to use new services",
            "   b) Replace RbacService instantiation with PermissionService + UserRoleService",
            "   c) Update method calls to use ServiceResult pattern",
            "   d) Add proper error handling for service results",
            "",
            "2. Test each migrated endpoint to ensure functionality is preserved",
            "",
            "3. Run the authorization framework examples to verify integration",
            ""
        ])
        
        # Example migration for first file
        if results:
            first_file = Path(results[0]["file"])
            suggestions = self.generate_migration_suggestions(first_file)
            if suggestions.strip():
                rel_path = os.path.relpath(first_file, self.base_path)
                report.extend([
                    f"📋 Example migration for {rel_path}:",
                    "",
                    suggestions,
                    "Apply similar patterns to other files.",
                    ""
                ])
        
        return "\n".join(report)


def main():
    """Run the migration analysis."""
    migrator = RbacMigrationHelper()
    report = migrator.generate_migration_report()
    print(report)


if __name__ == "__main__":
    main()