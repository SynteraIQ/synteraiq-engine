#!/bin/bash

# End-to-End Workflow Test Runner
# Ensures Temporal worker is running and executes the workflow test

set -e

echo "================================================"
echo "🧪 Workflow Engine E2E Test Runner"
echo "================================================"

# Colors
GREEN='\033[0;32m'
YELLOW='\033[1;33m'
RED='\033[0;31m'
NC='\033[0m' # No Color

# Check if Temporal server is running
echo -e "\n${YELLOW}[1/4] Checking Temporal server...${NC}"
if ! curl -s http://localhost:8233 > /dev/null 2>&1; then
    echo -e "${RED}❌ Temporal server is not running on localhost:8233${NC}"
    echo "Please start Temporal server first:"
    echo "  temporal server start-dev"
    exit 1
fi
echo -e "${GREEN}✅ Temporal server is running${NC}"

# Check if worker is running
echo -e "\n${YELLOW}[2/4] Checking Temporal worker...${NC}"
WORKER_RUNNING=$(ps aux | grep "[p]ython.*flow/temporal/worker.py" || true)

if [ -z "$WORKER_RUNNING" ]; then
    echo -e "${YELLOW}⚠️  Worker is not running. Starting worker...${NC}"
    
    # Start worker in background
    cd /home/sunrise/SynteraIQ/synteraiq-engine
    source venv/bin/activate
    export PYTHONPATH=/home/sunrise/SynteraIQ/synteraiq-engine:$PYTHONPATH
    
    # Create logs directory if it doesn't exist
    mkdir -p logs
    
    nohup python flow/temporal/worker.py > logs/temporal-worker-test.log 2>&1 &
    WORKER_PID=$!
    
    echo -e "${GREEN}✅ Worker started (PID: $WORKER_PID)${NC}"
    echo "   Log file: logs/temporal-worker-test.log"
    
    # Wait for worker to initialize
    echo "   Waiting 5 seconds for worker to initialize..."
    sleep 5
else
    echo -e "${GREEN}✅ Worker is already running${NC}"
fi

# Activate virtual environment
echo -e "\n${YELLOW}[3/4] Setting up environment...${NC}"
cd /home/sunrise/SynteraIQ/synteraiq-engine
source venv/bin/activate
export PYTHONPATH=/home/sunrise/SynteraIQ/synteraiq-engine:$PYTHONPATH
echo -e "${GREEN}✅ Environment ready${NC}"

# Run the test
echo -e "\n${YELLOW}[4/4] Running E2E workflow test...${NC}"
echo "================================================"
echo ""

python scripts/test_three_approval_workflow_e2e.py

echo ""
echo "================================================"
echo -e "${GREEN}✅ Test execution completed${NC}"
echo "================================================"
echo ""
echo "To view worker logs:"
echo "  tail -f logs/temporal-worker-test.log"
echo ""
echo "To view Temporal UI:"
echo "  http://localhost:8233"

