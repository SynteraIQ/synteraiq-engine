# AODB Chatbot Playbook Design

## Overview
The **AODB (Airport Operational Database) Chatbot Playbook** enables natural language querying of airport operational data with AI-powered insights and dynamic visualization generation.

**Use Case Scope:**
- Natural language interface for AODB queries
- AI converts text to SQL queries
- Real-time database query execution
- Automatic visualization recommendation and generation
- Multi-turn conversational context
- Graphical and tabular data presentation
- Export capabilities (PDF, Excel, PNG)
- Scheduled reports from conversation templates
- User query history and favorites
- AI-powered insights and recommendations

**Key Differentiators from Previous Playbooks:**
- ✅ **Conversational** - Chat interface, not forms
- ✅ **Real-Time Queries** - Instant database access
- ✅ **Dynamic Visualization** - Auto-generated charts/graphs
- ✅ **Stateful Sessions** - Multi-turn context retention
- ✅ **Natural Language** - No SQL knowledge required
- ✅ **Interactive** - Query refinement, drill-downs
- ✅ **Self-Service Analytics** - Users explore data independently

**AODB Data Domains:**
- Flight operations (arrivals, departures, delays)
- Passenger information
- Aircraft tracking
- Gate assignments
- Baggage handling
- Ground operations
- Resource utilization
- Performance metrics

---

## 1. Playbook Definition

```json
{
  "playbook_id": "aodb_chatbot",
  "name": "aodb_chatbot",
  "display_name": "AODB Conversational Analytics Chatbot",
  "description": "Natural language interface for querying airport operational data with AI-powered visualizations",
  "category": "analytics",
  "version": "1.0.0",
  "icon": "chat-bubble-bottom-center-text",
  "status": "active",

  "config": {
    "enable_natural_language_query": true,
    "enable_auto_visualization": true,
    "enable_multi_turn_conversation": true,
    "enable_query_suggestions": true,
    "enable_data_export": true,
    "max_conversation_history": 20,
    "query_timeout_seconds": 30,
    "max_rows_returned": 10000,
    "enable_query_caching": true,
    "cache_ttl_seconds": 300,
    "supported_export_formats": ["pdf", "excel", "csv", "png"],
    "supported_chart_types": [
      "bar", "line", "pie", "donut", "area", "scatter",
      "table", "heatmap", "timeline", "gauge", "map"
    ]
  },

  "rbac_integration": {
    "enforce_workspace_isolation": true,
    "enforce_department_scoping": false,
    "enforce_data_level_security": true,
    "custom_permissions": [
      "aodb_chatbot.query",
      "aodb_chatbot.export",
      "aodb_chatbot.admin",
      "aodb_chatbot.full_data_access"
    ]
  },

  "integrations": {
    "aodb_database": "enabled",
    "llm": "enabled",
    "visualization_engine": "enabled",
    "export_service": "enabled"
  }
}
```

---

## 2. Entity Definitions

### 2.1 Chat Session Entity

```json
{
  "entity_id": "chat_session",
  "name": "chat_session",
  "display_name": "Chat Session",
  "description": "User conversation session with context and history",

  "schema": {
    "type": "object",
    "properties": {
      "session_id": {
        "type": "uuid",
        "required": true,
        "auto_generate": true
      },
      "user_id": {
        "type": "uuid",
        "required": true
      },
      "session_title": {
        "type": "string",
        "nullable": true,
        "description": "Auto-generated or user-defined session title"
      },
      "session_status": {
        "type": "string",
        "enum": ["active", "paused", "completed", "archived"],
        "default": "active"
      },
      "conversation_context": {
        "type": "object",
        "description": "Accumulated context from conversation",
        "properties": {
          "topics_discussed": {"type": "array", "items": {"type": "string"}},
          "entities_mentioned": {"type": "array"},
          "time_range": {"type": "object"},
          "filters_applied": {"type": "object"},
          "previous_queries": {"type": "array"}
        }
      },
      "message_count": {
        "type": "integer",
        "default": 0
      },
      "started_at": {
        "type": "datetime",
        "default": "now()"
      },
      "last_activity_at": {
        "type": "datetime",
        "default": "now()"
      },
      "ended_at": {
        "type": "datetime",
        "nullable": true
      },
      "tags": {
        "type": "array",
        "items": {"type": "string"},
        "description": "User-added tags for organization"
      },
      "is_favorite": {
        "type": "boolean",
        "default": false
      },
      "metadata": {
        "type": "object",
        "description": "Additional session metadata"
      }
    }
  },

  "has_audit_trail": true
}
```

### 2.2 Chat Message Entity

```json
{
  "entity_id": "chat_message",
  "name": "chat_message",
  "display_name": "Chat Message",
  "description": "Individual message in a conversation",

  "schema": {
    "type": "object",
    "properties": {
      "message_id": {
        "type": "uuid",
        "required": true,
        "auto_generate": true
      },
      "session_id": {
        "type": "uuid",
        "required": true
      },
      "message_type": {
        "type": "string",
        "enum": ["user_query", "bot_response", "system_message", "error", "suggestion"],
        "required": true
      },
      "role": {
        "type": "string",
        "enum": ["user", "assistant", "system"],
        "required": true
      },
      "content": {
        "type": "string",
        "required": true,
        "description": "Message text content"
      },
      "intent": {
        "type": "object",
        "nullable": true,
        "description": "Detected user intent",
        "properties": {
          "intent_type": {"type": "string"},
          "confidence": {"type": "number"},
          "entities": {"type": "array"},
          "parameters": {"type": "object"}
        }
      },
      "query_execution": {
        "type": "object",
        "nullable": true,
        "description": "Query execution details for bot responses",
        "properties": {
          "sql_query": {"type": "string"},
          "execution_time_ms": {"type": "integer"},
          "rows_returned": {"type": "integer"},
          "cache_hit": {"type": "boolean"}
        }
      },
      "visualizations": {
        "type": "array",
        "items": {
          "type": "object",
          "properties": {
            "viz_id": {"type": "uuid"},
            "viz_type": {"type": "string"},
            "config": {"type": "object"},
            "image_url": {"type": "string"}
          }
        },
        "description": "Generated visualizations for this message"
      },
      "data_preview": {
        "type": "object",
        "nullable": true,
        "description": "Sample data returned",
        "properties": {
          "columns": {"type": "array"},
          "rows": {"type": "array"},
          "total_rows": {"type": "integer"},
          "showing_rows": {"type": "integer"}
        }
      },
      "insights": {
        "type": "array",
        "items": {"type": "string"},
        "description": "AI-generated insights about the data"
      },
      "suggested_followups": {
        "type": "array",
        "items": {"type": "string"},
        "description": "AI-suggested follow-up questions"
      },
      "feedback": {
        "type": "object",
        "nullable": true,
        "properties": {
          "rating": {"type": "integer", "min": 1, "max": 5},
          "helpful": {"type": "boolean"},
          "comment": {"type": "string"}
        }
      },
      "timestamp": {
        "type": "datetime",
        "default": "now()"
      }
    }
  },

  "indexes": [
    {"fields": ["session_id", "timestamp"]},
    {"fields": ["message_type"]}
  ],

  "has_audit_trail": false
}
```

