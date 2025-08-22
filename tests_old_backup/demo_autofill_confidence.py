#!/usr/bin/env python3
"""
CapEx Autofill with Confidence Scores - Interactive Demo

Visual demonstration of the autofill system with field-level confidence scores.
"""

import asyncio
import json
from datetime import datetime
from typing import Dict, Any
from rich.console import Console
from rich.table import Table
from rich.panel import Panel
from rich.progress import Progress, SpinnerColumn, TextColumn
from rich import box
from rich.text import Text
from unittest.mock import AsyncMock, patch

# Initialize Rich console for beautiful output
console = Console()


def get_confidence_color(confidence: float) -> str:
    """Get color based on confidence level"""
    if confidence >= 0.8:
        return "green"
    elif confidence >= 0.5:
        return "yellow"
    elif confidence >= 0.2:
        return "red"
    else:
        return "dim red"


def format_confidence_bar(confidence: float, width: int = 20) -> str:
    """Create a visual confidence bar"""
    filled = int(confidence * width)
    empty = width - filled
    bar = "█" * filled + "░" * empty
    color = get_confidence_color(confidence)
    return f"[{color}]{bar}[/{color}]"


async def demo_invoice_extraction():
    """Demonstrate extraction from an invoice with confidence scores"""
    
    console.print("\n[bold cyan]📄 Processing Invoice Document...[/bold cyan]\n")
    
    # Simulate document content
    invoice_content = """
    INVOICE #INV-2024-0547
    
    CloudTech Solutions Inc.
    Enterprise Software Division
    
    Bill To: Example Corporation
    
    Software License - Enterprise Plan (Annual)    $250,000.00
    Implementation Services                        $75,000.00
    Training Package (5 days)                      $15,000.00
    First Year Premium Support                     $35,000.00
    
    TOTAL: $375,000.00
    
    Payment Terms: Net 30
    Expected ROI: 35% reduction in operational costs
    Implementation Timeline: 3 months
    """
    
    # Simulate extraction with confidence scores
    with Progress(
        SpinnerColumn(),
        TextColumn("[progress.description]{task.description}"),
        console=console,
    ) as progress:
        task = progress.add_task("Analyzing document with AI...", total=None)
        await asyncio.sleep(1.5)  # Simulate processing
    
    # Mock extraction results with confidence scores
    extracted_fields = {
        "vendor_name": {
            "value": "CloudTech Solutions Inc.",
            "confidence": 0.95,
            "confidence_level": "high",
            "source": "invoice #INV-2024-0547",
            "reasoning": "Direct match in invoice header | Has company suffix"
        },
        "budget_requested": {
            "value": 375000.00,
            "confidence": 0.92,
            "confidence_level": "high",
            "source": "invoice #INV-2024-0547",
            "reasoning": "Clear total amount | Currency explicit | Matches sum of line items"
        },
        "cost_breakdown": {
            "value": {
                "Software License": 250000,
                "Implementation": 75000,
                "Training": 15000,
                "Support": 35000
            },
            "confidence": 0.88,
            "confidence_level": "high",
            "source": "invoice #INV-2024-0547",
            "reasoning": "All line items clearly identified"
        },
        "payback_roi": {
            "value": "35% operational cost reduction",
            "confidence": 0.72,
            "confidence_level": "medium",
            "source": "invoice #INV-2024-0547",
            "reasoning": "Found in invoice notes | Needs validation"
        },
        "timeline": {
            "value": "3 months",
            "confidence": 0.78,
            "confidence_level": "medium",
            "source": "invoice #INV-2024-0547",
            "reasoning": "Implementation timeline mentioned"
        },
        "payment_terms": {
            "value": "Net 30",
            "confidence": 0.94,
            "confidence_level": "high",
            "source": "invoice #INV-2024-0547",
            "reasoning": "Explicitly stated payment terms"
        }
    }
    
    # Display results in a beautiful table
    table = Table(
        title="🎯 Extracted Fields with Confidence Scores",
        box=box.ROUNDED,
        show_header=True,
        header_style="bold magenta"
    )
    
    table.add_column("Field", style="cyan", width=20)
    table.add_column("Value", style="white", width=30)
    table.add_column("Confidence", justify="center", width=25)
    table.add_column("Score", justify="center", width=8)
    table.add_column("Source", style="dim", width=20)
    
    for field, data in extracted_fields.items():
        confidence_bar = format_confidence_bar(data["confidence"])
        confidence_pct = f"{data['confidence']:.1%}"
        color = get_confidence_color(data["confidence"])
        
        # Format value based on type
        value = data["value"]
        if isinstance(value, dict):
            value = f"{len(value)} items"
        elif isinstance(value, float):
            value = f"${value:,.2f}"
        
        table.add_row(
            field.replace("_", " ").title(),
            str(value),
            confidence_bar,
            f"[{color}]{confidence_pct}[/{color}]",
            data["source"][:20]
        )
    
    console.print(table)
    
    # Show fields requiring review
    console.print("\n[bold yellow]⚠️  Fields Requiring Review:[/bold yellow]")
    for field, data in extracted_fields.items():
        if data["confidence"] < 0.8:
            console.print(
                f"  • {field.replace('_', ' ').title()}: "
                f"[yellow]{data['reasoning']}[/yellow]"
            )
    
    return extracted_fields


