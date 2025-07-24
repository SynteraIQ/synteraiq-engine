import pytest
import asyncio
from unittest.mock import Mock, patch, AsyncMock
from fastapi import UploadFile
from io import BytesIO

from assistants.capex.services.full_autofill_service import handle_full_autofill, token_count
from assistants.capex.chains.summarization_chain import get_summarization_chain
from assistants.capex.chains.autofill_chain import get_autofill_chain


@pytest.fixture
def mock_large_text():
    """Create a mock large text that simulates 50k tokens."""
    # Create a text that would be approximately 50k tokens
    # Each token is roughly 4 characters, so we need ~200k characters
    base_text = "This is a sample CapEx request for data center infrastructure expansion. "
    base_text += "We need to purchase new servers, networking equipment, and cooling systems. "
    base_text += "The total cost is estimated at $500,000 with a timeline of 6 months. "
    base_text += "This investment will support our growing AI workload demands and improve system reliability. "
    
    # Repeat to create a large text
    large_text = base_text * 4000  # This should be approximately 50k tokens
    return large_text


@pytest.fixture
def mock_small_text():
    """Create a mock small text that simulates 10k tokens."""
    base_text = "This is a sample CapEx request for data center infrastructure expansion. "
    base_text += "We need to purchase new servers, networking equipment, and cooling systems. "
    base_text += "The total cost is estimated at $500,000 with a timeline of 6 months. "
    
    # Repeat to create a smaller text
    small_text = base_text * 800  # This should be approximately 10k tokens
    return small_text


@pytest.fixture
def mock_files():
    """Create mock file uploads."""
    files = []
    
    # Mock file 1
    file1_content = "Sample Excel file content with project details and cost breakdown."
    file1 = Mock(spec=UploadFile)
    file1.filename = "project_details.xlsx"
    file1.read = AsyncMock(return_value=file1_content.encode())
    
    # Mock file 2
    file2_content = "Sample PDF file content with technical specifications and timeline."
    file2 = Mock(spec=UploadFile)
    file2.filename = "technical_specs.pdf"
    file2.read = AsyncMock(return_value=file2_content.encode())
    
    files.append(file1)
    files.append(file2)
    return files


@pytest.mark.asyncio
async def test_large_input_triggers_summarization(mock_large_text, mock_files):
    """Test that large input triggers summarization and uses summarized text for autofill."""
    
    # Mock the summarization chain
    mock_summarization_chain = Mock()
    mock_summarization_chain.arun = AsyncMock(return_value="Summarized CapEx request: Data center expansion, $500k, 6 months")
    
    # Mock the autofill chain
    mock_autofill_chain = Mock()
    mock_autofill_chain.arun = AsyncMock(return_value="Description: Data center expansion\nCost Details: $500k\nJustification: AI workload support")
    
    with patch('assistants.capex.services.full_autofill_service.get_summarization_chain', return_value=mock_summarization_chain), \
         patch('assistants.capex.services.full_autofill_service.get_autofill_chain', return_value=mock_autofill_chain), \
         patch('assistants.capex.services.full_autofill_service.extract_text_from_file', new_callable=AsyncMock) as mock_extract:
        
        # Mock extract_text_from_file to return our large text
        mock_extract.return_value = mock_large_text
        
        # Call the function
        result = await handle_full_autofill(files=mock_files, user_notes="Test user notes")
        
        # Verify that summarization was called
        mock_summarization_chain.arun.assert_called_once()
        
        # Get the argument passed to summarization chain
        summarization_call_args = mock_summarization_chain.arun.call_args
        if 'raw_text' in summarization_call_args.kwargs:
            raw_text_passed_to_summarization = summarization_call_args.kwargs['raw_text']
        elif len(summarization_call_args.args) > 0 and isinstance(summarization_call_args.args[0], dict) and 'raw_text' in summarization_call_args.args[0]:
            raw_text_passed_to_summarization = summarization_call_args.args[0]['raw_text']
        else:
            raise AssertionError("raw_text not found in summarization_call_args")
        
        # Verify that the raw text contains our large input
        assert mock_large_text in raw_text_passed_to_summarization
        
        # Verify that autofill chain was called with the summarized text, not the full text
        autofill_call_args = mock_autofill_chain.arun.call_args
        if 'user_input' in autofill_call_args.kwargs:
            user_input_passed_to_autofill = autofill_call_args.kwargs['user_input']
        elif len(autofill_call_args.args) > 0 and isinstance(autofill_call_args.args[0], dict) and 'user_input' in autofill_call_args.args[0]:
            user_input_passed_to_autofill = autofill_call_args.args[0]['user_input']
        else:
            raise AssertionError("user_input not found in autofill_call_args")
        
        # The autofill should receive the summarized text, not the original large text
        assert user_input_passed_to_autofill == "Summarized CapEx request: Data center expansion, $500k, 6 months"
        assert mock_large_text not in user_input_passed_to_autofill
        
        # Verify the result structure
        print("Result from handle_full_autofill:", result)
        assert "suggestion" in result
        assert "tokens_used" in result
        assert "summarization_applied" in result
        assert result["summarization_applied"] is True


@pytest.mark.asyncio
async def test_small_input_no_summarization(mock_small_text, mock_files):
    """Test that small input does not trigger summarization."""
    
    # Mock the autofill chain
    mock_autofill_chain = Mock()
    mock_autofill_chain.arun = AsyncMock(return_value="Description: Data center expansion\nCost Details: $500k\nJustification: AI workload support")
    
    with patch('assistants.capex.services.full_autofill_service.get_autofill_chain', return_value=mock_autofill_chain), \
         patch('assistants.capex.services.full_autofill_service.extract_text_from_file', new_callable=AsyncMock) as mock_extract:
        
        # Mock extract_text_from_file to return our small text
        mock_extract.return_value = mock_small_text
        
        # Call the function
        result = await handle_full_autofill(files=mock_files, user_notes="Test user notes")
        
        # Verify that autofill chain was called with the original text (not summarized)
        autofill_call_args = mock_autofill_chain.arun.call_args
        if 'user_input' in autofill_call_args.kwargs:
            user_input_passed_to_autofill = autofill_call_args.kwargs['user_input']
        elif len(autofill_call_args.args) > 0 and isinstance(autofill_call_args.args[0], dict) and 'user_input' in autofill_call_args.args[0]:
            user_input_passed_to_autofill = autofill_call_args.args[0]['user_input']
        else:
            raise AssertionError("user_input not found in autofill_call_args")
        
        # The autofill should receive the original text since it's small enough
        assert mock_small_text in user_input_passed_to_autofill
        
        # Verify the result structure
        assert "suggestion" in result
        assert "tokens_used" in result
        assert "summarization_applied" in result
        assert result["summarization_applied"] is False


@pytest.mark.asyncio
async def test_token_count_accuracy():
    """Test that token counting works correctly."""
    test_text = "This is a test text for token counting."
    token_count_result = token_count(test_text)
    
    # Token count should be a positive integer
    assert isinstance(token_count_result, int)
    assert token_count_result > 0
    
    # A short text should have fewer tokens than a long text
    long_text = test_text * 100
    long_token_count = token_count(long_text)
    assert long_token_count > token_count_result


if __name__ == "__main__":
    pytest.main([__file__]) 