### 2.3 Query Template Entity

```json
{
  "entity_id": "query_template",
  "name": "query_template",
  "display_name": "Query Template",
  "description": "Reusable query templates and saved queries",

  "schema": {
    "type": "object",
    "properties": {
      "template_id": {
        "type": "uuid",
        "required": true,
        "auto_generate": true
      },
      "template_name": {
        "type": "string",
        "required": true,
        "description": "User-friendly name"
      },
      "description": {
        "type": "string",
        "description": "What this query does"
      },
      "category": {
        "type": "string",
        "enum": ["flight_operations", "passenger_stats", "resource_utilization", "performance", "custom"],
        "default": "custom"
      },
      "natural_language_query": {
        "type": "string",
        "required": true,
        "description": "Natural language version"
      },
      "sql_template": {
        "type": "string",
        "description": "Parameterized SQL query"
      },
      "parameters": {
        "type": "array",
        "items": {
          "type": "object",
          "properties": {
            "name": {"type": "string"},
            "type": {"type": "string"},
            "default": {"type": "string"},
            "required": {"type": "boolean"}
          }
        }
      },
      "preferred_visualization": {
        "type": "string",
        "enum": ["bar", "line", "pie", "table", "auto"],
        "default": "auto"
      },
      "is_public": {
        "type": "boolean",
        "default": false,
        "description": "Share with other users"
      },
      "created_by": {"type": "uuid"},
      "usage_count": {
        "type": "integer",
        "default": 0
      },
      "last_used": {
        "type": "datetime",
        "nullable": true
      },
      "tags": {
        "type": "array",
        "items": {"type": "string"}
      }
    }
  },

  "has_audit_trail": true
}
```

### 2.4 Visualization Entity

```json
{
  "entity_id": "visualization",
  "name": "visualization",
  "display_name": "Visualization",
  "description": "Generated chart/graph from query results",

  "schema": {
    "type": "object",
    "properties": {
      "viz_id": {
        "type": "uuid",
        "required": true,
        "auto_generate": true
      },
      "message_id": {
        "type": "uuid",
        "required": true,
        "description": "Associated chat message"
      },
      "session_id": {
        "type": "uuid",
        "required": true
      },
      "viz_type": {
        "type": "string",
        "enum": ["bar", "line", "pie", "donut", "area", "scatter", "table", "heatmap", "timeline", "gauge", "map"],
        "required": true
      },
      "title": {
        "type": "string",
        "description": "Chart title"
      },
      "config": {
        "type": "object",
        "description": "Chart configuration (Plotly/D3 format)",
        "properties": {
          "data": {"type": "object"},
          "layout": {"type": "object"},
          "options": {"type": "object"}
        }
      },
      "image_url": {
        "type": "string",
        "description": "Generated chart image URL"
      },
      "interactive_url": {
        "type": "string",
        "description": "Interactive chart URL"
      },
      "data_summary": {
        "type": "object",
        "properties": {
          "row_count": {"type": "integer"},
          "column_count": {"type": "integer"},
          "data_hash": {"type": "string"}
        }
      },
      "export_formats": {
        "type": "array",
        "items": {"type": "string"},
        "default": ["png", "pdf", "svg"]
      },
      "created_at": {
        "type": "datetime",
        "default": "now()"
      }
    }
  },

  "has_audit_trail": false
}
```

### 2.5 AODB Schema Catalog Entity

```json
{
  "entity_id": "aodb_schema_catalog",
  "name": "aodb_schema_catalog",
  "display_name": "AODB Schema Catalog",
  "description": "Metadata about AODB tables and columns for AI agents",

  "schema": {
    "type": "object",
    "properties": {
      "table_name": {
        "type": "string",
        "required": true,
        "unique": true
      },
      "table_alias": {
        "type": "array",
        "items": {"type": "string"},
        "description": "Alternative names/synonyms"
      },
      "description": {
        "type": "string",
        "required": true,
        "description": "What this table contains"
      },
      "business_domain": {
        "type": "string",
        "enum": ["flight_operations", "passengers", "aircraft", "resources", "performance", "baggage"],
        "required": true
      },
      "columns": {
        "type": "array",
        "required": true,
        "items": {
          "type": "object",
          "properties": {
            "column_name": {"type": "string"},
            "column_aliases": {"type": "array", "items": {"type": "string"}},
            "data_type": {"type": "string"},
            "description": {"type": "string"},
            "is_dimension": {"type": "boolean"},
            "is_measure": {"type": "boolean"},
            "sample_values": {"type": "array"},
            "common_filters": {"type": "array"}
          }
        }
      },
      "common_queries": {
        "type": "array",
        "items": {
          "type": "object",
          "properties": {
            "query_pattern": {"type": "string"},
            "example": {"type": "string"}
          }
        }
      },
      "relationships": {
        "type": "array",
        "items": {
          "type": "object",
          "properties": {
            "related_table": {"type": "string"},
            "join_type": {"type": "string"},
            "join_condition": {"type": "string"}
          }
        }
      },
      "access_restrictions": {
        "type": "object",
        "properties": {
          "requires_permission": {"type": "string"},
          "row_level_security": {"type": "boolean"},
          "masked_columns": {"type": "array"}
        }
      }
    }
  },

  "has_audit_trail": true
}
```

### 2.6 Query Execution Log Entity

```json
{
  "entity_id": "query_execution_log",
  "name": "query_execution_log",
  "display_name": "Query Execution Log",
  "description": "Log of all database queries executed by chatbot",

  "schema": {
    "type": "object",
    "properties": {
      "execution_id": {
        "type": "uuid",
        "required": true,
        "auto_generate": true
      },
      "session_id": {"type": "uuid"},
      "message_id": {"type": "uuid"},
      "user_id": {"type": "uuid"},
      "natural_language_query": {
        "type": "string",
        "required": true
      },
      "generated_sql": {
        "type": "string",
        "required": true
      },
      "execution_status": {
        "type": "string",
        "enum": ["success", "failed", "timeout", "cancelled"],
        "required": true
      },
      "execution_time_ms": {
        "type": "integer"
      },
      "rows_returned": {
        "type": "integer"
      },
      "cache_hit": {
        "type": "boolean",
        "default": false
      },
      "error_message": {
        "type": "string",
        "nullable": true
      },
      "tables_accessed": {
        "type": "array",
        "items": {"type": "string"}
      },
      "timestamp": {
        "type": "datetime",
        "default": "now()"
      }
    }
  },

  "indexes": [
    {"fields": ["user_id", "timestamp"]},
    {"fields": ["execution_status"]}
  ],

  "has_audit_trail": false
}
```

