#!/usr/bin/env python3
"""
Create Metadata Tables - Hybrid Approach

This script creates the new structured metadata tables while keeping
the existing JSON metadata approach for backward compatibility.
"""

import sys
import os

# Add the project root to the Python path
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from apps.api.db.database import engine, Base
from apps.api.models.upload_metadata import (
    UploadProcessingResult, 
    AgentResult, 
    ProcessingInsight
)
from sqlalchemy import text

def main():
    """Create the new metadata tables"""
    print("🏗️  Creating metadata tables for hybrid approach...")
    
    try:
        # Create the new metadata tables
        print("📊 Creating upload_processing_results table...")
        Base.metadata.create_all(bind=engine, tables=[UploadProcessingResult.__table__])
        print("✅ upload_processing_results table created successfully")
        
        print("🤖 Creating agent_results table...")
        Base.metadata.create_all(bind=engine, tables=[AgentResult.__table__])
        print("✅ agent_results table created successfully")
        
        print("📈 Creating processing_insights table...")
        Base.metadata.create_all(bind=engine, tables=[ProcessingInsight.__table__])
        print("✅ processing_insights table created successfully")
        
        # Verify tables were created
        with engine.connect() as conn:
            result = conn.execute(text("""
                SELECT table_name 
                FROM information_schema.tables 
                WHERE table_schema = 'public' 
                AND table_name IN ('upload_processing_results', 'agent_results', 'processing_insights')
                ORDER BY table_name
            """))
            tables = [row[0] for row in result]
            
            if len(tables) == 3:
                print(f"\n🎉 All metadata tables created successfully!")
                print("📋 Created tables:")
                for table in tables:
                    print(f"   - {table}")
            else:
                print(f"\n⚠️  Warning: Expected 3 tables, found {len(tables)}")
                print(f"   Found: {tables}")
        
        print("\n📚 Hybrid Approach Benefits:")
        print("   ✅ Backward compatibility with existing JSON metadata")
        print("   ✅ Structured tables for better querying and analytics")
        print("   ✅ Indexed columns for performance")
        print("   ✅ Detailed insights for each agent")
        print("   ✅ Analytics-ready data structure")
        
        print("\n🔍 Sample Queries You Can Now Run:")
        print("   - 'Show me all failed validator runs'")
        print("   - 'Average processing time by agent'")
        print("   - 'Quality score trends over time'")
        print("   - 'Most common errors by agent'")
        print("   - 'Processing success rate by user'")
        
        return True
        
    except Exception as e:
        print(f"❌ Error creating metadata tables: {str(e)}")
        return False

if __name__ == "__main__":
    success = main()
    if success:
        print("\n🚀 Ready to use the hybrid metadata approach!")
    else:
        print("\n💥 Failed to create metadata tables. Please check the error above.")
        sys.exit(1) 