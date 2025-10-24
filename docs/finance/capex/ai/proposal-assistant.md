# Smart Proposal Assistant

**Feature Category:** Intelligent Assistance & Automation
**Priority:** High
**Complexity:** Medium
**Estimated Timeline:** 2-3 weeks

---

## Overview

The Smart Proposal Assistant helps users create complete, accurate, and well-informed CapEx proposals by providing intelligent suggestions, completeness scoring, similar proposal recommendations, and budget impact predictions.

---

## 🎯 Business Value

### Problems Solved
1. **Incomplete Proposals:** 40% of proposals missing critical information
2. **Inconsistent Quality:** Proposal quality varies widely by user
3. **No Historical Context:** Users don't know if similar projects exist
4. **Budget Uncertainty:** Unclear budget impact until approval stage
5. **Category Confusion:** Users unsure which category/department to use

### Expected Benefits
- ⏱️ **50% Faster Proposal Creation:** From 30 minutes → 15 minutes
- ✅ **95% Completeness Rate:** Guided process ensures all fields filled
- 🔍 **Instant Historical Context:** Find similar proposals in seconds
- 💰 **Accurate Budget Impact:** Real-time budget availability checks
- 📈 **Higher Approval Rate:** Well-prepared proposals approved 30% faster

---

## 🏗️ Architecture

```
┌─────────────────────────────────────────────────────────┐
│              Smart Proposal Assistant UI                 │
│  (Real-time guidance as user fills proposal form)       │
└─────────────────────────────────────────────────────────┘
                           ↓
┌─────────────────────────────────────────────────────────┐
│            Proposal Assistant Service                    │
│                                                          │
│  ┌──────────────┐  ┌──────────────┐  ┌──────────────┐ │
│  │ Completeness │  │   Similar    │  │   Budget     │ │
│  │   Scorer     │→ │   Proposal   │→ │   Impact     │ │
│  │              │  │    Finder    │  │  Predictor   │ │
│  └──────────────┘  └──────────────┘  └──────────────┘ │
│         ↓                  ↓                  ↓         │
│  ┌──────────────┐  ┌──────────────┐  ┌──────────────┐ │
│  │   Missing    │  │  Embeddings  │  │   Category   │ │
│  │    Field     │  │  & Semantic  │  │  Suggestion  │ │
│  │   Detector   │  │    Search    │  │    Engine    │ │
│  └──────────────┘  └──────────────┘  └──────────────┘ │
└─────────────────────────────────────────────────────────┘
                           ↓
┌─────────────────────────────────────────────────────────┐
│           Vector Database (Pinecone)                     │
│  • Proposal embeddings for semantic similarity          │
│  • Historical proposal search                            │
└─────────────────────────────────────────────────────────┘
```

---

## 🔧 Key Features

### 1. Completeness Scoring

**Purpose:** Real-time scoring of proposal completeness

**Score Calculation:**
```python
Completeness Score = (
    Required Fields Weight (40%) +
    Optional Fields Weight (30%) +
    Documentation Weight (20%) +
    Detail Quality Weight (10%)
) × 100
```

**Scoring Criteria:**

| Category | Weight | Criteria |
|----------|--------|----------|
| **Required Fields** | 40% | Title, amount, department, category, justification |
| **Optional Fields** | 30% | Vendor, expected delivery, payment terms, ROI |
| **Documentation** | 20% | Attachments (invoice, quote, specs) |
| **Detail Quality** | 10% | Description length, justification detail |

**UI Display:**
```
Proposal Completeness: 78% ⚠️

Missing:
✗ Vendor Information (10 points)
✗ Expected Delivery Date (8 points)
✗ Supporting Documents (15 points)

Completed:
✓ Title & Description (15 points)
✓ Amount & Category (20 points)
✓ Department Assignment (15 points)
✓ Justification (15 points)
```

---

### 2. Similar Proposal Finder

**Purpose:** Find historically similar proposals for reference

**Similarity Algorithm:**
- **Semantic Search:** Use embeddings to find similar descriptions
- **Category Matching:** Same or related categories
- **Amount Range:** Within ±30% of current proposal
- **Department:** Same or related departments

**Ranking Factors:**
1. **Semantic Similarity (50%)** - Description/title similarity
2. **Category Match (20%)** - Exact or related category
3. **Amount Proximity (15%)** - Similar budget range
4. **Recency (10%)** - More recent = higher rank
5. **Approval Status (5%)** - Approved proposals ranked higher