---

## 3. Workflow Definitions

### 3.1 Query Processing Workflow (Main)

```json
{
  "workflow_id": "query_processing_workflow",
  "name": "query_processing_workflow",
  "display_name": "Natural Language Query Processing",
  "description": "Process user query from NL to SQL to visualization",
  "trigger_entity": "chat_message",

  "steps": [
    {
      "step_id": "receive_user_query",
      "step_name": "Receive User Query",
      "task_type": "system",
      "description": "User submits natural language query",

      "action": "create_chat_message",
      "config": {
        "role": "user",
        "message_type": "user_query"
      },

      "next": "understand_intent"
    },

    {
      "step_id": "understand_intent",
      "step_name": "Understand User Intent",
      "task_type": "ai",
      "description": "AI analyzes query intent and extracts entities",

      "agent": "intent_understanding_agent",
      "tools": [
        "nlp_entity_extractor",
        "temporal_parser",
        "query_classifier"
      ],

      "input": {
        "user_query": "{{chat_message.content}}",
        "conversation_context": "{{chat_session.conversation_context}}",
        "previous_messages": "{{chat_session.recent_messages}}"
      },

      "output_schema": {
        "intent_type": "string",
        "confidence": "number",
        "entities": {
          "type": "object",
          "properties": {
            "date_range": "object",
            "airports": "array",
            "airlines": "array",
            "metrics": "array",
            "dimensions": "array",
            "aggregations": "array"
          }
        },
        "clarification_needed": "boolean",
        "clarification_questions": "array"
      },

      "transitions": {
        "if": "clarification_needed == true",
        "then": "ask_clarification",
        "else": "generate_sql"
      }
    },

    {
      "step_id": "ask_clarification",
      "step_name": "Ask Clarification",
      "task_type": "system",
      "description": "Bot asks user for clarification",

      "action": "send_bot_message",
      "config": {
        "message_type": "system_message",
        "content": "{{clarification_questions}}"
      },

      "next": "end"
    },

    {
      "step_id": "generate_sql",
      "step_name": "Generate SQL Query",
      "task_type": "ai",
      "description": "AI converts natural language to SQL",

      "agent": "text_to_sql_agent",
      "tools": [
        "schema_lookup",
        "sql_template_matcher",
        "sql_validator"
      ],

      "input": {
        "user_intent": "{{intent_understanding_output}}",
        "schema_catalog": "{{fetch_aodb_schema}}",
        "conversation_context": "{{chat_session.conversation_context}}"
      },

      "output_schema": {
        "sql_query": "string",
        "confidence": "number",
        "tables_used": "array",
        "explanation": "string",
        "estimated_rows": "integer"
      },

      "transitions": {
        "if": "confidence >= 0.8",
        "then": "validate_sql",
        "else": "request_manual_query"
      }
    },

    {
      "step_id": "validate_sql",
      "step_name": "Validate SQL Query",
      "task_type": "system",
      "description": "Validate SQL for security and correctness",

      "action": "validate_query",
      "config": {
        "checks": [
          "syntax_validation",
          "security_check",
          "permission_check",
          "performance_estimation"
        ]
      },

      "transitions": {
        "if": "validation_passed == true",
        "then": "execute_query",
        "else": "query_validation_failed"
      }
    },

    {
      "step_id": "execute_query",
      "step_name": "Execute Database Query",
      "task_type": "system",
      "description": "Execute SQL query against AODB",

      "action": "execute_database_query",
      "config": {
        "timeout_seconds": 30,
        "max_rows": 10000,
        "use_cache": true,
        "cache_ttl": 300
      },

      "error_handling": {
        "on_timeout": "timeout_error",
        "on_error": "execution_error"
      },

      "next": "analyze_results"
    },

    {
      "step_id": "analyze_results",
      "step_name": "Analyze Query Results",
      "task_type": "ai",
      "description": "AI analyzes data and generates insights",

      "agent": "data_analyzer_agent",
      "tools": [
        "statistical_analyzer",
        "trend_detector",
        "outlier_detector"
      ],

      "input": {
        "query_results": "{{execution_results}}",
        "user_query": "{{original_query}}",
        "data_schema": "{{result_schema}}"
      },

      "output_schema": {
        "summary": "string",
        "key_insights": "array",
        "interesting_findings": "array",
        "data_quality_notes": "array"
      },

      "next": "recommend_visualization"
    },

    {
      "step_id": "recommend_visualization",
      "step_name": "Recommend Visualization Type",
      "task_type": "ai",
      "description": "AI recommends best visualization for data",

      "agent": "visualization_recommender_agent",
      "tools": [
        "data_profiler",
        "viz_selector"
      ],

      "input": {
        "query_results": "{{execution_results}}",
        "data_characteristics": "{{data_profile}}",
        "user_intent": "{{original_intent}}"
      },

      "output_schema": {
        "recommended_viz_type": "string",
        "alternative_viz_types": "array",
        "reasoning": "string",
        "viz_config": "object"
      },

      "next": "generate_visualization"
    },

    {
      "step_id": "generate_visualization",
      "step_name": "Generate Visualization",
      "task_type": "system",
      "description": "Generate chart/graph from data",

      "action": "create_visualization",
      "config": {
        "engine": "plotly",
        "export_formats": ["png", "svg", "interactive"],
        "responsive": true
      },

      "next": "generate_followup_suggestions"
    },

    {
      "step_id": "generate_followup_suggestions",
      "step_name": "Generate Follow-up Suggestions",
      "task_type": "ai",
      "description": "AI suggests related questions user might ask",

      "agent": "suggestion_generator_agent",

      "input": {
        "current_query": "{{user_query}}",
        "query_results": "{{execution_results}}",
        "conversation_history": "{{session_history}}"
      },

      "output_schema": {
        "suggestions": "array",
        "reasoning": "string"
      },

      "next": "send_response"
    },

    {
      "step_id": "send_response",
      "step_name": "Send Response to User",
      "task_type": "system",
      "description": "Send complete response with data, viz, and insights",

      "action": "create_bot_response",
      "config": {
        "include_data_preview": true,
        "include_visualization": true,
        "include_insights": true,
        "include_suggestions": true,
        "include_export_options": true
      },

      "next": "update_session_context"
    },

    {
      "step_id": "update_session_context",
      "step_name": "Update Conversation Context",
      "task_type": "system",
      "description": "Update session with new context from this query",

      "action": "update_context",
      "config": {
        "add_to_history": true,
        "extract_entities": true,
        "update_filters": true
      },

      "next": "end"
    }
  ]
}
```

