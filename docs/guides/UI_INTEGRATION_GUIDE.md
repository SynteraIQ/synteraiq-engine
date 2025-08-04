# UI Integration Guide: Autofill System v2

## Overview

This guide explains how to integrate your frontend with the new agent-based autofill system while maintaining backward compatibility with existing UI components.

## Quick Start for Existing UI

### For Immediate Migration (Recommended)

Simply change your endpoint URLs from:
- `/api/capex/autofill/proposal` → `/api/capex/autofill/v2`
- `/api/capex/autofill/full` → `/api/capex/autofill/v2-with-files`

**Benefits:**
- ✅ Same request/response format
- ✅ Higher accuracy with agent system
- ✅ Automatic fallback to legacy system on errors
- ✅ Additional metadata for performance tracking

## Available Endpoints

### 1. Enhanced Endpoints (Recommended for Migration)

#### Text-based Autofill
```typescript
// POST /api/capex/autofill/v2
interface AutoFillRequest {
  user_text: string;
  text_extracted_from_file?: string;
  similar_examples?: string;
  temperature?: number;
  model?: string;
}

interface AutoFillResponse {
  suggestion: {
    Description: string;
    "Cost Details": string;
    Justification: string;
    "Project Name": string;
    Department: string;
    Timeline: string;
    "Expected ROI": string;
    Priority: string;
    "Project Type": string;
  };
  metadata: {
    version: "v2-agents";
    processing_time: number;
    overall_confidence: number;
    completed_steps: string[];
    errors: any[];
    timestamp: string;
  };
}
```

#### File-based Autofill
```typescript
// POST /api/capex/autofill/v2-with-files
// Form data: user_notes (string) + files (File[])
// Response: Same as above
```

### 2. Native Agent Endpoints (For New UI Development)

#### Advanced Text Processing
```typescript
// POST /api/v2/capex/auto-fill
interface CapExAutoFillRequest {
  user_context: string; // min 10, max 10000 chars
}

interface CapExFormResponse {
  success: boolean;
  capex_form: Record<string, any>;
  processing_time: number;
  overall_confidence: number;
  completed_steps: string[];
  errors: Array<{[key: string]: any}>;
  timestamp: string;
}
```

#### Advanced File Processing
```typescript
// POST /api/v2/capex/auto-fill-with-files
// Form data: user_context (string) + files (File[], max 10, 50MB total)
// Response: Same as above
```

### 3. Assistant Engine Endpoints

#### Generic Assistant Processing
```typescript
// POST /assistants/process
interface ProcessRequest {
  assistant_type: "capex" | "opex";
  user_input: string;
  user_id: string;
  context?: Record<string, any>;
}

interface ProcessResponse {
  assistant_type: string;
  suggestions: Record<string, {
    suggested_value: any;
    confidence: number;
    reasoning: string;
    alternatives: any[];
  }>;
  overall_confidence: number;
  processing_time_ms: number;
  success: boolean;
  error_message?: string;
}
```

## Frontend Integration Examples

### React/TypeScript Example

