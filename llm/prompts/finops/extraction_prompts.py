"""
Document Extraction Prompt Templates

Templates for extracting structured data from financial documents.
"""

from ..templates import PromptTemplate


class DocumentExtractor:
    """Base document extraction templates"""
    
    EXTRACTION_SYSTEM = """You are a document extraction specialist with expertise in financial documents.
    Extract only the requested information accurately. Always return data in the specified format.
    If information is not found, explicitly state 'NOT_FOUND'. Never make assumptions or fill in missing data."""
    
    @staticmethod
    def intelligent_extraction() -> PromptTemplate:
        """Intelligent document extraction with type detection"""
        return PromptTemplate(
            name="intelligent_extraction",
            template="""Analyze and extract information from this document:

DOCUMENT CONTENT:
{document_content}

EXTRACTION REQUIREMENTS:
1. DOCUMENT IDENTIFICATION:
   - Document type (Invoice/Contract/Statement/Report/Other)
   - Document date
   - Document number/ID
   - Issuer/Author
   - Recipient

2. KEY INFORMATION (based on document type):
   - For Invoices: Amount, due date, line items, tax
   - For Contracts: Parties, terms, value, duration
   - For Statements: Account info, transactions, balances
   - For Reports: Key metrics, findings, recommendations

3. FINANCIAL DATA:
   - All monetary amounts with currency
   - Dates and deadlines
   - Quantities and units
   - Rates and percentages

4. ENTITIES:
   - People (names, roles, contact info)
   - Organizations (names, addresses, IDs)
   - Locations
   - Account numbers

5. METADATA:
   - Page count
   - Language
   - Confidence scores for extracted data

Return as structured JSON with confidence scores for each field.""",
            required_variables={"document_content"},
            system_prompt=EXTRACTION_SYSTEM,
            output_format="json",
            temperature=0.1,
            max_tokens=2000
        )
    
    @staticmethod
    def table_extraction() -> PromptTemplate:
        """Extract tabular data from documents"""
        return PromptTemplate(
            name="table_extraction",
            template="""Extract all tabular data from this document:

DOCUMENT:
{document_content}

TABLE EXTRACTION REQUIREMENTS:
1. Identify all tables in the document
2. For each table, extract:
   - Table title/caption
   - Column headers
   - Row headers (if any)
   - All cell values
   - Units of measurement
   - Totals/subtotals
   - Footnotes

3. Preserve:
   - Numerical precision
   - Currency symbols
   - Percentage signs
   - Date formats

4. Handle:
   - Merged cells
   - Multi-level headers
   - Nested tables
   - Cross-references

OUTPUT FORMAT:
```json
{
  "tables": [
    {
      "table_id": "1",
      "title": "",
      "headers": [],
      "rows": [],
      "totals": {},
      "notes": []
    }
  ]
}
```

Maintain data types (number, string, date) accurately.""",
            required_variables={"document_content"},
            system_prompt=EXTRACTION_SYSTEM,
            output_format="json",
            temperature=0.1,
            max_tokens=3000
        )


class InvoiceExtractor:
    """Specialized invoice extraction"""
    
    @staticmethod
    def invoice_extraction() -> PromptTemplate:
        """Extract comprehensive invoice data"""
        return PromptTemplate(
            name="invoice_extraction",
            template="""Extract detailed information from this invoice:

INVOICE DOCUMENT:
{invoice_content}

EXTRACT THE FOLLOWING:

1. INVOICE METADATA:
   - Invoice number
   - Invoice date
   - Due date
   - Payment terms
   - Currency

2. VENDOR INFORMATION:
   - Company name
   - Address
   - Tax ID/VAT number
   - Contact information
   - Bank details

3. BUYER INFORMATION:
   - Company name
   - Billing address
   - Shipping address (if different)
   - Tax ID
   - PO number reference

4. LINE ITEMS:
   For each item:
   - Item code/SKU
   - Description
   - Quantity
   - Unit price
   - Discount (if any)
   - Tax rate
   - Line total

5. FINANCIAL SUMMARY:
   - Subtotal
   - Discount amount
   - Taxable amount
   - Tax breakdowns (by rate)
   - Shipping/handling
   - Other charges
   - Total amount due

6. PAYMENT INFORMATION:
   - Payment methods accepted
   - Bank account details
   - Payment reference
   - Late payment terms

7. ADDITIONAL:
   - Special terms/conditions
   - Notes/comments
   - Authorized signatures

Return as structured JSON with all amounts as numbers.""",
            required_variables={"invoice_content"},
            system_prompt=EXTRACTION_SYSTEM,
            output_format="json",
            temperature=0.1,
            max_tokens=2000
        )
    
    @staticmethod
    def invoice_validation() -> PromptTemplate:
        """Validate extracted invoice data"""
        return PromptTemplate(
            name="invoice_validation",
            template="""Validate the extracted invoice data:

EXTRACTED DATA:
{extracted_invoice}

VALIDATION CHECKS:
1. MATHEMATICAL ACCURACY:
   - Line items sum to subtotal
   - Tax calculations correct
   - Discounts properly applied
   - Total amount accurate

2. DATA CONSISTENCY:
   - Dates logical (invoice date < due date)
   - Tax rates valid for jurisdiction
   - Currency consistent throughout

3. COMPLETENESS:
   - Required fields present
   - Vendor details complete
   - Payment information adequate

4. COMPLIANCE:
   - Tax ID format valid
   - Invoice number format
   - Required legal information

5. BUSINESS RULES:
   - Payment terms standard
   - Discount terms reasonable
   - Pricing within expected range

OUTPUT:
- Validation Status: [VALID/INVALID/WARNINGS]
- Issues Found: [List of issues]
- Calculated vs Stated:
  - Subtotal
  - Tax
  - Total
- Recommendations: [Corrections needed]""",
            required_variables={"extracted_invoice"},
            temperature=0.1,
            output_format="json",
            max_tokens=1000
        )