### 3.2 Multi-Turn Conversation Workflow

```json
{
  "workflow_id": "multi_turn_conversation_workflow",
  "name": "multi_turn_conversation_workflow",
  "display_name": "Multi-Turn Conversation Handler",
  "description": "Handles follow-up questions and context retention",

  "steps": [
    {
      "step_id": "detect_followup",
      "step_name": "Detect Follow-up Question",
      "task_type": "ai",
      "description": "Determine if query is a follow-up to previous question",

      "agent": "context_manager_agent",

      "input": {
        "current_query": "{{user_query}}",
        "previous_messages": "{{session_history}}",
        "conversation_context": "{{session_context}}"
      },

      "output_schema": {
        "is_followup": "boolean",
        "references_previous": "array",
        "inferred_context": "object",
        "resolved_query": "string"
      },

      "transitions": {
        "if": "is_followup == true",
        "then": "merge_context",
        "else": "process_as_new_query"
      }
    },

    {
      "step_id": "merge_context",
      "step_name": "Merge Context from Previous Queries",
      "task_type": "system",
      "description": "Combine current query with previous context",

      "action": "merge_query_context",
      "config": {
        "inherit_filters": true,
        "inherit_time_range": true,
        "inherit_entities": true
      },

      "next": "process_merged_query"
    }
  ]
}
```

### 3.3 Data Export Workflow

```json
{
  "workflow_id": "data_export_workflow",
  "name": "data_export_workflow",
  "display_name": "Data Export Workflow",
  "description": "Export query results to various formats",

  "steps": [
    {
      "step_id": "prepare_export",
      "step_name": "Prepare Data for Export",
      "task_type": "system",
      "description": "Format data for export",

      "action": "format_data",
      "config": {
        "include_metadata": true,
        "apply_formatting": true
      },

      "next": "generate_export_file"
    },

    {
      "step_id": "generate_export_file",
      "step_name": "Generate Export File",
      "task_type": "system",
      "description": "Create export file in requested format",

      "action": "create_export",
      "config": {
        "supported_formats": ["excel", "csv", "pdf", "png"],
        "include_visualizations": true,
        "include_insights": true
      },

      "next": "send_download_link"
    }
  ]
}
```

### 3.4 Scheduled Report Generation (Future)

```json
{
  "workflow_id": "scheduled_report_workflow",
  "name": "scheduled_report_workflow",
  "display_name": "Scheduled Report Generation",
  "description": "Generate reports from saved queries on schedule",

  "steps": [
    {
      "step_id": "execute_template",
      "step_name": "Execute Query Template",
      "task_type": "system",
      "description": "Run saved query template with current parameters",

      "action": "execute_template",

      "next": "generate_report"
    },

    {
      "step_id": "generate_report",
      "step_name": "Generate Report",
      "task_type": "system",
      "description": "Create formatted report with visualizations",

      "action": "create_report",

      "next": "send_report"
    },

    {
      "step_id": "send_report",
      "step_name": "Send Report to Recipients",
      "task_type": "system",
      "description": "Email report to configured recipients",

      "action": "send_notification",
      "notification_template": "scheduled_report_email",

      "next": "end"
    }
  ]
}
```

---

## 4. AI Agents & Tools

### 4.1 Intent Understanding Agent

```json
{
  "agent_id": "intent_understanding_agent",
  "agent_name": "Query Intent Analyzer",
  "agent_type": "understanding",
  "description": "Analyzes user query to understand intent and extract entities",

  "llm_config": {
    "provider": "openai",
    "model": "gpt-4-turbo",
    "temperature": 0.2,
    "max_tokens": 1000
  },

  "system_prompt": "You are an expert at understanding airport operational queries. You extract key information: time ranges, metrics requested, dimensions for grouping, filters, and aggregations. You identify ambiguous queries that need clarification.\n\nAODB Domain Knowledge:\n- Flight operations: arrivals, departures, delays, cancellations\n- Passenger data: counts, demographics, flows\n- Aircraft: types, utilization, turnaround times\n- Resources: gates, baggage, ground handling\n- Performance: on-time performance, SLA compliance",

  "available_tools": [
    "nlp_entity_extractor",
    "temporal_parser",
    "query_classifier"
  ],

  "output_schema": {
    "intent_type": {
      "type": "string",
      "enum": ["data_query", "comparison", "trend_analysis", "aggregation", "lookup", "unclear"]
    },
    "confidence": "number",
    "entities": {
      "type": "object",
      "properties": {
        "date_range": "object",
        "airports": "array",
        "airlines": "array",
        "metrics": "array",
        "dimensions": "array",
        "aggregations": "array"
      }
    },
    "clarification_needed": "boolean",
    "clarification_questions": "array"
  }
}
```

### 4.2 Text-to-SQL Agent

```json
{
  "agent_id": "text_to_sql_agent",
  "agent_name": "Natural Language to SQL Converter",
  "agent_type": "translation",
  "description": "Converts natural language queries to SQL using AODB schema knowledge",

  "llm_config": {
    "provider": "openai",
    "model": "gpt-4-turbo",
    "temperature": 0.1,
    "max_tokens": 2000
  },

  "system_prompt": "You are an expert SQL developer for Airport Operational Databases. You convert natural language queries to efficient, correct SQL.\n\nRules:\n1. Always use appropriate JOINs based on schema relationships\n2. Apply date filters efficiently\n3. Use appropriate aggregations (SUM, COUNT, AVG)\n4. Add GROUP BY when aggregating\n5. Include helpful column aliases\n6. Limit results to reasonable sizes\n7. Consider performance (use indexes, avoid SELECT *)\n8. Return valid PostgreSQL syntax\n\nYou have access to the complete AODB schema catalog with table descriptions, column definitions, and relationships.",

  "available_tools": [
    "schema_lookup",
    "sql_template_matcher",
    "sql_validator",
    "query_optimizer"
  ],

  "output_schema": {
    "sql_query": "string",
    "confidence": "number",
    "tables_used": "array",
    "explanation": "string",
    "estimated_rows": "integer",
    "optimization_notes": "array"
  },

  "examples": [
    {
      "nl_query": "Show me total departures by airline for last week",
      "sql": "SELECT airline, COUNT(*) as total_departures\nFROM flights\nWHERE flight_type = 'departure'\n  AND departure_time >= CURRENT_DATE - INTERVAL '7 days'\nGROUP BY airline\nORDER BY total_departures DESC"
    },
    {
      "nl_query": "What was the average delay yesterday?",
      "sql": "SELECT AVG(delay_minutes) as avg_delay\nFROM flights\nWHERE DATE(scheduled_time) = CURRENT_DATE - 1\n  AND delay_minutes > 0"
    }
  ]
}
```

### 4.3 Data Analyzer Agent