```typescript
import { useState } from 'react';

interface AutofillService {
  // Enhanced endpoint (recommended for migration)
  async enhancedAutofill(userText: string, fileText?: string) {
    const response = await fetch('/api/capex/autofill/v2', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({
        user_text: userText,
        text_extracted_from_file: fileText || "",
      }),
    });
    return response.json();
  }

  // Enhanced file upload
  async enhancedAutofillWithFiles(files: File[], userNotes: string) {
    const formData = new FormData();
    formData.append('user_notes', userNotes);
    files.forEach(file => formData.append('files', file));

    const response = await fetch('/api/capex/autofill/v2-with-files', {
      method: 'POST',
      body: formData,
    });
    return response.json();
  }

  // Native agent endpoint (for new features)
  async nativeAgentAutofill(userContext: string) {
    const response = await fetch('/api/v2/capex/auto-fill', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ user_context: userContext }),
    });
    return response.json();
  }
}

// Usage in component
function CapexForm() {
  const [formData, setFormData] = useState({});
  const [confidence, setConfidence] = useState(0);
  const [loading, setLoading] = useState(false);

  const handleAutofill = async (userInput: string) => {
    setLoading(true);
    try {
      const result = await autofillService.enhancedAutofill(userInput);
      
      // Update form with suggestions
      setFormData(result.suggestion);
      
      // Show confidence and metadata to user
      setConfidence(result.metadata.overall_confidence);
      console.log('Processing time:', result.metadata.processing_time);
      console.log('Completed steps:', result.metadata.completed_steps);
      
    } catch (error) {
      console.error('Autofill failed:', error);
    } finally {
      setLoading(false);
    }
  };

  return (
    <div>
      {/* Your form UI */}
      <button onClick={() => handleAutofill(userInput)} disabled={loading}>
        {loading ? 'Processing...' : 'Auto-fill Form'}
      </button>
      
      {confidence > 0 && (
        <div className="confidence-indicator">
          Confidence: {(confidence * 100).toFixed(1)}%
        </div>
      )}
    </div>
  );
}
```

### Vue.js Example

```vue
<template>
  <div>
    <form @submit.prevent="handleAutofill">
      <textarea v-model="userInput" placeholder="Describe your project..."></textarea>
      <input type="file" multiple @change="handleFiles" />
      <button type="submit" :disabled="loading">
        {{ loading ? 'Processing...' : 'Auto-fill' }}
      </button>
    </form>
    
    <div v-if="confidence > 0" class="metadata">
      <p>Confidence: {{ (confidence * 100).toFixed(1) }}%</p>
      <p>Processing time: {{ processingTime }}s</p>
    </div>
    
    <!-- Form fields populated by autofill -->
    <div class="form-fields">
      <input v-model="formData.Description" placeholder="Description" />
      <input v-model="formData['Cost Details']" placeholder="Cost Details" />
      <input v-model="formData.Justification" placeholder="Justification" />
      <!-- Add other fields as needed -->
    </div>
  </div>
</template>

<script>
export default {
  data() {
    return {
      userInput: '',
      files: [],
      formData: {},
      confidence: 0,
      processingTime: 0,
      loading: false,
    };
  },
  methods: {
    async handleAutofill() {
      this.loading = true;
      try {
        let result;
        
        if (this.files.length > 0) {
          // Use file endpoint
          const formData = new FormData();
          formData.append('user_notes', this.userInput);
          this.files.forEach(file => formData.append('files', file));
          
          const response = await fetch('/api/capex/autofill/v2-with-files', {
            method: 'POST',
            body: formData,
          });
          result = await response.json();
        } else {
          // Use text endpoint
          const response = await fetch('/api/capex/autofill/v2', {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({
              user_text: this.userInput,
            }),
          });
          result = await response.json();
        }
        
        this.formData = result.suggestion;
        this.confidence = result.metadata.overall_confidence;
        this.processingTime = result.metadata.processing_time;
        
      } catch (error) {
        console.error('Autofill failed:', error);
      } finally {
        this.loading = false;
      }
    },
    
    handleFiles(event) {
      this.files = Array.from(event.target.files);
    },
  },
};
</script>
```

## Migration Strategy

### Phase 1: Seamless Migration (No UI Changes)
1. Update API endpoints to `/autofill/v2` variants
2. Use existing response format handling
3. Optionally display confidence scores and processing metadata
4. Monitor performance improvements

### Phase 2: Enhanced Features (Optional UI Updates)
1. Add confidence indicators to form fields
2. Display processing steps to users
3. Show error recovery information
4. Add retry mechanisms for failed requests

### Phase 3: Native Agent Integration (New UI Development)
1. Use `/api/v2/capex/auto-fill` endpoints
2. Implement field-by-field confidence display
3. Add agent status monitoring
4. Implement custom workflows with individual agents

