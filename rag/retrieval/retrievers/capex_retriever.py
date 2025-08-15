# rag/retrieval/retrievers/capex_retriever.py
"""
CapEx-specific retriever for financial document search.

Specializes in Capital Expenditure domain with financial term understanding,
document type awareness, and budget/ROI/timeline extraction focus.
"""

from __future__ import annotations
import logging
import re
from typing import Any, Dict, List, Optional, Set
from dataclasses import dataclass

from .base_retriever import BaseRetriever, Query, RetrievedChunk
from ..rerankers.base_reranker import BaseReranker
from ...vectorstore.base_store import BaseVectorStore

logger = logging.getLogger(__name__)


@dataclass
class CapExQuery(Query):
    """CapEx-specific query with financial context"""
    proposal_id: Optional[str] = None
    fiscal_year: Optional[str] = None
    department: Optional[str] = None
    min_amount: Optional[float] = None
    max_amount: Optional[float] = None
    project_type: Optional[str] = None  # equipment, infrastructure, software
    approval_status: Optional[str] = None  # draft, pending, approved, rejected


class CapExTermExpander:
    """Financial term expansion specific to CapEx domain"""
    
    def __init__(self):
        # CapEx-specific financial terms
        self.capex_terms = {
            'roi': ['return on investment', 'rate of return', 'investment return', 'profitability'],
            'capex': ['capital expenditure', 'capital expense', 'capital investment', 'cap ex'],
            'opex': ['operational expenditure', 'operating expense', 'operational cost', 'op ex'],
            'irr': ['internal rate of return', 'discount rate', 'hurdle rate'],
            'npv': ['net present value', 'present value', 'discounted cash flow'],
            'payback': ['payback period', 'break-even time', 'recovery period', 'investment recovery'],
            'depreciation': ['amortization', 'asset decline', 'value reduction', 'write-off'],
            'budget': ['allocated funds', 'financial plan', 'spending plan', 'appropriation'],
            'approval': ['authorization', 'sign-off', 'endorsement', 'ratification', 'sanctioned'],
            'proposal': ['request', 'application', 'submission', 'business case'],
            'equipment': ['machinery', 'hardware', 'assets', 'capital assets'],
            'timeline': ['schedule', 'timeframe', 'project timeline', 'implementation plan'],
            'vendor': ['supplier', 'contractor', 'service provider', 'partner'],
            'cost': ['expense', 'expenditure', 'price', 'investment', 'outlay'],
            'benefit': ['gain', 'advantage', 'return', 'value', 'profit'],
            'risk': ['exposure', 'uncertainty', 'hazard', 'threat', 'vulnerability'],
            'compliance': ['regulatory', 'conformance', 'adherence', 'standards'],
            'maintenance': ['upkeep', 'servicing', 'support', 'repairs'],
            'infrastructure': ['facilities', 'systems', 'foundation', 'framework'],
            'justification': ['rationale', 'business case', 'reasoning', 'basis']
        }
        
        # CapEx document patterns
        self.doc_patterns = {
            'proposal': r'(proposal|request|application|submission) (?:for|of) .{0,50}(equipment|infrastructure|software|system)',
            'budget': r'(budget|cost|financial) (?:breakdown|analysis|summary|allocation)',
            'timeline': r'(timeline|schedule|implementation|deployment) (?:plan|phases|milestones)',
            'approval': r'(approval|authorization|sign-?off) (?:process|workflow|status|required)',
            'roi_analysis': r'(roi|return|payback|npv|irr) (?:analysis|calculation|projection|estimate)'
        }
        
        # Amount patterns
        self.amount_patterns = [
            r'\$[\d,]+(?:\.\d{2})?[KMB]?',  # $100,000 or $1.5M
            r'[\d,]+(?:\.\d{2})? (?:dollars|usd|eur|gbp)',
            r'(?:budget|cost|investment) of [\d,]+',
        ]
    
    def expand(self, query: str) -> List[str]:
        """
        Expand query with CapEx financial knowledge.
        
        Args:
            query: Original query text
            
        Returns:
            List of expanded queries
        """
        expanded = [query]
        query_lower = query.lower()
        
        # Expand CapEx terms
        for term, expansions in self.capex_terms.items():
            if term in query_lower:
                for expansion in expansions[:3]:  # Limit to top 3 expansions
                    new_query = re.sub(
                        r'\b' + re.escape(term) + r'\b',
                        expansion,
                        query,
                        flags=re.IGNORECASE
                    )
                    if new_query != query and new_query not in expanded:
                        expanded.append(new_query)
        
        # Add document type context if detected
        for doc_type, pattern in self.doc_patterns.items():
            if re.search(pattern, query_lower):
                context_query = f"{query} capital expenditure {doc_type}"
                if context_query not in expanded:
                    expanded.append(context_query)
        
        return expanded[:5]  # Limit total expansions