```json
{
  "agent_id": "data_analyzer_agent",
  "agent_name": "Data Insights Generator",
  "agent_type": "analysis",
  "description": "Analyzes query results and generates actionable insights",

  "llm_config": {
    "provider": "openai",
    "model": "gpt-4-turbo",
    "temperature": 0.3
  },

  "system_prompt": "You analyze airport operational data and generate meaningful insights. You identify:\n- Key patterns and trends\n- Outliers and anomalies\n- Comparisons to historical averages\n- Performance issues\n- Improvement opportunities\n\nProvide concise, actionable insights in plain language.",

  "available_tools": [
    "statistical_analyzer",
    "trend_detector",
    "outlier_detector",
    "comparator"
  ],

  "output_schema": {
    "summary": "string",
    "key_insights": "array",
    "interesting_findings": "array",
    "recommendations": "array",
    "data_quality_notes": "array"
  }
}
```

### 4.4 Visualization Recommender Agent

```json
{
  "agent_id": "visualization_recommender_agent",
  "agent_name": "Smart Visualization Recommender",
  "agent_type": "recommendation",
  "description": "Recommends optimal visualization type based on data characteristics",

  "llm_config": {
    "provider": "openai",
    "model": "gpt-4",
    "temperature": 0.2
  },

  "system_prompt": "You recommend the best visualization for data based on:\n- Number of dimensions (categorical variables)\n- Number of measures (numeric values)\n- Data cardinality (unique values)\n- Time series presence\n- User intent\n\nVisualization guidelines:\n- Bar chart: Comparing categories\n- Line chart: Time series, trends\n- Pie/Donut: Part-to-whole, limited categories (<7)\n- Scatter: Correlation between two measures\n- Heatmap: Two dimensions with measure\n- Table: Detailed data, many columns\n- Timeline: Sequential events\n- Map: Geographic data",

  "available_tools": [
    "data_profiler",
    "viz_selector",
    "cardinality_checker"
  ],

  "output_schema": {
    "recommended_viz_type": "string",
    "alternative_viz_types": "array",
    "reasoning": "string",
    "viz_config": {
      "type": "object",
      "properties": {
        "x_axis": "string",
        "y_axis": "string",
        "color_by": "string",
        "sort_by": "string",
        "limit": "integer"
      }
    }
  }
}
```

### 4.5 Context Manager Agent

```json
{
  "agent_id": "context_manager_agent",
  "agent_name": "Conversation Context Manager",
  "agent_type": "context",
  "description": "Manages multi-turn conversation context and resolves references",

  "llm_config": {
    "provider": "openai",
    "model": "gpt-4",
    "temperature": 0.2
  },

  "system_prompt": "You manage conversation context across multiple turns. You:\n1. Detect if a query is a follow-up to previous questions\n2. Resolve pronouns and references (e.g., 'show me the same for arrivals')\n3. Inherit filters and time ranges when appropriate\n4. Detect when user wants to pivot or drill down\n5. Identify when context should be reset\n\nExamples:\n- 'Show me departures today' → standalone query\n- 'What about yesterday?' → follow-up, inherit 'departures', change time\n- 'Break that down by airline' → follow-up, add dimension\n- 'Show me passenger stats' → new topic, reset context",

  "output_schema": {
    "is_followup": "boolean",
    "references_previous": "array",
    "inferred_context": "object",
    "resolved_query": "string",
    "context_reset_needed": "boolean"
  }
}
```

### 4.6 Suggestion Generator Agent

```json
{
  "agent_id": "suggestion_generator_agent",
  "agent_name": "Follow-up Question Suggester",
  "agent_type": "recommendation",
  "description": "Generates relevant follow-up question suggestions",

  "llm_config": {
    "provider": "openai",
    "model": "gpt-4",
    "temperature": 0.4
  },

  "system_prompt": "You suggest relevant follow-up questions based on the current query and results. Suggestions should:\n- Help user explore the data deeper\n- Reveal related insights\n- Enable drill-downs\n- Facilitate comparisons\n- Be concise and actionable\n\nExamples:\nIf query was 'Show me delays today':\n- 'Which airlines had the most delays?'\n- 'Compare with yesterday'\n- 'Show me delay reasons'\n- 'Which routes were most affected?'",

  "output_schema": {
    "suggestions": {
      "type": "array",
      "items": {"type": "string"},
      "maxItems": 5
    },
    "reasoning": "string"
  }
}
```

### 4.7 Tool Definitions

```json
{
  "tools": [
    {
      "tool_id": "schema_lookup",
      "tool_name": "AODB Schema Lookup",
      "description": "Retrieves schema information for tables and columns",
      "input_schema": {
        "query_keywords": "array",
        "intent_entities": "object"
      },
      "output_schema": {
        "relevant_tables": "array",
        "relevant_columns": "array",
        "relationships": "array"
      },
      "implementation": "playbook_engine.tools.aodb.schema_lookup"
    },

    {
      "tool_id": "sql_validator",
      "tool_name": "SQL Query Validator",
      "description": "Validates SQL syntax and security",
      "input_schema": {
        "sql_query": "string"
      },
      "output_schema": {
        "is_valid": "boolean",
        "syntax_errors": "array",
        "security_issues": "array",
        "warnings": "array"
      },
      "implementation": "playbook_engine.tools.sql.validator"
    },

    {
      "tool_id": "data_profiler",
      "tool_name": "Data Profiler",
      "description": "Profiles query results for viz recommendation",
      "input_schema": {
        "data": "array",
        "columns": "array"
      },
      "output_schema": {
        "column_types": "object",
        "cardinality": "object",
        "has_time_series": "boolean",
        "has_geographic": "boolean",
        "row_count": "integer"
      },
      "implementation": "playbook_engine.tools.analytics.data_profiler"
    },

    {
      "tool_id": "temporal_parser",
      "tool_name": "Temporal Expression Parser",
      "description": "Parses relative date expressions",
      "input_schema": {
        "expression": "string"
      },
      "output_schema": {
        "start_date": "datetime",
        "end_date": "datetime",
        "granularity": "string"
      },
      "implementation": "playbook_engine.tools.nlp.temporal_parser",
      "examples": {
        "last week": {"start": "2024-01-15", "end": "2024-01-21"},
        "yesterday": {"start": "2024-01-21 00:00", "end": "2024-01-21 23:59"},
        "Q1 2024": {"start": "2024-01-01", "end": "2024-03-31"}
      }
    },

    {
      "tool_id": "chart_generator",
      "tool_name": "Chart/Graph Generator",
      "description": "Generates interactive charts using Plotly",
      "input_schema": {
        "data": "array",
        "viz_type": "string",
        "config": "object"
      },
      "output_schema": {
        "chart_json": "object",
        "image_url": "string",
        "interactive_url": "string"
      },
      "implementation": "playbook_engine.tools.visualization.chart_generator",
      "supported_types": ["bar", "line", "pie", "scatter", "heatmap", "timeline"]
    }
  ]
}
```

