/**
 * Advanced CapEx UI Components
 * 
 * Comprehensive React components showcasing the full power of the native agent endpoints.
 * Features real-time streaming, agent monitoring, custom workflows, and detailed analytics.
 */

import React, { useState, useEffect, useCallback, useRef } from 'react';
import { 
  AdvancedCapExAgentService, 
  useStreamingCapExAutofill, 
  useAgentMonitoring,
  CapExForm,
  AgentStatus,
  AgentMetrics,
  BenchmarkResult
} from './ADVANCED_FRONTEND_SERVICE';

// === Main CapEx Form Component ===

interface AdvancedCapExFormProps {
  onFormComplete?: (formData: CapExForm) => void;
  onError?: (error: string) => void;
}

export const AdvancedCapExForm: React.FC<AdvancedCapExFormProps> = ({
  onFormComplete,
  onError
}) => {
  const [userInput, setUserInput] = useState('');
  const [files, setFiles] = useState<File[]>([]);
  const [selectedMode, setSelectedMode] = useState<'streaming' | 'batch' | 'custom'>('streaming');
  
  const {
    isProcessing,
    progress,
    currentStep,
    formData,
    confidence,
    error,
    processWithStreaming
  } = useStreamingCapExAutofill();

  const service = useRef(new AdvancedCapExAgentService()).current;

  // Handle streaming processing
  const handleStreamingProcess = useCallback(() => {
    if (!userInput.trim()) return;
    processWithStreaming(userInput);
  }, [userInput, processWithStreaming]);

  // Handle batch processing
  const handleBatchProcess = useCallback(async () => {
    if (!userInput.trim()) return;
    
    try {
      const result = files.length > 0 
        ? await service.processCapExAutofillWithFiles(userInput, files)
        : await service.processCapExAutofill(userInput);
      
      if (result.success && onFormComplete) {
        onFormComplete(result.capex_form);
      }
    } catch (error) {
      if (onError) onError(error instanceof Error ? error.message : 'Processing failed');
    }
  }, [userInput, files, service, onFormComplete, onError]);

  useEffect(() => {
    if (error && onError) {
      onError(error);
    }
  }, [error, onError]);

  return (
    <div className="advanced-capex-form">
      <div className="form-header">
        <h2>Advanced CapEx Form Generator</h2>
        <div className="mode-selector">
          <button 
            className={selectedMode === 'streaming' ? 'active' : ''}
            onClick={() => setSelectedMode('streaming')}
          >
            🔄 Real-time Streaming
          </button>
          <button 
            className={selectedMode === 'batch' ? 'active' : ''}
            onClick={() => setSelectedMode('batch')}
          >
            ⚡ Batch Processing
          </button>
          <button 
            className={selectedMode === 'custom' ? 'active' : ''}
            onClick={() => setSelectedMode('custom')}
          >
            🛠️ Custom Workflow
          </button>
        </div>
      </div>

      <div className="input-section">
        <div className="text-input">
          <label>Project Description:</label>
          <textarea
            value={userInput}
            onChange={(e) => setUserInput(e.target.value)}
            placeholder="Describe your CapEx project... (e.g., 'We need new laptops for 20 developers, estimated cost $50,000')"
            rows={4}
            disabled={isProcessing}
          />
        </div>

        <div className="file-input">
          <label>Supporting Documents (Optional):</label>
          <input
            type="file"
            multiple
            onChange={(e) => setFiles(Array.from(e.target.files || []))}
            disabled={isProcessing}
            accept=".pdf,.docx,.xlsx,.txt"
          />
          {files.length > 0 && (
            <div className="file-list">
              {files.map((file, index) => (
                <span key={index} className="file-tag">
                  📄 {file.name} ({(file.size / 1024).toFixed(1)}KB)
                </span>
              ))}
            </div>
          )}
        </div>

        <div className="action-buttons">
          {selectedMode === 'streaming' && (
            <button 
              onClick={handleStreamingProcess}
              disabled={isProcessing || !userInput.trim()}
              className="primary-button"
            >
              {isProcessing ? '🔄 Processing...' : '🚀 Start Streaming Process'}
            </button>
          )}
          
          {selectedMode === 'batch' && (
            <button 
              onClick={handleBatchProcess}
              disabled={isProcessing || !userInput.trim()}
              className="primary-button"
            >
              ⚡ Process Form
            </button>
          )}
        </div>
      </div>

      {/* Real-time Progress Indicator */}
      {isProcessing && selectedMode === 'streaming' && (
        <div className="progress-section">
          <div className="progress-header">
            <h3>Processing Progress</h3>
            <span className="progress-percentage">{Math.round(progress * 100)}%</span>
          </div>
          
          <div className="progress-bar">
            <div 
              className="progress-fill" 
              style={{ width: `${progress * 100}%` }}
            />
          </div>
          
          <div className="current-step">
            <span className="step-icon">⚙️</span>
            <span className="step-text">{currentStep}</span>
          </div>
        </div>
      )}

      {/* Form Preview with Confidence Scores */}
      {Object.keys(formData).length > 0 && (
        <div className="form-preview">
          <div className="preview-header">
            <h3>Generated Form Data</h3>
            {confidence > 0 && (
              <div className="overall-confidence">
                <span className="confidence-label">Overall Confidence:</span>
                <div className="confidence-bar">
                  <div 
                    className="confidence-fill" 
                    style={{ 
                      width: `${confidence * 100}%`,
                      backgroundColor: confidence > 0.8 ? '#4CAF50' : confidence > 0.6 ? '#FF9800' : '#F44336'
                    }}
                  />
                </div>
                <span className="confidence-value">{(confidence * 100).toFixed(1)}%</span>
              </div>
            )}
          </div>

          <div className="form-fields">
            {Object.entries(formData).map(([field, value]) => (
              <FieldWithConfidence 
                key={field} 
                field={field} 
                value={value} 
                confidence={0.8} // In real implementation, get from agent response
              />
            ))}
          </div>
        </div>
      )}
    </div>
  );
};