**API Response:**
```json
{
  "similar_proposals": [
    {
      "id": "proposal-uuid-1",
      "title": "Dell PowerEdge R750 Servers for IT Infrastructure",
      "amount": 120000,
      "category": "IT Equipment",
      "department": "IT Department",
      "status": "APPROVED",
      "submitted_date": "2024-11-15",
      "similarity_score": 0.92,
      "similarity_reasons": [
        "Similar equipment type (servers)",
        "Same vendor (Dell)",
        "Similar budget range (₹120K vs ₹125K)"
      ],
      "lessons_learned": "Vendor offered 5% discount for bulk order",
      "approval_time_days": 7
    }
  ]
}
```

---

### 3. Missing Field Detection

**Purpose:** Proactive alerts for incomplete proposals

**Detection Logic:**

```python
class MissingFieldDetector:
    def detect_missing_fields(self, proposal: Proposal) -> List[MissingField]:
        """
        Detect missing or incomplete fields based on proposal type and amount.
        """
        missing = []

        # Required for all proposals
        if not proposal.title or len(proposal.title) < 10:
            missing.append(MissingField(
                field="title",
                severity="high",
                message="Title too short. Provide descriptive title (min 10 chars)",
                impact_score=-15
            ))

        # Amount-based rules
        if proposal.amount > 100000:
            if not proposal.vendor_name:
                missing.append(MissingField(
                    field="vendor_name",
                    severity="high",
                    message="Vendor required for proposals over ₹1L",
                    impact_score=-10
                ))

            if not proposal.attachments:
                missing.append(MissingField(
                    field="attachments",
                    severity="medium",
                    message="Quote/invoice recommended for large purchases",
                    impact_score=-15
                ))

        # Category-based rules
        if proposal.category in ["IT Equipment", "Software"]:
            if not proposal.expected_delivery_date:
                missing.append(MissingField(
                    field="expected_delivery_date",
                    severity="medium",
                    message="Delivery timeline important for IT purchases",
                    impact_score=-8
                ))

        return missing
```

---

### 4. Budget Impact Prediction

**Purpose:** Real-time budget availability and impact analysis

**Calculations:**

```python
class BudgetImpactPredictor:
    async def predict_impact(
        self,
        proposal: ProposalDraft,
        account_id: UUID
    ) -> BudgetImpact:
        """
        Predict budget impact of proposal.
        """
        # Get department budget
        dept_budget = await self.get_department_budget(
            proposal.department_id,
            proposal.fiscal_year
        )

        # Check available budget
        available = dept_budget.total_budget - dept_budget.committed_amount

        # Calculate impact
        impact_percentage = (proposal.amount / dept_budget.total_budget) * 100

        # Predict approval likelihood based on budget
        if proposal.amount <= available:
            if impact_percentage < 10:
                likelihood = "high"
                message = "Minimal budget impact, likely quick approval"
            elif impact_percentage < 30:
                likelihood = "medium"
                message = "Moderate budget impact, standard approval process"
            else:
                likelihood = "medium"
                message = "Significant budget impact, may require senior approval"
        else:
            likelihood = "low"
            message = "Exceeds available budget, may need budget reallocation"

        return BudgetImpact(
            available_budget=available,
            proposal_amount=proposal.amount,
            remaining_after_approval=available - proposal.amount,
            impact_percentage=impact_percentage,
            approval_likelihood=likelihood,
            message=message,
            similar_approved_amounts=[115000, 130000, 98000],  # Historical data
            recommended_actions=self._get_recommendations(...)
        )
```

**UI Display:**
```
Budget Impact Analysis

Department: IT Department
Available Budget: ₹2,500,000
Proposal Amount: ₹125,000
Impact: 5% of total budget

✓ Budget Available
✓ Within department spending pattern
✓ Similar proposals approved recently

Approval Likelihood: HIGH (85%)
Estimated Approval Time: 5-7 days

Recommendations:
• Submit before month-end for faster processing
• Similar proposals approved in 6 days on average
```

---

### 5. Smart Category & Department Suggestion

**Purpose:** Auto-suggest appropriate category and department

**Suggestion Logic:**