---

## 5. Rules Engine Configuration

### 5.1 Query Security Rules

```json
{
  "rule_set_id": "query_security_rules",
  "name": "Query Security & Access Control",

  "rules": [
    {
      "rule_id": "prevent_dangerous_operations",
      "name": "Block Dangerous SQL Operations",
      "priority": 1,
      "conditions": [
        {"check": "sql_contains_keywords", "keywords": ["DROP", "DELETE", "TRUNCATE", "ALTER", "CREATE"]}
      ],
      "actions": [
        {"type": "reject_query"},
        {"type": "log_security_event", "severity": "high"}
      ]
    },

    {
      "rule_id": "enforce_row_limit",
      "name": "Enforce Maximum Row Limit",
      "priority": 2,
      "actions": [
        {"type": "add_limit_clause", "max_rows": 10000}
      ]
    },

    {
      "rule_id": "data_level_security",
      "name": "Apply Data-Level Security Filters",
      "priority": 1,
      "conditions": [
        {"field": "user.department_id", "operator": "!=", "value": null}
      ],
      "actions": [
        {"type": "add_where_clause", "filter": "department_id = {{user.department_id}}"}
      ]
    },

    {
      "rule_id": "mask_sensitive_columns",
      "name": "Mask Sensitive Data",
      "priority": 1,
      "conditions": [
        {"check": "query_selects_sensitive_columns"}
      ],
      "actions": [
        {"type": "apply_masking", "columns": ["passenger_name", "email", "phone"]}
      ]
    }
  ]
}
```

### 5.2 Query Performance Rules

```json
{
  "rule_set_id": "query_performance_rules",
  "name": "Query Performance Optimization",

  "rules": [
    {
      "rule_id": "require_time_filter",
      "name": "Require Time Range Filter for Large Tables",
      "priority": 2,
      "conditions": [
        {"field": "table_name", "operator": "IN", "value": ["flights", "passengers", "baggage"]},
        {"check": "missing_time_filter"}
      ],
      "actions": [
        {"type": "add_default_time_filter", "range": "last_7_days"},
        {"type": "warn_user", "message": "Added default 7-day filter for performance"}
      ]
    },

    {
      "rule_id": "prevent_cartesian_joins",
      "name": "Prevent Cartesian Product Joins",
      "priority": 1,
      "conditions": [
        {"check": "contains_cross_join_without_filter"}
      ],
      "actions": [
        {"type": "reject_query"},
        {"type": "suggest_fix", "message": "Missing JOIN condition detected"}
      ]
    },

    {
      "rule_id": "use_query_cache",
      "name": "Enable Cache for Identical Queries",
      "priority": 3,
      "conditions": [
        {"check": "query_seen_recently", "within_minutes": 5}
      ],
      "actions": [
        {"type": "use_cached_result"}
      ]
    }
  ]
}
```

### 5.3 Visualization Rules

```json
{
  "rule_set_id": "visualization_rules",
  "name": "Visualization Selection Rules",

  "rules": [
    {
      "rule_id": "time_series_line_chart",
      "name": "Use Line Chart for Time Series",
      "priority": 1,
      "conditions": [
        {"field": "has_time_dimension", "operator": "==", "value": true},
        {"field": "measure_count", "operator": "<=", "value": 3}
      ],
      "actions": [
        {"type": "recommend_viz", "viz_type": "line"}
      ]
    },

    {
      "rule_id": "too_many_categories_table",
      "name": "Use Table for High Cardinality",
      "priority": 2,
      "conditions": [
        {"field": "category_count", "operator": ">", "value": 20}
      ],
      "actions": [
        {"type": "recommend_viz", "viz_type": "table"}
      ]
    },

    {
      "rule_id": "single_value_gauge",
      "name": "Use Gauge for Single Metric",
      "priority": 2,
      "conditions": [
        {"field": "row_count", "operator": "==", "value": 1},
        {"field": "column_count", "operator": "==", "value": 1}
      ],
      "actions": [
        {"type": "recommend_viz", "viz_type": "gauge"}
      ]
    }
  ]
}
```

---

## 6. Triggers & Notifications

### 6.1 Triggers

```json
{
  "triggers": [
    {
      "trigger_id": "user_query_submitted",
      "trigger_name": "User Query Submitted",
      "trigger_type": "event_based",
      "workflow_id": "query_processing_workflow",

      "config": {
        "event": "entity.created",
        "entity_type": "chat_message",
        "condition": "message_type == 'user_query'"
      }
    },

    {
      "trigger_id": "session_inactive_timeout",
      "trigger_name": "Session Inactive Timeout",
      "trigger_type": "time_based",
      "workflow_id": "session_cleanup_workflow",

      "config": {
        "schedule": "0 */6 * * *",
        "check_condition": "last_activity_at < NOW() - INTERVAL '24 hours'"
      }
    },

    {
      "trigger_id": "scheduled_report_trigger",
      "trigger_name": "Scheduled Report Generation",
      "trigger_type": "time_based",
      "workflow_id": "scheduled_report_workflow",

      "config": {
        "schedule": "configurable_per_template",
        "description": "Runs saved query templates on schedule"
      }
    }
  ]
}
```

### 6.2 Notification Templates

```json
{
  "notifications": [
    {
      "notification_id": "query_error_notification",
      "notification_name": "Query Execution Error",
      "notification_type": "in_app",

      "template": {
        "message": "Sorry, I encountered an error processing your query: {{error_message}}. Would you like to try rephrasing?",
        "actions": [
          {"label": "Try Again", "action": "retry"},
          {"label": "Get Help", "action": "show_examples"}
        ]
      }
    },

    {
      "notification_id": "scheduled_report_email",
      "notification_name": "Scheduled Report Email",
      "notification_type": "email",

      "template": {
        "subject": "{{report_name}} - {{date}}",
        "body_template": "scheduled_report.html",
        "variables": [
          "report_name",
          "generated_at",
          "summary",
          "insights"
        ],
        "attachments": [
          {
            "type": "generated_pdf",
            "filename": "{{report_name}}_{{date}}.pdf"
          }
        ]
      }
    },

    {
      "notification_id": "high_usage_alert",
      "notification_name": "High Query Volume Alert",
      "notification_type": "email",

      "template": {
        "subject": "AODB Chatbot: High Query Volume Detected",
        "body_template": "admin_alert.html",
        "variables": [
          "user_id",
          "query_count",
          "time_period"
        ]
      },

      "recipient_config": {
        "to": ["admin@airport.com"],
        "priority": "high"
      }
    }
  ]
}
```

---

## 7. Dashboard & Analytics

