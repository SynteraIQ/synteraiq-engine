"""
Document conversion utilities for the IQ Framework.
"""

import os
import subprocess
import tempfile
import shutil
from typing import Optional, Tuple, Any
import logging
from pathlib import Path

logger = logging.getLogger(__name__)

def docx_to_pdf(input_path: str, output_dir: str = '') -> Optional[str]:
    """
    Convert DOCX to PDF using LibreOffice (Linux/macOS/Windows).

    Args:
        input_path (str): Path to the DOCX file.
        output_dir (str, optional): Directory to save the PDF.
                                    Defaults to the DOCX file's directory.

    Returns:
        str: Path to the converted PDF file, or None if conversion failed
    """
    if not output_dir:
        output_dir = os.path.dirname(os.path.abspath(input_path))

    try:
        # Get the base name without extension
        base_name = os.path.splitext(os.path.basename(input_path))[0]
        output_path = os.path.join(output_dir, f"{base_name}.pdf")
        
        # Run LibreOffice conversion - try both libreoffice and soffice commands
        libreoffice_cmd: Optional[str] = None
        for cmd in ["libreoffice", "soffice"]:
            try:
                subprocess.run([cmd, "--version"], check=True, capture_output=True)
                libreoffice_cmd = cmd
                break
            except (FileNotFoundError, subprocess.CalledProcessError):
                continue
        
        if not libreoffice_cmd:
            raise FileNotFoundError("Neither 'libreoffice' nor 'soffice' command found")
        
        subprocess.run([
            libreoffice_cmd, "--headless", "--convert-to", "pdf",
            "--outdir", output_dir, input_path
        ], check=True, capture_output=True, text=True)
        
        logger.info(f"Successfully converted: {input_path} -> {output_path}")
        return output_path
        
    except FileNotFoundError:
        logger.error("LibreOffice is not installed. Install it with: sudo apt install libreoffice")
        return None
    except subprocess.CalledProcessError as e:
        logger.error(f"DOCX to PDF conversion failed: {e}")
        logger.error(f"LibreOffice stderr: {e.stderr}")
        return None

def convert_doc_to_pdf_for_processing(file_path: str) -> Tuple[Optional[str], bool]:
    """
    Convert a DOC/DOCX file to PDF for processing, using a temporary file.
    
    Args:
        file_path (str): Path to the DOC/DOCX file
        
    Returns:
        Tuple[str, bool]: (path_to_pdf, is_temporary)
                         - If conversion successful: (pdf_path, True)
                         - If already PDF: (original_path, False) 
                         - If conversion failed: (None, False)
    """
    file_extension = os.path.splitext(file_path)[1].lower()
    
    # If already PDF, return original path
    if file_extension == '.pdf':
        return file_path, False
    
    # If not DOC/DOCX, return None
    if file_extension not in ['.doc', '.docx']:
        logger.warning(f"File type {file_extension} not supported for conversion")
        return None, False
    
    # Create a temporary directory for conversion
    temp_dir = tempfile.mkdtemp()
    try:
        # Convert DOCX to PDF in temporary directory
        pdf_path = docx_to_pdf(file_path, temp_dir)
        
        if pdf_path and os.path.exists(pdf_path):
            logger.info(f"Successfully converted {file_path} to {pdf_path} for processing")
            return pdf_path, True
        else:
            logger.error(f"Failed to convert {file_path} to PDF")
            return None, False
            
    except Exception as e:
        logger.error(f"Error during DOCX to PDF conversion: {e}")
        # Clean up temporary directory
        if os.path.exists(temp_dir):
            shutil.rmtree(temp_dir, ignore_errors=True)
        return None, False

