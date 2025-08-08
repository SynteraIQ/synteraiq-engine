# Demos and Examples

This directory contains all demonstration code, examples, and tutorials for the SynteraIQ Engine.

## Directory Structure

```
demos/
├── flow/                # Flow/workflow system demos
│   ├── examples/       # Example implementations
│   │   ├── agents/     # Agent pattern examples
│   │   ├── workflows/  # Workflow definition examples
│   │   └── activities/ # Activity implementation examples
│   └── tutorials/      # Step-by-step tutorials
├── api/                # API usage examples
│   ├── postman/        # Postman collections
│   └── scripts/        # Example API scripts
├── integrations/       # Integration examples
│   ├── temporal/       # Temporal workflow examples
│   └── external/       # External system integrations
└── README.md           # This file
```

## Purpose

This directory serves multiple purposes:

1. **Learning Resources**: Tutorials and examples for developers
2. **Historical Reference**: Previous versions of enhanced code
3. **Pattern Examples**: Different implementation approaches
4. **Integration Guides**: How to integrate with external systems

## Guidelines

### For Developers:
- All demo code should be runnable with clear instructions
- Include README files in each subdirectory explaining the contents
- Use absolute imports when referencing production code
- Add comments explaining key concepts

### For Code Enhancement:
- When enhancing production code, move old versions here for reference
- Preserve working examples of different patterns
- Document why enhancements were made

### For Integration:
- Provide complete examples of system integrations
- Include configuration examples
- Document prerequisites and setup steps

## Current Contents

### Flow Examples
- **agents/**: Various agent implementation patterns including approval strategies
- **workflows/**: Sample workflow definitions for different use cases

### API Examples
- **postman/**: Postman collections for testing API endpoints
- **scripts/**: Python scripts demonstrating API usage

## Running Examples

Most examples can be run independently. Check individual README files for specific instructions.

## Note

**These are examples and demos only - not for production use.**

For production implementations, see the main source directories:
- `/flow/` - Core workflow engine
- `/core_platform/` - Platform services
- `/api_gateway/` - API endpoints
- `/assistants/` - Business domain assistants