class CapExFilter:
    """CapEx-specific filtering logic"""
    
    @staticmethod
    def build_filters(query: CapExQuery) -> Dict[str, Any]:
        """
        Build metadata filters for CapEx documents.
        
        Args:
            query: CapEx query with optional filters
            
        Returns:
            Dictionary of filters for vector store
        """
        filters = {}
        
        # Always filter for financial documents
        filters['is_financial'] = True
        
        # Add minimum confidence for CapEx documents
        filters['confidence'] = {'$gte': 0.7}
        
        # Add specific CapEx filters if provided
        if query.proposal_id:
            filters['proposal_id'] = query.proposal_id
        
        if query.fiscal_year:
            filters['fiscal_year'] = query.fiscal_year
        
        if query.department:
            filters['department'] = query.department
        
        if query.project_type:
            filters['parent_doc_type'] = f'capex_{query.project_type}'
        
        if query.approval_status:
            filters['approval_status'] = query.approval_status
        
        # Amount range filtering
        if query.min_amount is not None or query.max_amount is not None:
            amount_filter = {}
            if query.min_amount is not None:
                amount_filter['$gte'] = query.min_amount
            if query.max_amount is not None:
                amount_filter['$lte'] = query.max_amount
            filters['amount'] = amount_filter
        
        return filters


class CapExScorer:
    """CapEx-specific relevance scoring"""
    
    def __init__(self):
        # Keywords that boost relevance for CapEx
        self.boost_keywords = {
            'high': ['roi', 'return', 'profit', 'benefit', 'savings', 'efficiency'],
            'medium': ['budget', 'cost', 'timeline', 'schedule', 'vendor', 'proposal'],
            'low': ['equipment', 'infrastructure', 'maintenance', 'support']
        }
        
        # Section priorities for CapEx documents
        self.section_weights = {
            'executive_summary': 1.5,
            'financial_analysis': 1.4,
            'roi_calculation': 1.4,
            'budget_breakdown': 1.3,
            'implementation_timeline': 1.2,
            'risk_assessment': 1.1,
            'vendor_information': 1.0,
            'appendix': 0.8
        }
    
    def boost_score(self, chunk: RetrievedChunk, query: str) -> float:
        """
        Apply CapEx-specific score boosting.
        
        Args:
            chunk: Retrieved chunk
            query: Original query
            
        Returns:
            Boosted score
        """
        base_score = chunk.score
        boost = 1.0
        
        chunk_lower = chunk.text.lower()
        query_lower = query.lower()
        
        # Boost based on keyword presence
        for level, keywords in self.boost_keywords.items():
            for keyword in keywords:
                if keyword in chunk_lower and keyword in query_lower:
                    if level == 'high':
                        boost *= 1.3
                    elif level == 'medium':
                        boost *= 1.15
                    else:
                        boost *= 1.05
        
        # Boost based on section type
        section_type = chunk.metadata.get('section_type', '')
        if section_type in self.section_weights:
            boost *= self.section_weights[section_type]
        
        # Boost if contains financial data
        if chunk.metadata.get('contains_table') and 'budget' in query_lower:
            boost *= 1.2
        
        # Boost recent documents
        if chunk.metadata.get('is_recent'):
            boost *= 1.1
        
        return base_score * min(boost, 2.0)  # Cap boost at 2x