// === Field Component with Confidence Indicator ===

interface FieldWithConfidenceProps {
  field: string;
  value: any;
  confidence: number;
}

const FieldWithConfidence: React.FC<FieldWithConfidenceProps> = ({ field, value, confidence }) => {
  const formatFieldName = (field: string) => {
    return field.replace(/_/g, ' ').replace(/\b\w/g, l => l.toUpperCase());
  };

  const getConfidenceColor = (confidence: number) => {
    if (confidence > 0.8) return '#4CAF50';
    if (confidence > 0.6) return '#FF9800';
    return '#F44336';
  };

  return (
    <div className="field-with-confidence">
      <div className="field-header">
        <label className="field-label">{formatFieldName(field)}:</label>
        <div className="field-confidence">
          <div 
            className="confidence-indicator"
            style={{ backgroundColor: getConfidenceColor(confidence) }}
          >
            {(confidence * 100).toFixed(0)}%
          </div>
        </div>
      </div>
      <input 
        type="text" 
        value={value || ''} 
        readOnly 
        className="field-input"
      />
    </div>
  );
};

// === Agent Monitoring Dashboard ===

export const AgentMonitoringDashboard: React.FC = () => {
  const { systemStatus, agents, metrics, isConnected } = useAgentMonitoring();
  const [agentStatuses, setAgentStatuses] = useState<AgentStatus[]>([]);
  const [agentMetrics, setAgentMetrics] = useState<AgentMetrics[]>([]);
  const [selectedAgent, setSelectedAgent] = useState<string>('');

  const service = useRef(new AdvancedCapExAgentService()).current;

  useEffect(() => {
    const loadAgentData = async () => {
      try {
        const [statuses, metricsData] = await Promise.all([
          service.getAgentStatus(),
          service.getAgentMetrics()
        ]);
        
        setAgentStatuses(statuses);
        setAgentMetrics(metricsData.metrics);
      } catch (error) {
        console.error('Failed to load agent data:', error);
      }
    };

    loadAgentData();
    const interval = setInterval(loadAgentData, 10000); // Refresh every 10 seconds
    
    return () => clearInterval(interval);
  }, [service]);

  return (
    <div className="agent-monitoring-dashboard">
      <div className="dashboard-header">
        <h2>Agent Monitoring Dashboard</h2>
        <div className="connection-status">
          <span className={`status-indicator ${isConnected ? 'connected' : 'disconnected'}`}>
            {isConnected ? '🟢 Live' : '🔴 Disconnected'}
          </span>
        </div>
      </div>

      {/* System Metrics Overview */}
      {metrics && (
        <div className="system-metrics">
          <h3>System Metrics</h3>
          <div className="metrics-grid">
            <div className="metric-card">
              <div className="metric-value">{metrics.active_agents}</div>
              <div className="metric-label">Active Agents</div>
            </div>
            <div className="metric-card">
              <div className="metric-value">{metrics.success_rate.toFixed(1)}%</div>
              <div className="metric-label">Success Rate</div>
            </div>
            <div className="metric-card">
              <div className="metric-value">{metrics.avg_response_time.toFixed(0)}ms</div>
              <div className="metric-label">Avg Response Time</div>
            </div>
            <div className="metric-card">
              <div className="metric-value">{metrics.memory_usage.toFixed(1)}%</div>
              <div className="metric-label">Memory Usage</div>
            </div>
            <div className="metric-card">
              <div className="metric-value">{metrics.cpu_usage.toFixed(1)}%</div>
              <div className="metric-label">CPU Usage</div>
            </div>
          </div>
        </div>
      )}

      {/* Agent Status Grid */}
      <div className="agent-status-grid">
        <h3>Agent Status</h3>
        <div className="agents-grid">
          {agentStatuses.map((agent) => (
            <div 
              key={agent.agent_name} 
              className={`agent-card ${agent.status}`}
              onClick={() => setSelectedAgent(agent.agent_name)}
            >
              <div className="agent-header">
                <span className="agent-name">{agent.agent_name}</span>
                <span className={`agent-status ${agent.status}`}>
                  {agent.status === 'active' ? '🟢' : '🔴'}
                </span>
              </div>
              <div className="agent-capabilities">
                {agent.capabilities.slice(0, 2).map((capability, index) => (
                  <div key={index} className="capability-tag">
                    {capability.split(':')[0]}
                  </div>
                ))}
                {agent.capabilities.length > 2 && (
                  <div className="capability-tag more">
                    +{agent.capabilities.length - 2} more
                  </div>
                )}
              </div>
            </div>
          ))}
        </div>
      </div>

      {/* Detailed Agent Metrics */}
      <div className="agent-metrics-section">
        <h3>Agent Performance Metrics</h3>
        <div className="metrics-table">
          <table>
            <thead>
              <tr>
                <th>Agent</th>
                <th>Executions</th>
                <th>Success Rate</th>
                <th>Avg Time (ms)</th>
                <th>Avg Confidence</th>
                <th>Last Used</th>
              </tr>
            </thead>
            <tbody>
              {agentMetrics.map((metric) => (
                <tr key={metric.agent_name}>
                  <td className="agent-name-cell">{metric.agent_name}</td>
                  <td>{metric.total_executions}</td>
                  <td>
                    <span className={`success-rate ${metric.success_rate > 0.9 ? 'high' : metric.success_rate > 0.7 ? 'medium' : 'low'}`}>
                      {(metric.success_rate * 100).toFixed(1)}%
                    </span>
                  </td>
                  <td>{metric.avg_processing_time.toFixed(0)}</td>
                  <td>
                    <div className="confidence-meter">
                      <div 
                        className="confidence-bar"
                        style={{ width: `${metric.avg_confidence * 100}%` }}
                      />
                      <span>{(metric.avg_confidence * 100).toFixed(0)}%</span>
                    </div>
                  </td>
                  <td>{metric.last_execution ? new Date(metric.last_execution).toLocaleString() : 'Never'}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </div>
    </div>
  );
};

// === Custom Workflow Builder ===

export const CustomWorkflowBuilder: React.FC = () => {
  const [availableAgents, setAvailableAgents] = useState<string[]>([]);
  const [selectedAgents, setSelectedAgents] = useState<string[]>([]);
  const [userContext, setUserContext] = useState('');
  const [parallelExecution, setParallelExecution] = useState(false);
  const [workflowResult, setWorkflowResult] = useState<any>(null);
  const [isExecuting, setIsExecuting] = useState(false);

  const service = useRef(new AdvancedCapExAgentService()).current;

  useEffect(() => {
    const loadAgents = async () => {
      try {
        const agents = await service.getAgentStatus();
        setAvailableAgents(agents.map(a => a.agent_name));
      } catch (error) {
        console.error('Failed to load agents:', error);
      }
    };

    loadAgents();
  }, [service]);

  const handleAgentToggle = (agentName: string) => {
    setSelectedAgents(prev => 
      prev.includes(agentName)
        ? prev.filter(a => a !== agentName)
        : [...prev, agentName]
    );
  };

  const executeWorkflow = async () => {
    if (selectedAgents.length === 0 || !userContext.trim()) return;

    setIsExecuting(true);
    try {
      const result = await service.createCustomWorkflow(
        selectedAgents,
        userContext,
        parallelExecution
      );
      setWorkflowResult(result);
    } catch (error) {
      console.error('Workflow execution failed:', error);
    } finally {
      setIsExecuting(false);
    }
  };

  return (
    <div className="custom-workflow-builder">
      <div className="workflow-header">
        <h2>Custom Workflow Builder</h2>
        <p>Create custom processing pipelines with specific agents</p>
      </div>

      <div className="workflow-config">
        <div className="agent-selection">
          <h3>Select Agents</h3>
          <div className="agents-list">
            {availableAgents.map((agent) => (
              <label key={agent} className="agent-checkbox">
                <input
                  type="checkbox"
                  checked={selectedAgents.includes(agent)}
                  onChange={() => handleAgentToggle(agent)}
                />
                <span className="agent-label">{agent}</span>
              </label>
            ))}
          </div>
        </div>

        <div className="execution-config">
          <h3>Execution Configuration</h3>
          <label className="execution-mode">
            <input
              type="checkbox"
              checked={parallelExecution}
              onChange={(e) => setParallelExecution(e.target.checked)}
            />
            <span>Parallel Execution</span>
            <small>
              {parallelExecution 
                ? "Agents run simultaneously (faster, independent)" 
                : "Agents run sequentially (slower, context shared)"
              }
            </small>
          </label>
        </div>

        <div className="context-input">
          <h3>Context</h3>
          <textarea
            value={userContext}
            onChange={(e) => setUserContext(e.target.value)}
            placeholder="Enter context for the workflow..."
            rows={4}
          />
        </div>

        <button 
          onClick={executeWorkflow}
          disabled={isExecuting || selectedAgents.length === 0 || !userContext.trim()}
          className="execute-button"
        >
          {isExecuting ? '⚙️ Executing...' : '🚀 Execute Workflow'}
        </button>
      </div>

      {/* Workflow Results */}
      {workflowResult && (
        <div className="workflow-results">
          <h3>Workflow Results</h3>
          
          <div className="result-summary">
            <div className="summary-metrics">
              <div className="metric">
                <span className="metric-label">Success:</span>
                <span className={`metric-value ${workflowResult.success ? 'success' : 'error'}`}>
                  {workflowResult.success ? '✅ Yes' : '❌ No'}
                </span>
              </div>
              <div className="metric">
                <span className="metric-label">Confidence:</span>
                <span className="metric-value">
                  {(workflowResult.overall_confidence * 100).toFixed(1)}%
                </span>
              </div>
              <div className="metric">
                <span className="metric-label">Execution:</span>
                <span className="metric-value">
                  {workflowResult.parallel_execution ? 'Parallel' : 'Sequential'}
                </span>
              </div>
            </div>
          </div>

          <div className="agent-results">
            {Object.entries(workflowResult.workflow_results).map(([agentName, result]: [string, any]) => (
              <div key={agentName} className="agent-result">
                <div className="agent-result-header">
                  <span className="agent-name">{agentName}</span>
                  <span className={`result-status ${result.success ? 'success' : 'error'}`}>
                    {result.success ? '✅' : '❌'}
                  </span>
                </div>
                {result.output && (
                  <div className="agent-output">
                    <pre>{JSON.stringify(result.output, null, 2)}</pre>
                  </div>
                )}
              </div>
            ))}
          </div>

          {workflowResult.combined_form && (
            <div className="combined-form">
              <h4>Combined Form Data</h4>
              <div className="form-data">
                {Object.entries(workflowResult.combined_form).map(([field, value]) => (
                  <div key={field} className="form-field">
                    <span className="field-name">{field}:</span>
                    <span className="field-value">{value}</span>
                  </div>
                ))}
              </div>
            </div>
          )}
        </div>
      )}
    </div>
  );
};

// === Comprehensive Advanced UI Container ===

export const AdvancedCapExUI: React.FC = () => {
  const [activeTab, setActiveTab] = useState<'form' | 'monitoring' | 'workflow'>('form');

  return (
    <div className="advanced-capex-ui">
      <div className="ui-header">
        <h1>🚀 Advanced CapEx Agent System</h1>
        <nav className="tab-navigation">
          <button 
            className={activeTab === 'form' ? 'active' : ''}
            onClick={() => setActiveTab('form')}
          >
            📝 Smart Form
          </button>
          <button 
            className={activeTab === 'monitoring' ? 'active' : ''}
            onClick={() => setActiveTab('monitoring')}
          >
            📊 Agent Monitoring
          </button>
          <button 
            className={activeTab === 'workflow' ? 'active' : ''}
            onClick={() => setActiveTab('workflow')}
          >
            🛠️ Custom Workflows
          </button>
        </nav>
      </div>

      <div className="ui-content">
        {activeTab === 'form' && (
          <AdvancedCapExForm 
            onFormComplete={(formData) => console.log('Form completed:', formData)}
            onError={(error) => console.error('Form error:', error)}
          />
        )}
        
        {activeTab === 'monitoring' && <AgentMonitoringDashboard />}
        
        {activeTab === 'workflow' && <CustomWorkflowBuilder />}
      </div>
    </div>
  );
};

export default AdvancedCapExUI;