```python
class CategorySuggestionEngine:
    async def suggest_category(
        self,
        title: str,
        description: str,
        amount: float
    ) -> List[CategorySuggestion]:
        """
        Suggest categories based on proposal content.
        """
        # Generate embedding for proposal text
        text = f"{title} {description}"
        embedding = await self.get_embedding(text)

        # Semantic search in historical proposals
        similar = await self.vector_db.search(
            embedding=embedding,
            top_k=20,
            filter={"status": "APPROVED"}
        )

        # Aggregate categories from similar proposals
        category_counts = Counter(p.category for p in similar)

        # Keyword-based hints
        keywords = {
            "server|hardware|equipment": "IT Equipment",
            "software|license|subscription": "Software",
            "vehicle|car|truck": "Vehicles",
            "furniture|desk|chair": "Office Furniture",
            "construction|renovation|building": "Facilities"
        }

        suggestions = []
        for pattern, category in keywords.items():
            if re.search(pattern, text, re.IGNORECASE):
                suggestions.append(CategorySuggestion(
                    category=category,
                    confidence=0.85,
                    reason="Keyword match"
                ))

        # Add semantic suggestions
        for category, count in category_counts.most_common(3):
            suggestions.append(CategorySuggestion(
                category=category,
                confidence=count / len(similar),
                reason=f"{count} similar proposals in this category"
            ))

        return sorted(suggestions, key=lambda x: x.confidence, reverse=True)
```

**UI Display:**
```
Suggested Categories (based on description):

🎯 IT Equipment (92% confidence)
   → 15 similar proposals in this category
   → Keywords: "server", "hardware", "Dell"

📊 Infrastructure (78% confidence)
   → 8 similar proposals in this category
   → Related to IT Equipment

💼 Office Equipment (45% confidence)
   → General equipment category
```

---

### 6. ROI Calculator Assistant

**Purpose:** Help users calculate and justify ROI

**Calculator:**

```python
class ROICalculator:
    def calculate_roi(
        self,
        investment_amount: float,
        annual_savings: float = 0,
        annual_revenue: float = 0,
        years: int = 3,
        additional_costs: float = 0
    ) -> ROIAnalysis:
        """
        Calculate ROI metrics for proposal.
        """
        total_benefit = (annual_savings + annual_revenue) * years
        total_cost = investment_amount + (additional_costs * years)
        net_benefit = total_benefit - total_cost

        roi_percentage = (net_benefit / total_cost) * 100 if total_cost > 0 else 0

        # Payback period
        if annual_savings + annual_revenue > 0:
            payback_years = investment_amount / (annual_savings + annual_revenue)
        else:
            payback_years = None

        return ROIAnalysis(
            investment_amount=investment_amount,
            total_benefit=total_benefit,
            total_cost=total_cost,
            net_benefit=net_benefit,
            roi_percentage=roi_percentage,
            payback_period_years=payback_years,
            npv=self._calculate_npv(...),
            recommendation=self._get_recommendation(roi_percentage)
        )
```

**UI Widget:**
```
ROI Calculator

Investment: ₹125,000
Annual Savings: ₹50,000
Project Duration: 3 years

Results:
✓ ROI: 20%
✓ Payback Period: 2.5 years
✓ Net Benefit: ₹25,000

Recommendation: APPROVE
This investment will pay for itself in 2.5 years.
```

---

## 💻 API Design

### POST /api/v1/finance/proposals/assist/score

Get completeness score for proposal draft.

**Request:**
```json
{
  "title": "Dell PowerEdge R750 Servers",
  "description": "Purchase 2 servers for data center expansion",
  "amount": 125000,
  "currency": "INR",
  "category": "IT Equipment",
  "department_id": "dept-uuid",
  "justification": "Current servers at 90% capacity",
  "vendor_name": "Dell Technologies",
  "attachments": []
}
```

**Response:**
```json
{
  "success": true,
  "data": {
    "completeness_score": 78,
    "grade": "B",
    "missing_fields": [
      {
        "field": "expected_delivery_date",
        "severity": "medium",
        "message": "Add expected delivery date for timeline clarity",
        "impact_score": -8
      },
      {
        "field": "attachments",
        "severity": "medium",
        "message": "Attach vendor quote or invoice for verification",
        "impact_score": -15
      }
    ],
    "completed_sections": {
      "basic_info": 100,
      "financial_details": 90,
      "justification": 85,
      "documentation": 40
    },
    "recommendations": [
      "Add vendor quote to increase approval likelihood by 25%",
      "Specify delivery date for better project planning"
    ]
  }
}
```

---

### GET /api/v1/finance/proposals/assist/similar

Find similar historical proposals.

**Query Parameters:**
- `title` (string) - Proposal title
- `description` (string) - Proposal description
- `amount` (number) - Proposal amount
- `category` (string, optional) - Category filter
- `department_id` (uuid, optional) - Department filter
- `limit` (number, default: 5) - Max results