async def demo_multi_document_extraction():
    """Demonstrate extraction from multiple documents with confidence reconciliation"""
    
    console.print("\n[bold cyan]📚 Processing Multiple Documents...[/bold cyan]\n")
    
    documents = [
        {"name": "proposal.pdf", "type": "CapEx Proposal"},
        {"name": "quote_vendor.pdf", "type": "Vendor Quote"},
        {"name": "requirements.docx", "type": "Requirements Doc"}
    ]
    
    # Show document list
    for doc in documents:
        console.print(f"  📄 {doc['name']} ([dim]{doc['type']}[/dim])")
    
    console.print()
    
    # Simulate processing
    with Progress(
        SpinnerColumn(),
        TextColumn("[progress.description]{task.description}"),
        console=console,
    ) as progress:
        for doc in documents:
            task = progress.add_task(f"Processing {doc['name']}...", total=None)
            await asyncio.sleep(1)
            progress.remove_task(task)
    
    # Mock merged results with varying confidence
    merged_fields = {
        "name": {
            "value": "Cloud Infrastructure Modernization",
            "confidence": 0.91,
            "sources": ["proposal.pdf", "requirements.docx"],
            "consensus": "high"
        },
        "budget_requested": {
            "value": 525000.00,
            "confidence": 0.85,
            "sources": ["proposal.pdf", "quote_vendor.pdf"],
            "consensus": "medium",
            "alternatives": [
                {"value": 500000, "source": "requirements.docx", "confidence": 0.72}
            ]
        },
        "vendor_name": {
            "value": "TechCorp Global Solutions",
            "confidence": 0.93,
            "sources": ["quote_vendor.pdf"],
            "consensus": "high"
        },
        "description": {
            "value": "Complete cloud migration and infrastructure modernization project",
            "confidence": 0.87,
            "sources": ["proposal.pdf", "requirements.docx"],
            "consensus": "high"
        },
        "timeline": {
            "value": "6 months",
            "confidence": 0.68,
            "sources": ["proposal.pdf"],
            "consensus": "low",
            "alternatives": [
                {"value": "4-6 months", "source": "quote_vendor.pdf", "confidence": 0.62},
                {"value": "Q2-Q3 2024", "source": "requirements.docx", "confidence": 0.55}
            ]
        }
    }
    
    # Create comparison table
    table = Table(
        title="🔄 Multi-Document Extraction Results",
        box=box.DOUBLE_EDGE,
        show_header=True,
        header_style="bold blue"
    )
    
    table.add_column("Field", style="cyan", width=20)
    table.add_column("Selected Value", style="white", width=25)
    table.add_column("Confidence", justify="center", width=22)
    table.add_column("Consensus", justify="center", width=12)
    table.add_column("Sources", style="dim", width=25)
    
    for field, data in merged_fields.items():
        confidence_bar = format_confidence_bar(data["confidence"])
        
        # Format value
        value = data["value"]
        if isinstance(value, float):
            value = f"${value:,.2f}"
        
        # Format consensus with color
        consensus = data["consensus"]
        if consensus == "high":
            consensus_text = "[green]High ✓[/green]"
        elif consensus == "medium":
            consensus_text = "[yellow]Medium ⚡[/yellow]"
        else:
            consensus_text = "[red]Low ✗[/red]"
        
        # Format sources
        sources = ", ".join(data["sources"])
        if len(sources) > 25:
            sources = sources[:22] + "..."
        
        table.add_row(
            field.replace("_", " ").title(),
            str(value)[:25],
            confidence_bar,
            consensus_text,
            sources
        )
    
    console.print(table)
    
    # Show alternatives for low-consensus fields
    console.print("\n[bold yellow]🔍 Alternative Values Found:[/bold yellow]")
    for field, data in merged_fields.items():
        if "alternatives" in data and data["alternatives"]:
            console.print(f"\n  [cyan]{field.replace('_', ' ').title()}:[/cyan]")
            for alt in data["alternatives"]:
                conf_color = get_confidence_color(alt["confidence"])
                console.print(
                    f"    • {alt['value']} "
                    f"([{conf_color}]{alt['confidence']:.1%}[/{conf_color}] "
                    f"from {alt['source']})"
                )
    
    return merged_fields


