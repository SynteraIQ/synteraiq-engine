/**
 * Advanced CapEx Agent Service
 * 
 * Comprehensive TypeScript service for integrating with the advanced agent endpoints.
 * Provides real-time streaming, agent monitoring, and custom workflow capabilities.
 */

import { EventSource } from 'eventsource';

// Type Definitions
export interface AgentStatus {
  agent_name: string;
  status: 'active' | 'inactive' | 'error';
  capabilities: string[];
  last_used?: string;
}

export interface SystemMetrics {
  uptime: number;
  total_requests: number;
  success_rate: number;
  avg_response_time: number;
  active_agents: number;
  memory_usage: number;
  cpu_usage: number;
}

export interface AgentMetrics {
  agent_name: string;
  total_executions: number;
  success_rate: number;
  avg_processing_time: number;
  avg_confidence: number;
  last_execution?: string;
}

export interface CapExForm {
  project_name?: string;
  estimated_cost?: string;
  description?: string;
  business_case?: string;
  department?: string;
  timeline_months?: string;
  expected_roi?: string;
  priority?: string;
  project_type?: string;
  proposal_number?: string;
}

export interface StreamingResponse {
  type: 'start' | 'progress' | 'complete' | 'error';
  step?: string;
  description?: string;
  progress?: number;
  data?: any;
  accumulated_data?: CapExForm;
  result?: any;
  error?: string;
  timestamp?: string;
}

export interface BenchmarkResult {
  agent_name: string;
  total_runs: number;
  successful_runs: number;
  success_rate: number;
  avg_processing_time: number;
  avg_confidence: number;
  detailed_results: Array<{
    iteration: number;
    success: boolean;
    confidence: number;
    processing_time_ms: number;
    error?: string;
  }>;
}

export interface CustomWorkflowResult {
  success: boolean;
  workflow_results: Record<string, any>;
  combined_form: CapExForm;
  overall_confidence: number;
  execution_order: string[];
  parallel_execution: boolean;
  errors: Array<{ agent: string; error: string }>;
  timestamp: string;
}

/**
 * Advanced CapEx Agent Service Class
 */
export class AdvancedCapExAgentService {
  private baseUrl: string;
  private eventSources: Map<string, EventSource> = new Map();

  constructor(baseUrl: string = 'http://localhost:5002') {
    this.baseUrl = baseUrl;
  }

  // === Basic Agent Operations ===

  /**
   * Get status of all available agents
   */
  async getAgentStatus(): Promise<AgentStatus[]> {
    const response = await fetch(`${this.baseUrl}/api/v2/capex/agents/status`);
    if (!response.ok) throw new Error(`HTTP ${response.status}: ${response.statusText}`);
    return response.json();
  }

  /**
   * Get detailed agent performance metrics
   */
  async getAgentMetrics(): Promise<{
    success: boolean;
    metrics: AgentMetrics[];
    system_metrics: SystemMetrics;
    timestamp: string;
  }> {
    const response = await fetch(`${this.baseUrl}/api/v3/capex/agents/metrics`);
    if (!response.ok) throw new Error(`HTTP ${response.status}: ${response.statusText}`);
    return response.json();
  }

