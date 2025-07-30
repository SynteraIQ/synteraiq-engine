package capex

import (
	"bytes"
	"context"
	"encoding/json"
	"fmt"
	"log"
	"net/http"
	"os"
	"time"

	"go.temporal.io/sdk/temporal"
	"go.temporal.io/sdk/workflow"
)

// CapExApprovalWorkflow manages the approval process for CapEx proposals
func CapExApprovalWorkflow(ctx workflow.Context, proposalID string) error {
	log.Printf("Starting CapEx approval workflow for proposal: %s", proposalID)

	// Set workflow timeout
	ctx = workflow.WithActivityOptions(ctx, workflow.ActivityOptions{
		StartToCloseTimeout: 30 * time.Minute,
		RetryPolicy: &temporal.RetryPolicy{
			InitialInterval:    time.Second,
			BackoffCoefficient: 2.0,
			MaximumInterval:    time.Minute,
			MaximumAttempts:    3,
		},
	})

	// Step 1: Update proposal status to "UNDER_REVIEW"
	log.Printf("Step 1: Updating proposal status to UNDER_REVIEW")
	err := workflow.ExecuteActivity(ctx, UpdateProposalStatus, proposalID, "UNDER_REVIEW").Get(ctx, nil)
	if err != nil {
		log.Printf("Failed to update proposal status to UNDER_REVIEW: %v", err)
		return err
	}

	// Step 2: Determine approval level based on amount
	log.Printf("Step 2: Determining approval level")
	var approvalLevel string
	err = workflow.ExecuteActivity(ctx, DetermineApprovalLevel, proposalID).Get(ctx, &approvalLevel)
	if err != nil {
		log.Printf("Failed to determine approval level: %v", err)
		return err
	}

	log.Printf("Approval level determined: %s", approvalLevel)

	// Step 3: Wait for manual approval
	log.Printf("Step 3: Waiting for manual approval")
	var approvalResult string
	err = workflow.ExecuteActivity(ctx, WaitForManualApproval, proposalID, approvalLevel).Get(ctx, &approvalResult)
	if err != nil {
		log.Printf("Failed to get manual approval: %v", err)
		return err
	}

	// Step 4: Update final status based on approval result
	log.Printf("Step 4: Updating final status to %s", approvalResult)
	err = workflow.ExecuteActivity(ctx, UpdateProposalStatus, proposalID, approvalResult).Get(ctx, nil)
	if err != nil {
		log.Printf("Failed to update final proposal status: %v", err)
		return err
	}

	log.Printf("CapEx approval workflow completed for proposal: %s with result: %s", proposalID, approvalResult)
	return nil
}

// UpdateProposalStatus updates the status of a CapEx proposal via HTTP API call
func UpdateProposalStatus(ctx context.Context, proposalID string, status string) error {
	log.Printf("Updating proposal %s status to: %s", proposalID, status)

	// Prepare the request payload
	payload := map[string]interface{}{
		"proposal_id": proposalID,
		"status":      status,
	}

	// Convert to JSON
	jsonData, err := json.Marshal(payload)
	if err != nil {
		return fmt.Errorf("failed to marshal payload: %v", err)
	}

	// Get API URL from environment variable, default to host.docker.internal for Docker
	apiHost := os.Getenv("API_HOST")
	if apiHost == "" {
		apiHost = "engineapi"
	}

	// Make HTTP call to update status
	url := fmt.Sprintf("http://%s/temporal/capex/update-proposal-status", apiHost)
	log.Printf("Making request to: %s", url)

	resp, err := http.Post(url, "application/json", bytes.NewBuffer(jsonData))
	if err != nil {
		return fmt.Errorf("failed to make HTTP request: %v", err)
	}
	defer resp.Body.Close()

	if resp.StatusCode != http.StatusOK {
		return fmt.Errorf("status update failed with status code: %d", resp.StatusCode)
	}

	log.Printf("Successfully updated proposal %s status to %s", proposalID, status)
	return nil
}

// DetermineApprovalLevel determines the required approval level based on proposal amount
func DetermineApprovalLevel(ctx context.Context, proposalID string) (string, error) {
	log.Printf("Determining approval level for proposal: %s", proposalID)

	// In a real implementation, you would:
	// 1. Fetch proposal details from database
	// 2. Check amount against approval thresholds
	// 3. Return appropriate approval level

	// For now, return a default approval level
	approvalLevel := "MANAGER" // Could be: AUTO, MANAGER, DIRECTOR, EXECUTIVE

	log.Printf("Approval level determined: %s for proposal: %s", approvalLevel, proposalID)
	return approvalLevel, nil
}

// WaitForManualApproval waits for manual approval decision
func WaitForManualApproval(ctx context.Context, proposalID string, approvalLevel string) (string, error) {
	log.Printf("Waiting for manual approval for proposal: %s (level: %s)", proposalID, approvalLevel)

	// In a real implementation, this would:
	// 1. Create approval request in the system
	// 2. Send notifications to approvers
	// 3. Wait for approval decision
	// 4. Return the decision

	// For demonstration, we'll simulate a delay and return an approval
	time.Sleep(5 * time.Second) // Simulate processing time

	// Simulate approval decision (in real system, this would come from user input)
	decision := "APPROVED" // Could be: APPROVED, REJECTED, PENDING

	log.Printf("Manual approval decision: %s for proposal: %s", decision, proposalID)
	return decision, nil
}
