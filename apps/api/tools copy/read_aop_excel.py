import pandas as pd
from typing import List, Dict
import os

def read_aop_excel() -> List[Dict]:
    """Read approved projects from AOP Excel file.
    
    Returns:
        List of dictionaries containing project details
    """
    try:
        # Get the project root directory (2 levels up from this file)
        project_root = os.path.dirname(os.path.dirname(os.path.dirname(__file__)))
        file_path = os.path.join(project_root, "data", "Capex_AOP.xlsx")
        df = pd.read_excel(file_path)
        return df.to_dict('records')
    except Exception as e:
        print(f"Error reading AOP file: {e}")
        return [] 