  /**
   * Process CapEx autofill using native agent system
   */
  async processCapExAutofill(userContext: string): Promise<{
    success: boolean;
    capex_form: CapExForm;
    processing_time: number;
    overall_confidence: number;
    completed_steps: string[];
    errors: any[];
    timestamp: string;
  }> {
    const response = await fetch(`${this.baseUrl}/api/v2/capex/auto-fill`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ user_context: userContext })
    });
    
    if (!response.ok) throw new Error(`HTTP ${response.status}: ${response.statusText}`);
    return response.json();
  }

  /**
   * Process CapEx autofill with file uploads
   */
  async processCapExAutofillWithFiles(
    userContext: string, 
    files: File[]
  ): Promise<{
    success: boolean;
    capex_form: CapExForm;
    processing_time: number;
    overall_confidence: number;
    completed_steps: string[];
    errors: any[];
    timestamp: string;
  }> {
    const formData = new FormData();
    formData.append('user_context', userContext);
    files.forEach(file => formData.append('files', file));

    const response = await fetch(`${this.baseUrl}/api/v2/capex/auto-fill-with-files`, {
      method: 'POST',
      body: formData
    });
    
    if (!response.ok) throw new Error(`HTTP ${response.status}: ${response.statusText}`);
    return response.json();
  }

  // === Advanced Features ===

  /**
   * Stream CapEx autofill processing with real-time updates
   */
  streamCapExAutofill(
    userContext: string,
    onProgress: (data: StreamingResponse) => void,
    onComplete: (data: StreamingResponse) => void,
    onError: (error: string) => void
  ): () => void {
    const eventSource = new EventSource(`${this.baseUrl}/api/v3/capex/stream-autofill`, {
      headers: {
        'Content-Type': 'application/json'
      }
    });

    const streamId = `stream-${Date.now()}`;
    this.eventSources.set(streamId, eventSource);

    eventSource.onmessage = (event) => {
      try {
        const data: StreamingResponse = JSON.parse(event.data);
        
        switch (data.type) {
          case 'start':
            onProgress(data);
            break;
          case 'progress':
            onProgress(data);
            break;
          case 'complete':
            onComplete(data);
            this.closeStream(streamId);
            break;
          case 'error':
            onError(data.error || 'Unknown streaming error');
            this.closeStream(streamId);
            break;
        }
      } catch (error) {
        onError(`Failed to parse streaming data: ${error}`);
      }
    };

    eventSource.onerror = (error) => {
      onError(`Stream connection error: ${error}`);
      this.closeStream(streamId);
    };

    // Return cleanup function
    return () => this.closeStream(streamId);
  }

  /**
   * Benchmark all agents with test data
   */
  async benchmarkAgents(
    testContext: string,
    iterations: number = 5
  ): Promise<{
    success: boolean;
    benchmark_results: Record<string, BenchmarkResult>;
    test_context: string;
    iterations: number;
    timestamp: string;
  }> {
    const formData = new FormData();
    formData.append('test_context', testContext);
    formData.append('iterations', iterations.toString());

    const response = await fetch(`${this.baseUrl}/api/v3/capex/agents/benchmark`, {
      method: 'POST',
      body: formData
    });
    
    if (!response.ok) throw new Error(`HTTP ${response.status}: ${response.statusText}`);
    return response.json();
  }

  /**
   * Create and execute custom workflow with specific agents
   */
  async createCustomWorkflow(
    agents: string[],
    userContext: string,
    parallelExecution: boolean = false
  ): Promise<CustomWorkflowResult> {
    const formData = new FormData();
    agents.forEach(agent => formData.append('agents', agent));
    formData.append('user_context', userContext);
    formData.append('parallel_execution', parallelExecution.toString());

    const response = await fetch(`${this.baseUrl}/api/v3/capex/workflow/custom`, {
      method: 'POST',
      body: formData
    });
    
    if (!response.ok) throw new Error(`HTTP ${response.status}: ${response.statusText}`);
    return response.json();
  }

  /**
   * Test individual agent with specific input
   */
  async testAgent(
    agentName: string,
    testInput: Record<string, any>,
    iterations: number = 1
  ): Promise<{
    success: boolean;
    agent_name: string;
    test_summary: {
      total_tests: number;
      successful_tests: number;
      success_rate: number;
      avg_processing_time: number;
      avg_confidence: number;
    };
    detailed_results: any[];
    timestamp: string;
  }> {
    const response = await fetch(`${this.baseUrl}/api/v3/capex/agents/${agentName}/test`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ ...testInput, iterations })
    });
    
    if (!response.ok) throw new Error(`HTTP ${response.status}: ${response.statusText}`);
    return response.json();
  }

  /**
   * Monitor system in real-time with Server-Sent Events
   */
  monitorSystemLive(
    onUpdate: (data: {
      timestamp: string;
      system_status: any;
      agent_count: number;
      available_agents: string[];
      system_metrics: SystemMetrics;
    }) => void,
    onError: (error: string) => void
  ): () => void {
    const eventSource = new EventSource(`${this.baseUrl}/api/v3/capex/monitoring/live`);
    const monitorId = `monitor-${Date.now()}`;
    this.eventSources.set(monitorId, eventSource);

    eventSource.onmessage = (event) => {
      try {
        const data = JSON.parse(event.data);
        if (data.error) {
          onError(data.error);
        } else {
          onUpdate(data);
        }
      } catch (error) {
        onError(`Failed to parse monitoring data: ${error}`);
      }
    };

    eventSource.onerror = (error) => {
      onError(`Monitoring connection error: ${error}`);
    };

    return () => this.closeStream(monitorId);
  }

  // === Utility Methods ===

  /**
   * Close a specific event stream
   */
  private closeStream(streamId: string): void {
    const eventSource = this.eventSources.get(streamId);
    if (eventSource) {
      eventSource.close();
      this.eventSources.delete(streamId);
    }
  }

  /**
   * Close all active event streams
   */
  closeAllStreams(): void {
    this.eventSources.forEach(eventSource => eventSource.close());
    this.eventSources.clear();
  }

  /**
   * Get health status of the agent system
   */
  async getSystemHealth(): Promise<{
    status: string;
    service: string;
    agents_registered: number;
    capabilities_available: number;
    response_time_ms: number;
    timestamp: string;
    version: string;
  }> {
    const response = await fetch(`${this.baseUrl}/api/v2/capex/health`);
    if (!response.ok) throw new Error(`HTTP ${response.status}: ${response.statusText}`);
    return response.json();
  }
}

