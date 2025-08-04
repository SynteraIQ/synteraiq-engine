
import fitz
import pandas as pd
import os
from langchain.text_splitter import RecursiveCharacterTextSplitter

def extract_text_from_pdf(file):
    doc = fitz.open(stream=file.read(), filetype="pdf")
    return " ".join([page.get_text() for page in doc])

def extract_text_from_excel(file):
    df = pd.read_excel(file)
    return df.to_json()

def parse_files(uploaded_files):
    extracted = []
    for file in uploaded_files:
        ext = os.path.splitext(file.filename)[1].lower()
        if ext == ".pdf":
            content = extract_text_from_pdf(file.file)
        elif ext in [".xls", ".xlsx"]:
            content = extract_text_from_excel(file.file)
        else:
            content = file.file.read().decode("utf-8")
        extracted.append({
            "filename": file.filename,
            "filetype": ext,
            "content": content
        })
    return extracted

def chunk_documents(extracted_files):
    splitter = RecursiveCharacterTextSplitter(chunk_size=500, chunk_overlap=50)
    chunks = []
    for f in extracted_files:
        for chunk in splitter.split_text(f["content"]):
            chunks.append({
                "filename": f["filename"],
                "text": chunk
            })
    return chunks