class ContractExtractor:
    """Contract information extraction"""
    
    @staticmethod
    def contract_extraction() -> PromptTemplate:
        """Extract key contract information"""
        return PromptTemplate(
            name="contract_extraction",
            template="""Extract key information from this contract:

CONTRACT DOCUMENT:
{contract_content}

EXTRACT:

1. CONTRACT IDENTIFICATION:
   - Contract title/type
   - Contract number
   - Effective date
   - Expiration date
   - Duration

2. PARTIES:
   For each party:
   - Legal name
   - Address
   - Role (buyer/seller/service provider)
   - Authorized representatives
   - Contact information

3. FINANCIAL TERMS:
   - Total contract value
   - Payment schedule
   - Payment terms
   - Currency
   - Price adjustments/escalations
   - Penalties/incentives

4. DELIVERABLES:
   - Products/services
   - Quantities
   - Delivery schedule
   - Milestones
   - Acceptance criteria

5. TERMS & CONDITIONS:
   - Termination clauses
   - Renewal terms
   - Warranty provisions
   - Liability limitations
   - Indemnification
   - Confidentiality
   - Intellectual property

6. COMPLIANCE & LEGAL:
   - Governing law
   - Dispute resolution
   - Insurance requirements
   - Regulatory compliance
   - Force majeure

7. AMENDMENTS & ATTACHMENTS:
   - Amendment history
   - Exhibits/schedules
   - Referenced documents

8. KEY DATES & DEADLINES:
   - All critical dates
   - Notice periods
   - Option exercise dates

Return structured JSON with section references.""",
            required_variables={"contract_content"},
            system_prompt=EXTRACTION_SYSTEM,
            output_format="json",
            temperature=0.1,
            max_tokens=3000
        )
    
    @staticmethod
    def contract_risk_extraction() -> PromptTemplate:
        """Extract risk-related clauses from contracts"""
        return PromptTemplate(
            name="contract_risk_extraction",
            template="""Identify and extract risk-related provisions from this contract:

CONTRACT:
{contract_content}

EXTRACT RISK ELEMENTS:

1. FINANCIAL RISKS:
   - Payment terms risks
   - Price volatility clauses
   - Currency risk
   - Credit risk provisions
   - Financial penalties

2. PERFORMANCE RISKS:
   - Service level agreements
   - Performance guarantees
   - Milestone dependencies
   - Delivery risks
   - Quality standards

3. LEGAL/COMPLIANCE RISKS:
   - Liability caps/exclusions
   - Indemnification clauses
   - Warranty limitations
   - Regulatory compliance
   - Intellectual property risks

4. OPERATIONAL RISKS:
   - Termination conditions
   - Change order process
   - Subcontracting rights
   - Key person dependencies
   - Business continuity

5. EXTERNAL RISKS:
   - Force majeure
   - Geopolitical clauses
   - Market conditions
   - Third-party dependencies

For each risk:
- Clause text
- Section reference
- Risk category
- Severity (High/Medium/Low)
- Mitigation provisions
- Party bearing risk

Provide risk summary and recommendations.""",
            required_variables={"contract_content"},
            temperature=0.2,
            max_tokens=2000
        )


