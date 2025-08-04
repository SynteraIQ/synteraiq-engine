#!/usr/bin/env python
"""
Initialize chat tables in the database
"""

import sys
import os
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from api.db.database import engine, Base
from api.entities.chat import (
    ChatChannel, ChatChannelMember, ChatMessage, ChatMessageReaction,
    DirectMessage, UserStatus, ConversationSession, ConversationMessage
)
import logging

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

def init_chat_tables():
    """Create chat-related tables in the database"""
    try:
        logger.info("Creating chat tables...")
        
        # Import all models to ensure they're registered with Base
        from api.entities import account, organization, user, capex, assistant, approval_workflow, workflow, user_group, conversation, file_upload
        
        # Create all tables
        Base.metadata.create_all(bind=engine)
        
        logger.info("✅ Chat tables created successfully!")
        
        # List the chat tables that were created
        chat_tables = [
            'chat_channels',
            'chat_channel_members', 
            'chat_messages',
            'chat_message_reactions',
            'direct_messages',
            'user_statuses',
            'conversation_sessions',
            'conversation_messages'
        ]
        
        logger.info("\nCreated the following chat tables:")
        for table in chat_tables:
            logger.info(f"  - {table}")
            
    except Exception as e:
        logger.error(f"❌ Error creating chat tables: {e}")
        raise

if __name__ == "__main__":
    init_chat_tables()