**Response:**
```json
{
  "success": true,
  "data": {
    "similar_proposals": [
      {
        "id": "uuid",
        "title": "Dell PowerEdge R750 Servers for IT Infrastructure",
        "amount": 120000,
        "currency": "INR",
        "category": "IT Equipment",
        "department": "IT Department",
        "status": "APPROVED",
        "submitted_date": "2024-11-15",
        "approved_date": "2024-11-22",
        "approval_time_days": 7,
        "similarity_score": 0.92,
        "similarity_factors": {
          "semantic": 0.94,
          "category": 1.0,
          "amount": 0.96,
          "department": 1.0
        },
        "key_insights": [
          "Vendor offered 5% bulk discount",
          "Approved within 7 days",
          "Finance Director approved directly"
        ]
      }
    ],
    "total_found": 12,
    "search_metadata": {
      "embedding_generated": true,
      "vector_search_time_ms": 45,
      "filters_applied": ["category", "amount_range"]
    }
  }
}
```

---

### POST /api/v1/finance/proposals/assist/budget-impact

Analyze budget impact of proposal.

**Request:**
```json
{
  "amount": 125000,
  "currency": "INR",
  "department_id": "dept-uuid",
  "category": "IT Equipment",
  "fiscal_year": 2025
}
```

**Response:**
```json
{
  "success": true,
  "data": {
    "department_budget": {
      "total_budget": 2500000,
      "committed_amount": 1800000,
      "spent_amount": 1500000,
      "available_budget": 700000
    },
    "proposal_impact": {
      "amount": 125000,
      "percentage_of_total": 5.0,
      "percentage_of_available": 17.9,
      "remaining_after_approval": 575000
    },
    "approval_prediction": {
      "likelihood": "high",
      "confidence": 0.85,
      "estimated_approval_time_days": 6,
      "factors": [
        "Amount within available budget",
        "Less than 10% of total budget",
        "Similar proposals approved in 5-7 days"
      ]
    },
    "historical_context": {
      "similar_approved_count": 8,
      "average_approval_time_days": 6.2,
      "approval_rate": 0.89,
      "average_amount": 115000
    },
    "recommendations": [
      "Submit before March 31 (fiscal year end)",
      "Include vendor quote to expedite review",
      "Highlight capacity issue in justification"
    ]
  }
}
```

---

### POST /api/v1/finance/proposals/assist/suggest-category

Get category and department suggestions.

**Request:**
```json
{
  "title": "Dell PowerEdge R750 Servers",
  "description": "Purchase 2 high-performance servers for data center to handle increased load",
  "amount": 125000
}
```

**Response:**
```json
{
  "success": true,
  "data": {
    "category_suggestions": [
      {
        "category": "IT Equipment",
        "confidence": 0.92,
        "reason": "Keyword match + 15 similar proposals",
        "historical_count": 15,
        "average_amount": 110000
      },
      {
        "category": "Infrastructure",
        "confidence": 0.78,
        "reason": "Related category, 8 similar proposals",
        "historical_count": 8,
        "average_amount": 150000
      }
    ],
    "department_suggestions": [
      {
        "department_id": "it-dept-uuid",
        "department_name": "IT Department",
        "confidence": 0.95,
        "reason": "Equipment type matches department scope",
        "historical_purchases": 22
      },
      {
        "department_id": "ops-dept-uuid",
        "department_name": "Operations",
        "confidence": 0.65,
        "reason": "Infrastructure-related purchases",
        "historical_purchases": 5
      }
    ]
  }
}
```

---

## 🧠 LLM Prompts

### Proposal Quality Analysis Prompt

```
You are a financial proposal analyst. Analyze the following CapEx proposal and provide constructive feedback.

PROPOSAL:
Title: {title}
Description: {description}
Amount: {currency} {amount}
Category: {category}
Department: {department}
Justification: {justification}

Analyze the proposal and provide:
1. Strengths (what's done well)
2. Weaknesses (what's missing or unclear)
3. Specific recommendations to improve
4. Red flags (if any)

Format as JSON:
{
  "strengths": ["string"],
  "weaknesses": ["string"],
  "recommendations": ["string"],
  "red_flags": ["string"],
  "overall_quality": "high|medium|low"
}
```

---

### Similar Proposal Insights Prompt

```
Compare the following current proposal with a similar historical proposal and extract insights.

CURRENT PROPOSAL:
{current_proposal}

SIMILAR HISTORICAL PROPOSAL:
{historical_proposal}

Extract:
1. Key similarities
2. Important differences
3. Lessons learned from the historical proposal
4. Recommendations for current proposal based on historical outcome

Return JSON:
{
  "similarities": ["string"],
  "differences": ["string"],
  "lessons_learned": ["string"],
  "recommendations": ["string"]
}
```

---

## 🎯 Use Cases

### Use Case 1: New User Creating First Proposal

**Scenario:** Junior engineer creating first CapEx proposal for office equipment.