### 7.1 Chatbot Performance Metrics

```json
{
  "metrics": [
    {
      "metric_id": "total_queries_today",
      "metric_name": "Total Queries Today",
      "metric_type": "count",
      "entity_type": "query_execution_log",

      "aggregation_config": {
        "filter": {
          "timestamp": {"$gte": "CURRENT_DATE"}
        }
      },

      "display_config": {
        "chart_type": "number_card",
        "color": "blue",
        "icon": "chat",
        "comparison_period": "yesterday"
      }
    },

    {
      "metric_id": "query_success_rate",
      "metric_name": "Query Success Rate",
      "metric_type": "percentage",
      "entity_type": "query_execution_log",

      "aggregation_config": {
        "numerator_filter": {"execution_status": "success"},
        "denominator_filter": {},
        "time_window": "last_24_hours"
      },

      "display_config": {
        "chart_type": "gauge",
        "target": 95,
        "color_ranges": [
          {"min": 0, "max": 80, "color": "red"},
          {"min": 80, "max": 95, "color": "yellow"},
          {"min": 95, "max": 100, "color": "green"}
        ]
      }
    },

    {
      "metric_id": "avg_response_time",
      "metric_name": "Average Response Time",
      "metric_type": "avg",
      "entity_type": "query_execution_log",

      "aggregation_config": {
        "field": "execution_time_ms",
        "filter": {
          "execution_status": "success"
        },
        "time_window": "last_24_hours"
      },

      "display_config": {
        "chart_type": "number_card",
        "format": "milliseconds",
        "color": "green",
        "icon": "clock"
      }
    },

    {
      "metric_id": "cache_hit_rate",
      "metric_name": "Cache Hit Rate",
      "metric_type": "percentage",
      "entity_type": "query_execution_log",

      "aggregation_config": {
        "numerator_filter": {"cache_hit": true},
        "denominator_filter": {},
        "time_window": "last_24_hours"
      },

      "display_config": {
        "chart_type": "gauge",
        "suffix": "%"
      }
    },

    {
      "metric_id": "active_users",
      "metric_name": "Active Users (Last 7 Days)",
      "metric_type": "count_distinct",
      "entity_type": "chat_session",

      "aggregation_config": {
        "field": "user_id",
        "filter": {
          "last_activity_at": {"$gte": "CURRENT_DATE - INTERVAL '7 days'"}
        }
      },

      "display_config": {
        "chart_type": "number_card",
        "color": "purple"
      }
    },

    {
      "metric_id": "queries_over_time",
      "metric_name": "Queries Over Time (24 Hours)",
      "metric_type": "time_series",
      "entity_type": "query_execution_log",

      "aggregation_config": {
        "time_window": "last_24_hours",
        "groupBy": "hour",
        "aggregation": "count"
      },

      "display_config": {
        "chart_type": "line_chart",
        "x_axis": "hour",
        "y_axis": "count"
      }
    },

    {
      "metric_id": "top_query_topics",
      "metric_name": "Top Query Topics",
      "metric_type": "ranked",
      "entity_type": "chat_message",

      "aggregation_config": {
        "field": "intent.intent_type",
        "aggregation": "count",
        "limit": 5,
        "order": "desc",
        "time_window": "last_7_days"
      },

      "display_config": {
        "chart_type": "horizontal_bar"
      }
    },

    {
      "metric_id": "most_used_tables",
      "metric_name": "Most Queried AODB Tables",
      "metric_type": "ranked",
      "entity_type": "query_execution_log",

      "aggregation_config": {
        "field": "tables_accessed",
        "aggregation": "count",
        "limit": 10,
        "order": "desc"
      },

      "display_config": {
        "chart_type": "horizontal_bar"
      }
    },

    {
      "metric_id": "viz_type_distribution",
      "metric_name": "Visualization Type Distribution",
      "metric_type": "count",
      "entity_type": "visualization",

      "aggregation_config": {
        "groupBy": "viz_type",
        "time_window": "last_7_days"
      },

      "display_config": {
        "chart_type": "pie_chart"
      }
    },

    {
      "metric_id": "user_satisfaction",
      "metric_name": "User Satisfaction Score",
      "metric_type": "avg",
      "entity_type": "chat_message",

      "aggregation_config": {
        "field": "feedback.rating",
        "filter": {
          "feedback.rating": {"$ne": null}
        },
        "time_window": "last_30_days"
      },

      "display_config": {
        "chart_type": "gauge",
        "max": 5,
        "target": 4.5,
        "suffix": " / 5"
      }
    }
  ]
}
```

---

## 8. Integration Points

### 8.1 AODB Database Integration

```json
{
  "integration_id": "aodb_database",
  "integration_type": "database",
  "provider": "postgresql",
  "description": "Airport Operational Database connection",

  "config": {
    "connection": {
      "host": "aodb.airport.com",
      "port": 5432,
      "database": "aodb_prod",
      "schema": "operations",
      "ssl": true,
      "pool_size": 10
    },
    "read_only": true,
    "query_timeout": 30,
    "max_rows": 10000
  },

  "security": {
    "authentication": {
      "type": "credentials",
      "credentials_ref": "vault://aodb_readonly_credentials"
    },
    "row_level_security": true,
    "column_masking": ["passenger_name", "email", "phone_number"]
  },

  "schema_catalog": {
    "auto_sync": true,
    "sync_frequency": "daily",
    "include_views": true,
    "include_statistics": true
  }
}
```

### 8.2 Visualization Engine Integration

```json
{
  "integration_id": "visualization_engine",
  "integration_type": "visualization",
  "provider": "plotly",
  "description": "Interactive chart generation",

  "config": {
    "library": "plotly.js",
    "export_formats": ["png", "svg", "pdf", "html"],
    "responsive": true,
    "theme": "airport_theme",
    "default_colors": ["#1f77b4", "#ff7f0e", "#2ca02c", "#d62728", "#9467bd"]
  },

  "cdn": "https://cdn.plot.ly/plotly-2.18.0.min.js"
}
```

### 8.3 LLM Provider Integration

```json
{
  "integration_id": "llm_provider",
  "integration_type": "llm",
  "provider": "openai",
  "description": "GPT-4 for NL processing and SQL generation",

  "config": {
    "api_endpoint": "https://api.openai.com/v1/chat/completions",
    "models": {
      "intent_understanding": "gpt-4-turbo",
      "text_to_sql": "gpt-4-turbo",
      "data_analysis": "gpt-4-turbo",
      "context_management": "gpt-4"
    },
    "rate_limits": {
      "requests_per_minute": 100,
      "tokens_per_minute": 50000
    }
  },

  "authentication": {
    "type": "api_key",
    "credentials_ref": "vault://openai_api_key"
  }
}
```

---

## 9. Example Conversational Flows

