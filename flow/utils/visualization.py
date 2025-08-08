"""
Workflow visualization generator.

Minimal implementation for generating visual representations of workflows.
"""
from typing import Dict, Any, List, Optional
import json


class WorkflowVisualizer:
    """Generate visual representations of workflows."""
    
    @staticmethod
    def generate_mermaid_diagram(workflow: Dict[str, Any]) -> str:
        """
        Generate Mermaid diagram for workflow visualization.
        
        Args:
            workflow: Workflow definition
            
        Returns:
            Mermaid diagram as string
        """
        lines = ["graph TD"]
        
        # Track nodes we've created
        created_nodes = set()
        
        # Create start node
        lines.append("    Start([Start]) --> Begin")
        
        # Process each group in flow
        for i, group_id in enumerate(workflow.get("flow", [])):
            group = next((g for g in workflow["groups"] if g["id"] == group_id), None)
            if not group:
                continue
            
            group_type = group.get("type", "sequential")
            group_name = group.get("name", group_id)
            
            # Create group node
            if i == 0:
                lines.append(f"    Begin --> {group_id}[{group_name}]")
            else:
                prev_group = workflow["flow"][i-1]
                lines.append(f"    {prev_group} --> {group_id}[{group_name}]")
            
            # Add steps in group
            if group_type == "parallel":
                # Show parallel execution
                lines.append(f"    {group_id} --> ParStart{i}{{Parallel Start}}")
                
                for step_id in group.get("steps", []):
                    step = next((s for s in workflow["steps"] if s["id"] == step_id), None)
                    if step:
                        step_name = step.get("name", step_id)
                        lines.append(f"    ParStart{i} --> {step_id}[{step_name}]")
                        lines.append(f"    {step_id} --> ParEnd{i}{{Parallel End}}")
                
                if i < len(workflow["flow"]) - 1:
                    next_group = workflow["flow"][i+1]
                    lines.append(f"    ParEnd{i} --> {next_group}")
                else:
                    lines.append(f"    ParEnd{i} --> End")
            else:
                # Sequential execution
                steps = group.get("steps", [])
                for j, step_id in enumerate(steps):
                    step = next((s for s in workflow["steps"] if s["id"] == step_id), None)
                    if step:
                        step_name = step.get("name", step_id)
                        step_type = step.get("uses", "")
                        
                        # Style based on step type
                        if step_type == "approval":
                            node = f"{step_id}{{{{{step_name}}}}}"
                        elif step_type == "validation":
                            node = f"{step_id}[/{step_name}/]"
                        else:
                            node = f"{step_id}[{step_name}]"
                        
                        if j == 0:
                            lines.append(f"    {group_id} --> {node}")
                        else:
                            prev_step = steps[j-1]
                            lines.append(f"    {prev_step} --> {node}")
        
        # Add end node
        if workflow.get("flow"):
            last_group = workflow["flow"][-1]
            lines.append(f"    {last_group} --> End([End])")
        
        # Add styling
        lines.extend([
            "",
            "    %% Styling",
            "    classDef approval fill:#f9f,stroke:#333,stroke-width:2px",
            "    classDef validation fill:#bbf,stroke:#333,stroke-width:2px",
            "    classDef notification fill:#bfb,stroke:#333,stroke-width:2px"
        ])
        
        return "\n".join(lines)
    
    @staticmethod
    def generate_graphviz_dot(workflow: Dict[str, Any]) -> str:
        """
        Generate Graphviz DOT format for workflow.
        
        Args:
            workflow: Workflow definition
            
        Returns:
            DOT format as string
        """
        lines = [
            "digraph Workflow {",
            "    rankdir=TB;",
            "    node [shape=box, style=rounded];",
            ""
        ]
        
        # Add nodes for each step
        for step in workflow.get("steps", []):
            step_id = step["id"]
            step_name = step.get("name", step_id)
            step_type = step.get("uses", "")
            
            # Style based on type
            if step_type == "approval":
                style = "filled, fillcolor=lightblue"
            elif step_type == "validation":
                style = "filled, fillcolor=lightgreen"
            elif step_type == "notification":
                style = "filled, fillcolor=lightyellow"
            else:
                style = "filled, fillcolor=white"
            
            lines.append(f'    {step_id} [label="{step_name}", style="{style}"];')
        
        lines.append("")
        
        # Add edges based on flow
        for group_id in workflow.get("flow", []):
            group = next((g for g in workflow["groups"] if g["id"] == group_id), None)
            if not group:
                continue
            
            steps = group.get("steps", [])
            group_type = group.get("type", "sequential")
            
            if group_type == "sequential":
                for i in range(len(steps) - 1):
                    lines.append(f"    {steps[i]} -> {steps[i+1]};")
            else:
                # Parallel - all steps at same level
                if steps:
                    lines.append(f"    {{rank=same; {'; '.join(steps)}}}")
        
        lines.append("}")
        
        return "\n".join(lines)
    
    @staticmethod
    def generate_ascii_diagram(workflow: Dict[str, Any]) -> str:
        """
        Generate simple ASCII diagram for workflow.
        
        Args:
            workflow: Workflow definition
            
        Returns:
            ASCII art diagram
        """
        lines = []
        lines.append("=" * 60)
        lines.append(f"Workflow: {workflow.get('name', 'Unnamed')}")
        lines.append(f"Version: {workflow.get('version', '1.0.0')}")
        lines.append("=" * 60)
        lines.append("")
        
        for group_id in workflow.get("flow", []):
            group = next((g for g in workflow["groups"] if g["id"] == group_id), None)
            if not group:
                continue
            
            group_name = group.get("name", group_id)
            group_type = group.get("type", "sequential")
            
            lines.append(f"[{group_name}] ({group_type})")
            
            for step_id in group.get("steps", []):
                step = next((s for s in workflow["steps"] if s["id"] == step_id), None)
                if step:
                    step_name = step.get("name", step_id)
                    step_type = step.get("uses", "")
                    
                    if group_type == "parallel":
                        lines.append(f"  ├── {step_name} ({step_type})")
                    else:
                        lines.append(f"  └─> {step_name} ({step_type})")
            
            lines.append("  ↓")
        
        lines.append("[Complete]")
        lines.append("")
        lines.append("=" * 60)
        
        return "\n".join(lines)
    
    @staticmethod
    def generate_html_preview(workflow: Dict[str, Any]) -> str:
        """
        Generate HTML preview of workflow.
        
        Args:
            workflow: Workflow definition
            
        Returns:
            HTML string
        """
        mermaid_diagram = WorkflowVisualizer.generate_mermaid_diagram(workflow)
        
        html = f"""
<!DOCTYPE html>
<html>
<head>
    <title>Workflow: {workflow.get('name', 'Unnamed')}</title>
    <script src="https://cdn.jsdelivr.net/npm/mermaid/dist/mermaid.min.js"></script>
    <script>mermaid.initialize({{startOnLoad:true}});</script>
    <style>
        body {{ font-family: Arial, sans-serif; margin: 20px; }}
        h1 {{ color: #333; }}
        .info {{ background: #f0f0f0; padding: 10px; border-radius: 5px; }}
        .mermaid {{ margin: 20px 0; }}
        .steps {{ margin-top: 20px; }}
        .step {{ margin: 10px 0; padding: 10px; background: #fff; border: 1px solid #ddd; }}
    </style>
</head>
<body>
    <h1>{workflow.get('name', 'Unnamed Workflow')}</h1>
    <div class="info">
        <strong>Version:</strong> {workflow.get('version', '1.0.0')}<br>
        <strong>Steps:</strong> {len(workflow.get('steps', []))}<br>
        <strong>Groups:</strong> {len(workflow.get('groups', []))}<br>
    </div>
    
    <h2>Flow Diagram</h2>
    <div class="mermaid">
{mermaid_diagram}
    </div>
    
    <h2>Steps</h2>
    <div class="steps">
"""
        
        for step in workflow.get("steps", []):
            html += f"""
        <div class="step">
            <strong>{step.get('name', step['id'])}</strong><br>
            Type: {step.get('uses', 'unknown')}<br>
            ID: {step['id']}
        </div>
"""
        
        html += """
    </div>
</body>
</html>
"""
        return html