## Error Handling

### Automatic Fallback
The v2 endpoints automatically fall back to legacy systems on errors:

```typescript
// The v2 endpoints handle this automatically
try {
  // Attempt with agent system
  result = await processWithAgents(input);
} catch (error) {
  // Automatic fallback to legacy system
  console.log('Falling back to legacy system');
  result = await processWithLegacySystem(input);
}
```

### Manual Error Handling
```typescript
async function robustAutofill(userInput: string) {
  try {
    // Try enhanced endpoint first
    const result = await fetch('/api/capex/autofill/v2', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ user_text: userInput }),
    });
    
    if (!result.ok) throw new Error('Enhanced autofill failed');
    return await result.json();
    
  } catch (enhancedError) {
    console.warn('Enhanced autofill failed, trying legacy:', enhancedError);
    
    try {
      // Fallback to legacy endpoint
      const result = await fetch('/api/capex/autofill/proposal', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ user_text: userInput }),
      });
      return await result.json();
      
    } catch (legacyError) {
      console.error('All autofill methods failed:', legacyError);
      throw new Error('Autofill service unavailable');
    }
  }
}
```

## Performance Monitoring

### Tracking API Performance
```typescript
function trackAutofillPerformance(metadata: any) {
  // Send to your analytics service
  analytics.track('autofill_performance', {
    version: metadata.version,
    confidence: metadata.overall_confidence,
    processing_time: metadata.processing_time,
    completed_steps: metadata.completed_steps.length,
    has_errors: metadata.errors.length > 0,
  });
}
```

### User Experience Metrics
```typescript
function trackUserExperience(
  userSatisfaction: number, 
  fieldsModified: string[],
  finalConfidence: number
) {
  analytics.track('autofill_user_experience', {
    user_satisfaction: userSatisfaction,
    fields_modified: fieldsModified.length,
    accuracy_perception: finalConfidence,
  });
}
```

## API Endpoint Summary

| Endpoint | Purpose | Migration Status | Response Format |
|----------|---------|------------------|-----------------|
| `/api/capex/autofill/v2` | Enhanced text autofill | **Recommended** | Legacy + metadata |
| `/api/capex/autofill/v2-with-files` | Enhanced file autofill | **Recommended** | Legacy + metadata |
| `/api/v2/capex/auto-fill` | Native agent text | Advanced | Native agent format |
| `/api/v2/capex/auto-fill-with-files` | Native agent files | Advanced | Native agent format |
| `/assistants/process` | Generic assistant | Specialized | Field-specific format |
| `/api/capex/autofill/proposal` | Legacy text | Deprecated | Legacy format |
| `/api/capex/autofill/full` | Legacy files | Deprecated | Legacy format |

## Testing Your Integration

### Test Endpoints
```bash
# Check available endpoints
curl http://localhost:5002/api/capex/endpoints

# Test enhanced autofill
curl -X POST http://localhost:5002/api/capex/autofill/v2 \
  -H "Content-Type: application/json" \
  -d '{"user_text": "We need new laptops for the development team, estimated cost $50000"}'

# Test agent status
curl http://localhost:5002/api/v2/capex/agents/status

# Test assistant fields
curl http://localhost:5002/assistants/capex/fields
```

### Integration Checklist
- [ ] Update API endpoint URLs
- [ ] Handle new response format with metadata
- [ ] Add confidence score display
- [ ] Implement error handling and fallbacks
- [ ] Test file upload functionality
- [ ] Monitor performance metrics
- [ ] Update user documentation

## Support and Documentation

- **API Documentation**: `http://localhost:5002/docs`
- **Endpoint Discovery**: `GET /api/capex/endpoints`
- **Agent Status**: `GET /api/v2/capex/agents/status`
- **Health Check**: `GET /api/v2/capex/health`

For questions or issues, check the server logs for detailed error information and performance metrics.