/**
 * Example frontend code for parsing the CapEx autofill response
 */

// Function to call the autofill endpoint
async function submitCapExAutofill(userContext, files) {
  const formData = new FormData();
  formData.append('user_context', userContext);
  
  // Add files if any
  if (files && files.length > 0) {
    files.forEach(file => {
      formData.append('files', file);
    });
  }

  try {
    const response = await fetch('/api/agents/capex/autofill', {
      method: 'POST',
      headers: {
        'Authorization': `Bearer ${getAuthToken()}`, // Get your auth token
      },
      body: formData
    });

    if (!response.ok) {
      throw new Error(`HTTP error! status: ${response.status}`);
    }

    const data = await response.json();
    return parseCapExResponse(data);
  } catch (error) {
    console.error('Error submitting CapEx form:', error);
    throw error;
  }
}

// Function to parse the response
function parseCapExResponse(response) {
  if (!response.success) {
    return {
      success: false,
      errors: response.errors || ['Unknown error occurred']
    };
  }

  const capexForm = response.capex_form;
  
  return {
    success: true,
    // Proposal number data
    proposalNumber: capexForm.proposal_number?.proposal_number || '',
    proposalComponents: capexForm.proposal_number?.components || {},
    alternativeFormats: capexForm.proposal_number?.alternative_formats || [],
    
    // Cost data
    estimatedCost: capexForm.estimated_cost?.total_estimate || 0,
    currency: capexForm.estimated_cost?.currency || 'USD',
    costBreakdown: capexForm.estimated_cost?.costs || [],
    
    // ROI data
    roiAnalysis: capexForm.roi_analysis || null,
    
    // Description
    description: capexForm.description?.description || '',
    executiveSummary: capexForm.description?.executive_summary || '',
    keyPoints: capexForm.description?.key_points || [],
    
    // Justification
    justification: capexForm.justification?.justification || '',
    keyArguments: capexForm.justification?.key_arguments || [],
    riskMitigation: capexForm.justification?.risk_mitigation || '',
    
    // Form data
    filledForm: capexForm.form_data?.filled_form || {},
    confidenceScores: capexForm.form_data?.confidence_scores || {},
    validation: capexForm.form_data?.validation || {},
    
    // Metadata
    processingTime: response.processing_time || 0,
    overallConfidence: response.overall_confidence || 0,
    completedSteps: response.completed_steps || [],
    errors: response.errors || [],
    timestamp: response.timestamp
  };
}

// Example usage in a React component
function CapExForm() {
  const [formData, setFormData] = useState(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState(null);

  const handleSubmit = async (userContext, files) => {
    setLoading(true);
    setError(null);
    
    try {
      const result = await submitCapExAutofill(userContext, files);
      if (result.success) {
        setFormData(result);
        // Populate your form fields with the data
        populateFormFields(result);
      } else {
        setError(result.errors.join(', '));
      }
    } catch (err) {
      setError(err.message);
    } finally {
      setLoading(false);
    }
  };

  const populateFormFields = (data) => {
    // Example of populating form fields
    document.getElementById('proposal-number').value = data.proposalNumber;
    document.getElementById('estimated-cost').value = data.estimatedCost;
    document.getElementById('description').value = data.description;
    document.getElementById('justification').value = data.justification;
    // ... populate other fields
  };

  return (
    // Your form JSX here
  );
}

// Example usage in Vue.js
export default {
  data() {
    return {
      formData: null,
      loading: false,
      error: null
    };
  },
  methods: {
    async submitForm(userContext, files) {
      this.loading = true;
      this.error = null;
      
      try {
        const result = await submitCapExAutofill(userContext, files);
        if (result.success) {
          this.formData = result;
          this.populateForm(result);
        } else {
          this.error = result.errors.join(', ');
        }
      } catch (err) {
        this.error = err.message;
      } finally {
        this.loading = false;
      }
    },
    
    populateForm(data) {
      // Update your form model
      this.form.proposalNumber = data.proposalNumber;
      this.form.estimatedCost = data.estimatedCost;
      this.form.description = data.description;
      this.form.justification = data.justification;
      // ... etc
    }
  }
};