def convert_contentblob_doc_to_pdf(content_blob: Any, filename: str = "") -> Tuple[Optional[bytes], Optional[str]]:
    """
    Convert a ContentBlob containing DOC/DOCX content to PDF bytes.
    
    Args:
        content_blob: ContentBlob object containing DOC/DOCX content
        filename (str): Original filename for extension detection
        
    Returns:
        Tuple[bytes, str]: (pdf_content_bytes, temp_directory_path)
                          - If conversion successful: (pdf_bytes, temp_dir)
                          - If already PDF: (original_content, None)
                          - If conversion failed: (None, None)
    """
    # Determine file type from content blob or filename
    content_type: str = getattr(content_blob, 'content_type', None) or getattr(content_blob, 'mime_type', '') or ''
    file_extension: Optional[str] = None
    
    if filename:
        file_extension = os.path.splitext(filename)[1].lower()
    elif content_type:
        if 'pdf' in content_type.lower():
            file_extension = '.pdf'
        elif 'word' in content_type.lower() or 'officedocument.wordprocessingml' in content_type:
            file_extension = '.docx'
    
    # If already PDF, return original content
    if file_extension == '.pdf' or 'pdf' in content_type.lower():
        return content_blob.content_data, None
    
    # If not DOC/DOCX, return None
    if file_extension not in ['.doc', '.docx'] and 'word' not in content_type.lower():
        logger.warning(f"File type {file_extension or content_type} not supported for conversion")
        return None, None
    
    # Create a temporary directory for conversion
    temp_dir = tempfile.mkdtemp()
    
    try:
        # Write DOCX content to temporary file
        temp_docx_path = os.path.join(temp_dir, f"input.{file_extension.lstrip('.') if file_extension else 'docx'}")
        with open(temp_docx_path, 'wb') as f:
            f.write(content_blob.content_data)
        
        logger.info(f"Wrote DOCX content to temporary file: {temp_docx_path}")
        
        # Convert DOCX to PDF
        pdf_path = docx_to_pdf(temp_docx_path, temp_dir)
        
        if pdf_path and os.path.exists(pdf_path):
            # Read the converted PDF content
            with open(pdf_path, 'rb') as f:
                pdf_content = f.read()
            
            logger.info(f"Successfully converted ContentBlob DOCX to PDF ({len(pdf_content)} bytes)")
            return pdf_content, temp_dir
        else:
            logger.error(f"Failed to convert ContentBlob DOCX to PDF")
            return None, None
            
    except Exception as e:
        logger.error(f"Error during ContentBlob DOCX to PDF conversion: {e}")
        return None, None

def cleanup_temp_file(file_path: Optional[str], is_temporary: bool) -> None:
    """
    Clean up temporary files created during conversion.
    
    Args:
        file_path (str): Path to the file to clean up
        is_temporary (bool): Whether the file is temporary and should be deleted
    """
    if is_temporary and file_path and os.path.exists(file_path):
        try:
            # Remove the temporary file and its directory
            temp_dir = os.path.dirname(file_path)
            shutil.rmtree(temp_dir, ignore_errors=True)
            logger.info(f"Cleaned up temporary file: {file_path}")
        except Exception as e:
            logger.warning(f"Failed to clean up temporary file {file_path}: {e}")

def cleanup_temp_directory(temp_dir: Optional[str]) -> None:
    """
    Clean up temporary directory created during ContentBlob conversion.
    
    Args:
        temp_dir (str): Path to the temporary directory to clean up
    """
    if temp_dir and os.path.exists(temp_dir):
        try:
            shutil.rmtree(temp_dir, ignore_errors=True)
            logger.info(f"Cleaned up temporary directory: {temp_dir}")
        except Exception as e:
            logger.warning(f"Failed to clean up temporary directory {temp_dir}: {e}")

def is_libreoffice_available() -> bool:
    """
    Check if LibreOffice is available on the system.
    
    Returns:
        bool: True if LibreOffice is available, False otherwise
    """
    for cmd in ["libreoffice", "soffice"]:
        try:
            subprocess.run([cmd, "--version"], 
                          check=True, capture_output=True)
            return True
        except (FileNotFoundError, subprocess.CalledProcessError):
            continue
    return False
