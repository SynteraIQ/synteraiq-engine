#!/usr/bin/env python3
"""
Fix database URL for asyncpg compatibility in staging.

This script removes sslmode parameters from DATABASE_URL since asyncpg 
handles SSL differently than psycopg2.
"""

import os
import sys
import urllib.parse
from sqlalchemy.engine.url import make_url

def fix_database_url():
    """
    Fix DATABASE_URL for asyncpg compatibility.
    Removes sslmode parameter and converts to asyncpg format.
    """
    database_url = os.getenv('DATABASE_URL')
    if not database_url:
        print("❌ DATABASE_URL not found in environment")
        sys.exit(1)
    
    print(f"Original DATABASE_URL: {database_url}")
    
    try:
        # Parse the URL
        parsed_url = urllib.parse.urlparse(database_url)
        query_params = urllib.parse.parse_qs(parsed_url.query)
        
        # Remove sslmode parameter if present
        ssl_mode_removed = False
        if 'sslmode' in query_params:
            ssl_mode_removed = True
            del query_params['sslmode']
        
        # Rebuild the URL
        new_query = urllib.parse.urlencode(query_params, doseq=True)
        fixed_url = urllib.parse.urlunparse((
            parsed_url.scheme,
            parsed_url.netloc,
            parsed_url.path,
            parsed_url.params,
            new_query,
            parsed_url.fragment
        ))
        
        # Convert to async format
        if fixed_url.startswith('postgres://'):
            fixed_url = fixed_url.replace('postgres://', 'postgresql://')
        
        async_url = fixed_url.replace('postgresql://', 'postgresql+asyncpg://')
        
        print(f"Fixed DATABASE_URL: {fixed_url}")
        print(f"Async DATABASE_URL: {async_url}")
        
        if ssl_mode_removed:
            print("✅ Removed sslmode parameter (asyncpg handles SSL automatically)")
        
        # Set environment variables for other processes to use
        os.environ['DATABASE_URL'] = fixed_url
        os.environ['ASYNC_DATABASE_URL'] = async_url
        
        return fixed_url, async_url
        
    except Exception as e:
        print(f"❌ Error fixing DATABASE_URL: {e}")
        sys.exit(1)

if __name__ == '__main__':
    fix_database_url()
    print("✅ Database URL fixed for asyncpg compatibility")