class FinancialStatementExtractor:
    """Extract data from financial statements"""
    
    @staticmethod
    def balance_sheet_extraction() -> PromptTemplate:
        """Extract balance sheet data"""
        return PromptTemplate(
            name="balance_sheet_extraction",
            template="""Extract balance sheet information:

FINANCIAL STATEMENT:
{statement_content}

EXTRACT:

1. HEADER INFORMATION:
   - Company name
   - Statement date
   - Period (Annual/Quarterly)
   - Currency
   - Units (thousands/millions)

2. ASSETS:
   Current Assets:
   - Cash and equivalents
   - Marketable securities
   - Accounts receivable
   - Inventory
   - Prepaid expenses
   - Other current assets
   - Total current assets
   
   Non-Current Assets:
   - Property, plant & equipment
   - Intangible assets
   - Goodwill
   - Long-term investments
   - Other non-current assets
   - Total non-current assets
   
   TOTAL ASSETS

3. LIABILITIES:
   Current Liabilities:
   - Accounts payable
   - Short-term debt
   - Accrued expenses
   - Current portion of long-term debt
   - Other current liabilities
   - Total current liabilities
   
   Non-Current Liabilities:
   - Long-term debt
   - Deferred tax liabilities
   - Other long-term liabilities
   - Total non-current liabilities
   
   TOTAL LIABILITIES

4. EQUITY:
   - Common stock
   - Preferred stock
   - Additional paid-in capital
   - Retained earnings
   - Treasury stock
   - Other comprehensive income
   - TOTAL EQUITY

5. CALCULATIONS:
   - Working capital
   - Current ratio
   - Debt-to-equity ratio
   - Return on equity

Include comparative periods if available.""",
            required_variables={"statement_content"},
            system_prompt=EXTRACTION_SYSTEM,
            output_format="json",
            temperature=0.1,
            max_tokens=2000
        )
    
    @staticmethod
    def income_statement_extraction() -> PromptTemplate:
        """Extract income statement data"""
        return PromptTemplate(
            name="income_statement_extraction",
            template="""Extract income statement information:

FINANCIAL STATEMENT:
{statement_content}

EXTRACT:

1. HEADER:
   - Company name
   - Period covered
   - Currency and units

2. REVENUE:
   - Gross revenue/sales
   - Returns and allowances
   - Net revenue
   - Revenue by segment (if available)

3. COSTS:
   - Cost of goods sold (COGS)
   - Gross profit
   - Gross margin %

4. OPERATING EXPENSES:
   - Selling expenses
   - General & administrative
   - Research & development
   - Depreciation & amortization
   - Other operating expenses
   - Total operating expenses

5. OPERATING INCOME:
   - Operating income/EBIT
   - Operating margin %

6. OTHER ITEMS:
   - Interest income
   - Interest expense
   - Other income/expense
   - Income before tax

7. TAXES:
   - Income tax expense
   - Effective tax rate

8. NET INCOME:
   - Net income
   - Earnings per share (Basic)
   - Earnings per share (Diluted)
   - Shares outstanding

9. KEY METRICS:
   - EBITDA
   - Net margin %
   - Year-over-year growth rates

Include quarterly/annual comparisons if available.""",
            required_variables={"statement_content"},
            system_prompt=EXTRACTION_SYSTEM,
            output_format="json",
            temperature=0.1,
            max_tokens=2000
        )
    
    @staticmethod
    def cash_flow_extraction() -> PromptTemplate:
        """Extract cash flow statement data"""
        return PromptTemplate(
            name="cash_flow_extraction",
            template="""Extract cash flow statement information:

STATEMENT:
{statement_content}

EXTRACT:

1. OPERATING ACTIVITIES:
   - Net income
   - Adjustments:
     * Depreciation & amortization
     * Stock-based compensation
     * Deferred taxes
     * Other non-cash items
   - Working capital changes:
     * Accounts receivable
     * Inventory
     * Accounts payable
     * Other working capital
   - Net cash from operations

2. INVESTING ACTIVITIES:
   - Capital expenditures
   - Acquisitions
   - Asset sales
   - Investment purchases
   - Investment sales
   - Net cash from investing

3. FINANCING ACTIVITIES:
   - Debt issuance
   - Debt repayment
   - Stock issuance
   - Stock repurchase
   - Dividends paid
   - Net cash from financing

4. SUMMARY:
   - Net change in cash
   - Beginning cash balance
   - Ending cash balance
   - Free cash flow

5. KEY METRICS:
   - Operating cash flow margin
   - Free cash flow yield
   - Cash conversion cycle

Include period comparisons.""",
            required_variables={"statement_content"},
            system_prompt=EXTRACTION_SYSTEM,
            output_format="json",
            temperature=0.1,
            max_tokens=1500
        )