### Flow 1: Simple Query
```
User: "Show me total flights today"

Bot: [Processing...]

     Generated SQL:
     SELECT COUNT(*) as total_flights
     FROM flights
     WHERE DATE(scheduled_time) = CURRENT_DATE

     Result: 342 flights

     [Gauge visualization showing 342]

     Insights:
     - Total of 342 flights today (175 arrivals, 167 departures)
     - 8% higher than yesterday (317 flights)
     - Peak hours: 6-8 AM (45 flights), 4-6 PM (52 flights)

     Follow-up suggestions:
     🔹 "Show me delays"
     🔹 "Break down by airline"
     🔹 "Compare with last week"
```

### Flow 2: Multi-Turn Conversation
```
User: "Show me delays for departures today"

Bot: [Bar chart showing delays by airline]

     Insights:
     - 23 flights delayed (6.7% of total departures)
     - Average delay: 28 minutes
     - Airline X has highest delays (8 flights)

User: "What about arrivals?"

Bot: [Understands context: user wants delays for arrivals]

     [Bar chart showing arrival delays]

     Insights:
     - 31 flights delayed (8.8% of total arrivals)
     - Average delay: 35 minutes (7 min more than departures)
     - Airline Y has highest delays (11 flights)

User: "Show me the trend for the week"

Bot: [Inherits: delays, both arr+dep, weekly view]

     [Line chart showing daily delay trends]

     Insights:
     - Delays peaked on Tuesday (18% of flights)
     - Weekend has lower delays (4-5%)
     - Weather-related delays on Monday affected 12 flights
```

### Flow 3: Complex Analytics
```
User: "Which routes have the worst on-time performance this month?"

Bot: [Table showing routes with OTP metrics]

     SQL Generated:
     SELECT
       origin || ' -> ' || destination as route,
       COUNT(*) as total_flights,
       SUM(CASE WHEN delay_minutes <= 15 THEN 1 ELSE 0 END) as on_time,
       ROUND(100.0 * SUM(CASE WHEN delay_minutes <= 15 THEN 1 ELSE 0 END) / COUNT(*), 1) as otp_percentage
     FROM flights
     WHERE DATE_TRUNC('month', scheduled_time) = DATE_TRUNC('month', CURRENT_DATE)
     GROUP BY origin, destination
     HAVING COUNT(*) >= 10
     ORDER BY otp_percentage ASC
     LIMIT 10

     [Table visualization]

     Insights:
     - DEL -> BOM has lowest OTP: 67.3% (20 of 30 flights delayed)
     - Weather impacted 40% of delays on this route
     - Morning flights (6-9 AM) have better OTP (82%) vs afternoon (65%)

     Recommendations:
     - Consider adjusting DEL-BOM schedule
     - Investigate ground handling delays
     - Review crew scheduling for afternoon flights
```

---

## 10. Summary: AODB Chatbot Playbook

### **Key Features**

✅ **Natural Language Interface**
- No SQL knowledge required
- Conversational interaction
- Context-aware responses

✅ **AI-Powered Query Translation**
- Text-to-SQL conversion
- Schema-aware generation
- Multi-table joins handled automatically

✅ **Intelligent Visualization**
- Auto-recommends chart type
- Data-driven viz selection
- Interactive charts
- Multiple export formats

✅ **Multi-Turn Conversations**
- Context retention across queries
- Follow-up question handling
- Reference resolution ("show me the same for...")
- Smart suggestions

✅ **Real-Time Analytics**
- Live AODB data access
- Query caching for performance
- Sub-second responses
- Up to 10K rows per query

✅ **AI-Generated Insights**
- Automatic data analysis
- Trend detection
- Anomaly identification
- Actionable recommendations

✅ **Security & Access Control**
- Row-level security
- Column masking
- Query validation
- Data-level permissions

✅ **Self-Service Analytics**
- Save query templates
- Share with team
- Schedule reports
- Export capabilities

---

## 11. Architecture Validation: 4 Playbooks Comparison

| Aspect | CapEx | UCR | PO Alerting | AODB Chatbot |
|--------|-------|-----|-------------|--------------|
| **Interface** | Forms | Forms | Forms | Chat |
| **Workflow** | Linear approval | Cyclical billing | Schedule-based | Conversational |
| **AI Focus** | Proposal analysis | Anomaly detection | Document extraction | NL-to-SQL, insights |
| **User Experience** | Structured | Guided | Upload & configure | Open-ended queries |
| **Data Source** | Internal DB | IoT + DB | Documents (PDF) | Real-time DB |
| **Output** | Approval decision | Bills, alerts | Alerts, reports | Data + Visualizations |
| **Interaction** | One-time | Recurring | Scheduled | On-demand |
| **Context** | Stateless | Session-based | Independent | Multi-turn stateful |
| **Automation** | Routing, approval | Full automation | Extraction, scheduling | Query translation, viz |
| **Human Tasks** | Approvals, reviews | Field work | Upload, configure | Ask questions |
| **Real-Time** | No | Yes (IoT) | No | Yes (query execution) |
| **Visualization** | Dashboard only | Dashboard + charts | Dashboard + reports | Dynamic per query |
| **Learning Curve** | Medium | Low | Low | Very Low |

---

## 12. What AODB Chatbot Validates

### ✅ **Conversational Workflows**
- Non-linear, user-driven interactions
- Multi-turn context management
- Dynamic workflow paths

### ✅ **Real-Time Data Access**
- Live database querying
- Sub-second response times
- Query result caching

### ✅ **AI Orchestration**
- Multi-agent collaboration (6 specialized agents)
- Sequential agent execution (Intent → SQL → Analysis → Viz → Suggestions)
- Context passing between agents

### ✅ **Dynamic Output Generation**
- Visualization type varies by data
- Chart configuration auto-generated
- Multiple export formats

### ✅ **Natural Language Processing**
- Intent understanding
- Entity extraction
- Temporal parsing
- Text-to-SQL translation

### ✅ **Stateful Sessions**
- Conversation history
- Context accumulation
- Reference resolution

### ✅ **Security at Multiple Levels**
- Query validation
- Row-level security
- Column masking
- Permission enforcement

---

## 🎉 **4 Complete Playbooks Designed!**

We now have comprehensive designs for:

1. ✅ **CapEx Management** - Approval workflow
2. ✅ **UCR** - IoT + billing + field ops
3. ✅ **PO Alerting** - Document extraction + alerts
4. ✅ **AODB Chatbot** - Conversational analytics

**Architecture is validated for:**
- Linear workflows
- Cyclical operations
- Scheduled automation
- Conversational AI
- Real-time querying
- Document processing
- IoT integration
- Multi-agent orchestration
- Dynamic visualizations
- Multi-turn conversations

All using the same **Playbook Architecture**! 🚀

Ready to start implementation or design more use cases?
