package main

import (
	"log"
	"os"
	"temporal-worker/capex"

	"go.temporal.io/sdk/client"
	"go.temporal.io/sdk/worker"
)

func main() {
	temporalHost := os.Getenv("TEMPORAL_HOST")
	if temporalHost == "" {
		temporalHost = "temporal:7233"
	}
	
	log.Printf("Connecting to Temporal at: %s", temporalHost)
	
	c, err := client.NewClient(client.Options{
		HostPort: temporalHost,
	})
	if err != nil {
		log.Fatalln("failed to create Temporal client", err)
	}
	defer c.Close()

	w := worker.New(c, "CAPEX_TASK_QUEUE", worker.Options{})
	w.RegisterWorkflow(capex.CapExApprovalWorkflow)
	w.RegisterActivity(capex.UpdateProposalStatus)
	w.RegisterActivity(capex.DetermineApprovalLevel)
	w.RegisterActivity(capex.WaitForManualApproval)

	log.Println("Worker started...")
	err = w.Run(worker.InterruptCh())
	if err != nil {
		log.Fatalln("worker failed", err)
	}
}
