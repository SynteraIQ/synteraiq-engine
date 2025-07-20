package main

import (
	"log"
	"temporal-worker/capex"

	"go.temporal.io/sdk/client"
	"go.temporal.io/sdk/worker"
)

func main() {
	c, err := client.NewClient(client.Options{
		HostPort: "localhost:7233",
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