// === React Hooks for Easy Integration ===

/**
 * React hook for CapEx autofill with streaming
 */
export function useStreamingCapExAutofill() {
  const [isProcessing, setIsProcessing] = useState(false);
  const [progress, setProgress] = useState(0);
  const [currentStep, setCurrentStep] = useState('');
  const [formData, setFormData] = useState<CapExForm>({});
  const [confidence, setConfidence] = useState(0);
  const [error, setError] = useState<string | null>(null);

  const service = new AdvancedCapExAgentService();

  const processWithStreaming = useCallback((userContext: string) => {
    setIsProcessing(true);
    setError(null);
    setProgress(0);
    setFormData({});

    const cleanup = service.streamCapExAutofill(
      userContext,
      // onProgress
      (data) => {
        if (data.type === 'progress') {
          setProgress(data.progress || 0);
          setCurrentStep(data.description || '');
          if (data.accumulated_data) {
            setFormData(data.accumulated_data);
          }
        }
      },
      // onComplete
      (data) => {
        setIsProcessing(false);
        setProgress(1);
        if (data.result?.capex_form) {
          setFormData(data.result.capex_form);
          setConfidence(data.result.overall_confidence || 0);
        }
      },
      // onError
      (error) => {
        setIsProcessing(false);
        setError(error);
      }
    );

    return cleanup;
  }, []);

  return {
    isProcessing,
    progress,
    currentStep,
    formData,
    confidence,
    error,
    processWithStreaming
  };
}

/**
 * React hook for agent monitoring
 */
export function useAgentMonitoring() {
  const [systemStatus, setSystemStatus] = useState<any>(null);
  const [agents, setAgents] = useState<string[]>([]);
  const [metrics, setMetrics] = useState<SystemMetrics | null>(null);
  const [isConnected, setIsConnected] = useState(false);

  const service = new AdvancedCapExAgentService();

  useEffect(() => {
    const cleanup = service.monitorSystemLive(
      (data) => {
        setSystemStatus(data.system_status);
        setAgents(data.available_agents);
        setMetrics(data.system_metrics);
        setIsConnected(true);
      },
      (error) => {
        console.error('Monitoring error:', error);
        setIsConnected(false);
      }
    );

    return cleanup;
  }, []);

  return {
    systemStatus,
    agents,
    metrics,
    isConnected
  };
}

export default AdvancedCapExAgentService;