async def demo_suggestions():
    """Demonstrate intelligent suggestions based on confidence analysis"""
    
    console.print("\n[bold cyan]💡 Generating Intelligent Suggestions...[/bold cyan]\n")
    
    suggestions = [
        {
            "type": "review_required",
            "priority": "high",
            "field": "timeline",
            "message": "Timeline has low consensus across documents",
            "action": "Please verify project timeline with vendor",
            "confidence_impact": "+15%"
        },
        {
            "type": "missing_field",
            "priority": "high",
            "field": "justification",
            "message": "Business justification not found in documents",
            "action": "Add business case and expected benefits",
            "confidence_impact": "+10%"
        },
        {
            "type": "business_rule",
            "priority": "medium",
            "field": "approval",
            "message": "Budget exceeds $500K threshold",
            "action": "Executive approval required - add sponsor",
            "confidence_impact": "N/A"
        },
        {
            "type": "enhancement",
            "priority": "low",
            "field": "roi_calculation",
            "message": "ROI data found but not calculated",
            "action": "Auto-calculate ROI from cost savings data",
            "confidence_impact": "+8%"
        }
    ]
    
    # Create suggestions panel
    for suggestion in suggestions:
        # Determine icon and color based on priority
        if suggestion["priority"] == "high":
            icon = "🔴"
            color = "red"
        elif suggestion["priority"] == "medium":
            icon = "🟡"
            color = "yellow"
        else:
            icon = "🟢"
            color = "green"
        
        # Create styled message
        title = f"{icon} {suggestion['field'].replace('_', ' ').title()}"
        
        content = f"[white]{suggestion['message']}[/white]\n\n"
        content += f"[bold]Action:[/bold] {suggestion['action']}\n"
        if suggestion["confidence_impact"] != "N/A":
            content += f"[bold]Confidence Impact:[/bold] [green]{suggestion['confidence_impact']}[/green]"
        
        panel = Panel(
            content,
            title=title,
            title_align="left",
            border_style=color,
            padding=(0, 1)
        )
        
        console.print(panel)
        await asyncio.sleep(0.5)  # Animate appearance