class CapExRetriever(BaseRetriever):
    """
    Specialized retriever for CapEx documents.
    
    Features:
    - CapEx-specific term expansion
    - Financial document filtering
    - Budget/ROI focused scoring
    - Proposal tracking support
    """
    
    def __init__(self,
                 store: BaseVectorStore,
                 reranker: Optional[BaseReranker] = None,
                 use_hybrid: bool = True,
                 alpha: float = 0.7):
        """
        Initialize CapEx retriever.
        
        Args:
            store: Vector store instance
            reranker: Optional reranker
            use_hybrid: Enable hybrid search
            alpha: Weight for dense embeddings
        """
        self.store = store
        self.reranker = reranker
        self.use_hybrid = use_hybrid
        self.alpha = alpha
        
        # Initialize CapEx components
        self.term_expander = CapExTermExpander()
        self.filter_builder = CapExFilter()
        self.scorer = CapExScorer()
        
        logger.info("Initialized CapExRetriever")
    
    def retrieve(self, query: Query) -> List[RetrievedChunk]:
        """
        Retrieve CapEx documents.
        
        Args:
            query: Query object (base or CapEx)
            
        Returns:
            List of retrieved chunks
        """
        # Convert to CapEx query if needed
        if isinstance(query, CapExQuery):
            capex_query = query
        else:
            capex_query = CapExQuery(
                text=query.text,
                filters=query.filters,
                top_k=query.top_k,
                expand=query.expand
            )
        
        return self.retrieve_capex(capex_query)
    
    def retrieve_capex(self, query: CapExQuery) -> List[RetrievedChunk]:
        """
        Main CapEx retrieval method.
        
        Args:
            query: CapEx query
            
        Returns:
            List of retrieved and scored chunks
        """
        # Step 1: Expand query with CapEx terms
        if query.expand:
            expanded_queries = self.term_expander.expand(query.text)
        else:
            expanded_queries = [query.text]
        
        # Step 2: Build CapEx filters
        filters = self.filter_builder.build_filters(query)
        
        # Merge with any user-provided filters
        if query.filters:
            filters.update(query.filters)
        
        # Step 3: Retrieve from vector store
        all_results = []
        
        for query_text in expanded_queries:
            results = self.store.query(
                [query_text],
                top_k=query.top_k * 2,  # Get more for scoring
                filters=filters,
                hybrid=self.use_hybrid,
                alpha=self.alpha
            )
            
            # Convert to RetrievedChunk
            for result_list in results:
                for record, score in result_list:
                    chunk = RetrievedChunk(
                        id=record.id,
                        text=record.text,
                        score=score,
                        metadata=record.metadata
                    )
                    all_results.append(chunk)
        
        # Step 4: Apply CapEx-specific scoring
        scored_results = []
        seen_ids = set()
        
        for chunk in all_results:
            if chunk.id not in seen_ids:
                seen_ids.add(chunk.id)
                # Apply CapEx boosting
                chunk.score = self.scorer.boost_score(chunk, query.text)
                scored_results.append(chunk)
        
        # Step 5: Sort by score
        scored_results.sort(key=lambda x: x.score, reverse=True)
        
        # Step 6: Rerank if available
        if self.reranker and len(scored_results) > 0:
            scored_results = self.reranker.rerank(
                query.text,
                scored_results,
                query.top_k
            )
        
        # Step 7: Return top-k results
        return scored_results[:query.top_k]
    
    def search_proposals(self,
                        text: str,
                        fiscal_year: Optional[str] = None,
                        department: Optional[str] = None,
                        min_amount: Optional[float] = None,
                        max_amount: Optional[float] = None,
                        top_k: int = 5) -> List[RetrievedChunk]:
        """
        Convenience method for searching CapEx proposals.
        
        Args:
            text: Search query
            fiscal_year: Filter by fiscal year
            department: Filter by department
            min_amount: Minimum proposal amount
            max_amount: Maximum proposal amount
            top_k: Number of results
            
        Returns:
            List of relevant CapEx documents
        """
        query = CapExQuery(
            text=text,
            fiscal_year=fiscal_year,
            department=department,
            min_amount=min_amount,
            max_amount=max_amount,
            top_k=top_k,
            expand=True
        )
        
        return self.retrieve_capex(query)
    
    def find_similar_proposals(self,
                              proposal_id: str,
                              top_k: int = 5) -> List[RetrievedChunk]:
        """
        Find proposals similar to a given proposal.
        
        Args:
            proposal_id: ID of reference proposal
            top_k: Number of similar proposals
            
        Returns:
            List of similar proposals
        """
        # First, get the reference proposal
        reference_query = CapExQuery(
            text="",
            proposal_id=proposal_id,
            top_k=1,
            expand=False
        )
        
        reference_results = self.retrieve_capex(reference_query)
        
        if not reference_results:
            return []
        
        # Use reference text to find similar
        reference_text = reference_results[0].text[:500]  # Use first 500 chars
        
        similarity_query = CapExQuery(
            text=reference_text,
            top_k=top_k + 1,  # Get extra to exclude self
            expand=False
        )
        
        results = self.retrieve_capex(similarity_query)
        
        # Exclude the reference proposal itself
        return [r for r in results if r.id != reference_results[0].id][:top_k]


# Example usage
if __name__ == "__main__":
    import logging
    logging.basicConfig(level=logging.INFO)
    
    # Example CapEx query
    query = CapExQuery(
        text="What is the ROI for the new manufacturing equipment?",
        fiscal_year="2024",
        department="Operations",
        min_amount=100000,
        max_amount=1000000,
        project_type="equipment",
        top_k=5
    )
    
    print(f"CapEx Query: {query}")
    print("Would search for equipment proposals in Operations dept, FY2024, $100K-$1M range")