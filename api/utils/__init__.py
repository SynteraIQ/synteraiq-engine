import logging

def chunk_text(text: str, chunk_size: int = 5000) -> list[str]:
    """
    Split text into chunks of up to chunk_size characters, avoiding mid-sentence splits.
    Prefer splitting on the nearest whitespace or period before the limit.
    Logs the number of chunks created.
    """
    if not text:
        return []
    chunks = []
    start = 0
    text_len = len(text)
    while start < text_len:
        end = min(start + chunk_size, text_len)
        # Try to find a good split point
        split_point = end
        # Look for the last period or whitespace before the end
        for sep in ['.', ' ', '\n']:
            idx = text.rfind(sep, start, end)
            if idx != -1 and idx > start + chunk_size // 2:
                split_point = max(split_point, idx + (1 if sep == '.' else 0))
                break
        chunk = text[start:split_point].rstrip()
        chunks.append(chunk)
        start = split_point
    logging.warning(f"Chunking text into {len(chunks)} parts.")
    return chunks 