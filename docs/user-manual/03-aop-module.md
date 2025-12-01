# Chapter 3: Annual Operating Plan (AOP) Module

This chapter covers the AOP module, which manages budgeted projects and multi-year budget allocations.

---

## 3.1 Understanding AOP

### What is the Annual Operating Plan?

The Annual Operating Plan (AOP) is your organization's approved capital expenditure budget for the fiscal year. It includes:

- **Planned projects** - Capital investments approved for the year
- **Budget allocations** - Funding assigned to each project
- **Multi-year planning** - Projects spanning multiple fiscal years
- **Department assignments** - Budget ownership by department

### AOP Projects vs CapEx Proposals

| Item | AOP Project | CapEx Proposal |
|------|-------------|----------------|
| **Purpose** | Budget planning and allocation | Request to spend from budget |
| **Created by** | Finance/Admin via upload | End users |
| **Timing** | Annual planning cycle | Throughout the year |
| **Status** | Active budget pool | Individual requests |
| **Relationship** | Parent | Child (linked to AOP project) |

> **Analogy:** Think of AOP projects as "budget buckets" and proposals as "requests to take money from those buckets."

### Fiscal Year Structure

The system uses fiscal years for budget planning:

| Term | Example (India) | Description |
|------|-----------------|-------------|
| **FY2025** | Apr 2025 - Mar 2026 | Current fiscal year |
| **FY2026** | Apr 2026 - Mar 2027 | Next fiscal year |

> **Note:** Your organization may use a different fiscal year calendar (e.g., Jan-Dec).

---

## 3.2 Viewing AOP Projects

### Accessing the AOP Module

Navigate to **AOP** in the main menu.

[Screenshot: AOP project list]

### AOP Project List

The list shows all approved AOP projects with key information:

| Column | Description |
|--------|-------------|
| **Project No.** | Unique identifier (auto-generated) |
| **Name** | Project title |
| **Department** | Owning department |
| **Type** | Project type (Growth, Maintenance, etc.) |
| **Total Budget** | Sum of all year allocations |
| **Available** | Budget available for new proposals |
| **Status** | Active, Completed, Cancelled |

### Filtering Projects

Use filters to find specific projects:

| Filter | Options |
|--------|---------|
| **Fiscal Year** | FY2024, FY2025, FY2026, etc. |
| **Department** | Filter by department |
| **Status** | Draft, Active, Completed, Archived |
| **Type** | Growth, Maintenance, Replacement, etc. |
| **Priority** | Low, Medium, High, Critical |
| **Search** | Search by name or project number |

### Default Fiscal Year Filter

By default, the list shows projects for the **current fiscal year**. Toggle this setting to see all years or specific years.

---

## 3.3 AOP Project Details

Click on any project to view full details:

[Screenshot: Project detail page]

### Basic Information

| Field | Description |
|-------|-------------|
| **Project No.** | Unique identifier |
| **Name** | Project title |
| **Description** | Detailed project description |
| **Department** | Owning department |
| **Type** | Growth, Maintenance, Replacement, Compliance, etc. |
| **Nature** | Infrastructure, Software, Equipment, etc. |
| **Priority** | Low, Medium, High, Critical |
| **Category** | Custom category classification |
| **Location** | Physical location or site |
| **Status** | Current project status |

### Year-Wise Budget Breakdown

Each project has budget allocations across fiscal years:

[Screenshot: Year-wise budget table]

| Year | Planned | Actuals | Allocated | Reserved | Available |
|------|---------|---------|-----------|----------|-----------|
| FY2025 | ₹50L | ₹10L | ₹25L | ₹5L | ₹20L |
| FY2026 | ₹30L | ₹0 | ₹0 | ₹10L | ₹20L |

### Understanding Budget Fields

| Field | Description | Source |
|-------|-------------|--------|
| **Planned** | Original budget allocation | From AOP upload |
| **Actuals Till Date** | Actual spending to date | Updated periodically |
| **Estimate** | Estimated remaining spend | From AOP upload |
| **Allocated** | Budget committed to approved proposals | System-calculated |
| **Reserved** | Budget held by pending proposals | System-calculated |
| **Available** | Budget available for new proposals | Planned - Allocated - Reserved |

### Budget Calculation Formula

```
Available Budget = Planned - Allocated - Reserved
```

> **Note:** Actuals do not affect Available Budget calculation. Actuals are tracked separately for reporting purposes.

---

## 3.4 Budget Tracking

### How Budget is Affected by Proposals

```
1. Proposal Created (Draft)
   → No budget impact

2. Proposal Submitted
   → Reserved Amount increases
   → Available Amount decreases

3. Proposal Approved
   → Reserved Amount decreases
   → Allocated Amount increases
   → Available Amount stays same

4. Proposal Rejected
   → Reserved Amount decreases
   → Available Amount increases (budget freed)
```

### Budget Status Indicators

| Status | Visual | Meaning |
|--------|--------|---------|
| **Healthy** | 🟢 Green | > 20% available |
| **Warning** | 🟡 Yellow | 5-20% available |
| **Critical** | 🔴 Red | < 5% available |
| **Exhausted** | ⚫ Black | No available budget |

### Viewing Budget Impact

When viewing a project, you can see:
- Total budget summary
- Year-wise breakdown
- Linked proposals (approved and pending)
- Historical spending trends

---

## 3.5 Uploading AOP Data (Administrator)

### Overview

Administrators can upload AOP projects from Excel or CSV files.

[Screenshot: Upload interface]

### Preparing Your Excel File

Create an Excel file with the following columns:

| Column | Required | Example |
|--------|----------|---------|
| **Project Name** | Yes | "Server Infrastructure Upgrade" |
| **Department** | Yes | "IT Department" |
| **Type** | No | "Growth" |
| **Nature** | No | "Infrastructure" |
| **Priority** | No | "High" |
| **Location** | No | "Mumbai HQ" |
| **FY2025 Budget** | Yes | 5000000 (in rupees) |
| **FY2026 Budget** | No | 3000000 |

### Column Name Flexibility

The system recognizes various column name formats:

| Standard Name | Also Recognized |
|---------------|-----------------|
| Project Name | Name, Title, Project |
| Department | Dept, Division |
| FY2025 Budget | Budget 2025, Planned 2025, 2025 Budget |
| Priority | Urgency, Importance |

### Upload Process

1. Navigate to **AOP > Upload**
2. Click **"Select File"** and choose your Excel/CSV file
3. The system previews the data
4. Map columns (if not auto-detected)
5. Review validation messages
6. Click **"Upload"** to import

[Screenshot: Column mapping interface]

### Handling Upload Errors

Common errors and solutions:

| Error | Cause | Solution |
|-------|-------|----------|
| "Department not found" | Invalid department name | Use exact department names from system |
| "Invalid amount format" | Non-numeric value | Ensure budget columns contain numbers only |
| "Duplicate project" | Same name exists | Update existing or use unique name |
| "Missing required field" | Empty required column | Fill in all required fields |

### Upload History

View past uploads at **AOP > Upload History**:
- Upload date and time
- File name
- Records processed/failed
- Error details (if any)

---

## 3.6 Budget Units and Currency

### Understanding Budget Units

AOP budgets can be entered in different units:

| Unit | Multiplier | Example |
|------|------------|---------|
| **Absolute** | 1 | 5000000 = ₹50,00,000 |
| **Lakhs (L)** | 100,000 | 50 = ₹50,00,000 |
| **Crores (Cr)** | 10,000,000 | 0.5 = ₹50,00,000 |

### Setting Upload Unit

When uploading, specify the unit used in your Excel file:
- **Lakhs** - Most common for Indian organizations
- **Crores** - For large budgets
- **Absolute** - Raw rupee values

> **Note:** The system stores all values in absolute amounts internally and converts for display.

### Display Formatting

Budgets are displayed with appropriate formatting:
- ₹50.0L (50 Lakhs)
- ₹1.25Cr (1.25 Crores)
- ₹5,00,000 (Absolute format)

---

## 3.7 Linking Proposals to AOP Projects

### Why Link to AOP?

When creating a **Budgeted** proposal, you must link it to an AOP project:
- Draws budget from that project's allocation
- Ensures spending is within planned limits
- Enables proper budget tracking

### Selecting an AOP Project

When creating a proposal:
1. Choose **Category: Budgeted**
2. Select an AOP project from the dropdown
3. The system shows available budget
4. Your proposal amount must be ≤ available budget

[Screenshot: AOP project selection in proposal form]

### What If Budget is Insufficient?

If your proposal amount exceeds available budget:
- System prompts for **Cross-Utilization**
- You can request budget from other projects
- Requires additional approvals

See [Chapter 4: Cross-Utilization](./04-proposals.md#46-cross-utilization) for details.

---

## 3.8 AOP Reports and Analytics

### Budget Summary Report

View organization-wide budget status:
- Total planned vs utilized
- Department-wise breakdown
- Fiscal year comparison

[Screenshot: Budget summary report]

### Project Status Report

Track project completion and spending:
- Active projects count
- Budget utilization rate
- Spending velocity

### Export Options

Export AOP data for external analysis:
- Excel export
- PDF summary
- CSV data dump

---

## 3.9 Multi-Year Projects

### Understanding Multi-Year Budgets

Projects can span multiple fiscal years:

```
Project: "Data Center Expansion"
├── FY2025: ₹100L (Planning & Design)
├── FY2026: ₹500L (Construction)
└── FY2027: ₹200L (Equipment & Commissioning)
    Total: ₹800L
```

### Year-Specific Proposals

When creating proposals for multi-year projects:
- Select the specific fiscal year for the expenditure
- Budget is drawn from that year's allocation
- Each year has independent available balance

### Viewing Multi-Year Summary

On the project detail page:
- Total budget across all years
- Year-wise breakdown
- Progress indicators per year

---

## 3.10 Best Practices for AOP Management

### For Finance Administrators

1. **Plan Early** - Upload AOP before fiscal year starts
2. **Validate Data** - Check department names and amounts before upload
3. **Use Consistent Naming** - Standardize project names across years
4. **Document Categories** - Define and communicate project types/categories

### For Department Heads

1. **Monitor Regularly** - Track budget utilization weekly
2. **Plan Proposals** - Align proposal timing with budget availability
3. **Flag Overruns Early** - Report potential overruns before they occur
4. **Utilize Fully** - Submit proposals before year-end to avoid lapsing

### For End Users

1. **Check Before Creating** - Verify budget availability before starting proposal
2. **Select Correct Year** - Match proposal fiscal year to expenditure timing
3. **Link Appropriately** - Choose the most relevant AOP project

---

## Summary

You should now be able to:
- ✅ Understand what AOP is and how it relates to proposals
- ✅ View and filter AOP projects
- ✅ Read project details and budget breakdowns
- ✅ Understand how budget is tracked (planned, allocated, reserved, available)
- ✅ Upload AOP data from Excel (if administrator)
- ✅ Link proposals to appropriate AOP projects
- ✅ Work with multi-year project budgets

---

[← Back to Dashboard](./02-dashboard.md) | [Next: Proposals →](./04-proposals.md)