**Flow:**
1. User starts new proposal
2. Types title: "Office Chairs"
3. **Assistant suggests:**
   - Category: "Office Furniture" (95% confidence)
   - Department: "Operations" (based on user profile)
4. User enters amount: ₹50,000
5. **Assistant shows:**
   - Completeness: 35% (missing description, justification)
   - Budget impact: 2% of department budget ✓
6. User adds description
7. **Assistant finds similar proposals:**
   - "Ergonomic Office Chairs - 20 units" (approved)
   - Shows: vendor used, approval time (3 days)
8. User completes proposal with guidance
9. Final completeness: 92%
10. Submission takes 15 min vs usual 30 min

---

### Use Case 2: Large Equipment Purchase

**Scenario:** IT Manager proposing $250K server infrastructure.

**Flow:**
1. User creates proposal: "Data Center Expansion - Server Infrastructure"
2. Amount: ₹12,500,000
3. **Assistant alerts:**
   - ⚠️ Large purchase requires detailed justification
   - ⚠️ Vendor quote required (mandatory for >₹1M)
   - ⚠️ Expected delivery date needed
4. **Budget impact shown:**
   - 50% of available budget
   - Approval likelihood: Medium
   - Requires VP approval (automatic routing)
5. **Similar proposals found:**
   - "Server Upgrade 2024" - ₹10M (approved in 14 days)
   - Key insight: "Include TCO analysis" - helped approval
6. User adds TCO analysis based on insight
7. Uploads vendor quote
8. Completeness: 95%
9. Proposal submitted with high confidence

---

### Use Case 3: Budget Allocation Conflict

**Scenario:** Department has ₹100K available, proposal is ₹150K.

**Flow:**
1. User creates ₹150K proposal
2. **Assistant shows budget impact:**
   - ⚠️ Exceeds available budget by ₹50K
   - Current available: ₹100K
   - Committed: ₹400K of ₹500K total
3. **Recommendations provided:**
   - Option 1: Reduce scope to ₹100K
   - Option 2: Request budget reallocation
   - Option 3: Split into 2 fiscal years
4. **Similar approved proposals shown:**
   - "Phased Server Purchase" - Split over 2 years
5. User decides to split purchase
6. Creates Phase 1 proposal: ₹100K (current FY)
7. Notes Phase 2: ₹50K (next FY)
8. Proposal approved

---

## 📈 Performance Metrics

### Target KPIs

| Metric | Target | Measurement |
|--------|--------|-------------|
| **Proposal Completeness** | 90%+ | Average completeness score |
| **Time to Create** | <15 min | From start to submit |
| **First-Time Approval Rate** | 85%+ | Approved without revisions |
| **User Satisfaction** | 4.5/5 | Post-submission survey |
| **Feature Adoption** | 70%+ | Users using assistant features |

---

## 🛠️ Implementation Steps

### Phase 1: Completeness Scoring (Week 1)
- [ ] Define scoring criteria and weights
- [ ] Implement MissingFieldDetector
- [ ] Create scoring algorithm
- [ ] Build real-time score UI component
- [ ] Test with sample proposals

### Phase 2: Similar Proposal Search (Week 1-2)
- [ ] Generate embeddings for existing proposals
- [ ] Store embeddings in Pinecone
- [ ] Implement semantic search
- [ ] Create similarity ranking algorithm
- [ ] Build similar proposals UI

### Phase 3: Budget Impact Analysis (Week 2)
- [ ] Integrate with budget service
- [ ] Implement impact calculator
- [ ] Create approval likelihood model
- [ ] Build budget impact UI widget
- [ ] Test accuracy with historical data

### Phase 4: Smart Suggestions (Week 2-3)
- [ ] Build category suggestion engine
- [ ] Implement department suggestion
- [ ] Create ROI calculator
- [ ] Add auto-fill capabilities
- [ ] Test suggestion accuracy

### Phase 5: Integration & Testing (Week 3)
- [ ] Integrate all features into proposal form
- [ ] End-to-end testing
- [ ] User acceptance testing
- [ ] Performance optimization
- [ ] Documentation

---

## 📚 Related Documentation

- [Document Intelligence](./document-intelligence.md) - Extracts data for proposals
- [Intelligent Insights](./intelligent-insights.md) - Analyzes proposal patterns
- [Approval Intelligence](./approval-intelligence.md) - Optimizes routing

---

**Estimated ROI:**
- Development Cost: $30,000 (3 weeks × $10K/week)
- Annual Savings: $120,000 (reduced proposal rework, faster approvals)
- **Payback Period: 3 months**

---

**Last Updated:** October 23, 2025
**Status:** Planned