async def demo_confidence_summary():
    """Show overall confidence summary and metrics"""
    
    console.print("\n[bold cyan]📊 Confidence Summary[/bold cyan]\n")
    
    # Overall metrics
    metrics = {
        "Overall Confidence": 0.81,
        "High Confidence Fields": 8,
        "Medium Confidence Fields": 3,
        "Low Confidence Fields": 2,
        "Fields Requiring Review": 3,
        "Documents Processed": 3,
        "Processing Time": "2.3 seconds"
    }
    
    # Create summary table
    table = Table(box=box.SIMPLE, show_header=False)
    table.add_column("Metric", style="cyan", width=25)
    table.add_column("Value", style="white", width=30)
    
    for metric, value in metrics.items():
        if metric == "Overall Confidence":
            confidence_bar = format_confidence_bar(value)
            value_text = f"{confidence_bar}  {value:.1%}"
        elif isinstance(value, int):
            value_text = str(value)
        else:
            value_text = value
        
        table.add_row(metric, value_text)
    
    console.print(table)
    
    # Confidence distribution chart
    console.print("\n[bold]Confidence Distribution:[/bold]")
    console.print("  High  (>80%): " + "[green]████████[/green]" + " 62%")
    console.print("  Med (50-80%): " + "[yellow]████[/yellow]" + " 23%")
    console.print("  Low  (20-50%): " + "[red]██[/red]" + " 15%")
    
    # Final score panel
    overall_score = 0.81
    score_color = get_confidence_color(overall_score)
    
    final_panel = Panel(
        f"[{score_color}][bold]Overall Extraction Confidence: {overall_score:.1%}[/bold][/{score_color}]\n\n"
        f"[white]The extraction quality is [bold]{score_color}]GOOD[/{score_color}][/bold] "
        f"with [bold]3 fields[/bold] requiring manual review.[/white]\n\n"
        f"[dim]Estimated time saved: 15 minutes[/dim]",
        title="✨ Final Assessment",
        border_style=score_color,
        padding=(1, 2)
    )
    
    console.print("\n")
    console.print(final_panel)


async def main():
    """Run the complete demo"""
    
    # Title screen
    console.print("\n" + "="*60)
    console.print("[bold magenta]     CapEx Autofill with Confidence Scores Demo[/bold magenta]")
    console.print("[dim]     Intelligent Document Extraction & Field Validation[/dim]")
    console.print("="*60 + "\n")
    
    await asyncio.sleep(1)
    
    # Run demo stages
    try:
        # Stage 1: Single document extraction
        console.rule("[bold]Stage 1: Invoice Document Extraction[/bold]")
        invoice_fields = await demo_invoice_extraction()
        await asyncio.sleep(2)
        
        # Stage 2: Multi-document reconciliation
        console.rule("[bold]Stage 2: Multi-Document Analysis[/bold]")
        merged_fields = await demo_multi_document_extraction()
        await asyncio.sleep(2)
        
        # Stage 3: Intelligent suggestions
        console.rule("[bold]Stage 3: Intelligent Suggestions[/bold]")
        await demo_suggestions()
        await asyncio.sleep(2)
        
        # Stage 4: Confidence summary
        console.rule("[bold]Stage 4: Confidence Analysis[/bold]")
        await demo_confidence_summary()
        
        # Success message
        console.print("\n[bold green]✅ Demo Complete![/bold green]")
        console.print("[dim]The system successfully extracted and validated data from multiple documents[/dim]")
        console.print("[dim]with detailed confidence scores for each field.[/dim]\n")
        
    except Exception as e:
        console.print(f"\n[bold red]❌ Error: {str(e)}[/bold red]")
        raise


if __name__ == "__main__":
    try:
        asyncio.run(main())
    except KeyboardInterrupt:
        console.print("\n[yellow]Demo interrupted by user[/yellow]")
    except Exception as e:
        console.print(f"\n[red]Demo failed: {str(e)}[/red]")