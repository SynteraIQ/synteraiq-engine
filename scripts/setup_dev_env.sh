#!/bin/bash
# Development Environment Setup Script for SynteraIQ Engine

set -e  # Exit on error

# Colors for output
RED='\033[0;31m'
GREEN='\033[0;32m'
YELLOW='\033[1;33m'
NC='\033[0m' # No Color

echo "🚀 SynteraIQ Engine Development Setup"
echo "===================================="

# Check Python version
echo -e "\n${YELLOW}Checking Python version...${NC}"
python_version=$(python3 --version 2>&1 | awk '{print $2}')
required_version="3.11"

if [[ ! "$python_version" =~ ^3\.1[1-9] ]]; then
    echo -e "${RED}❌ Python 3.11+ is required. Found: $python_version${NC}"
    echo "Please install Python 3.11 or later and try again."
    exit 1
fi
echo -e "${GREEN}✅ Python $python_version${NC}"

# Check if PostgreSQL is installed
echo -e "\n${YELLOW}Checking PostgreSQL...${NC}"
if command -v psql &> /dev/null; then
    pg_version=$(psql --version | awk '{print $3}')
    echo -e "${GREEN}✅ PostgreSQL $pg_version${NC}"
else
    echo -e "${RED}❌ PostgreSQL not found${NC}"
    echo "Please install PostgreSQL 14+ and try again."
    exit 1
fi

# Check if Redis is installed
echo -e "\n${YELLOW}Checking Redis...${NC}"
if command -v redis-cli &> /dev/null; then
    echo -e "${GREEN}✅ Redis installed${NC}"
else
    echo -e "${YELLOW}⚠️  Redis not found (optional but recommended)${NC}"
fi

# Create virtual environment
echo -e "\n${YELLOW}Creating virtual environment...${NC}"
if [ -d "venv" ]; then
    echo "Virtual environment already exists."
else
    python3 -m venv venv
    echo -e "${GREEN}✅ Virtual environment created${NC}"
fi

# Activate virtual environment
source venv/bin/activate

# Upgrade pip
echo -e "\n${YELLOW}Upgrading pip...${NC}"
pip install --upgrade pip

# Install dependencies
echo -e "\n${YELLOW}Installing dependencies...${NC}"
pip install -r requirements.txt

# Install development dependencies
if [ -f "requirements-dev.txt" ]; then
    echo -e "\n${YELLOW}Installing development dependencies...${NC}"
    pip install -r requirements-dev.txt
else
    echo -e "\n${YELLOW}Installing development tools...${NC}"
    pip install black isort flake8 mypy pytest pytest-cov pre-commit
fi

# Install pre-commit hooks
echo -e "\n${YELLOW}Setting up pre-commit hooks...${NC}"
pre-commit install
echo -e "${GREEN}✅ Pre-commit hooks installed${NC}"

# Create .env file if it doesn't exist
if [ ! -f ".env" ]; then
    echo -e "\n${YELLOW}Creating .env file...${NC}"
    if [ -f ".env.example" ]; then
        cp .env.example .env
        echo -e "${GREEN}✅ Created .env from .env.example${NC}"
        echo -e "${YELLOW}Please edit .env with your local settings${NC}"
    else
        # Create a basic .env file
        cat > .env << EOF
# Database
DATABASE_URL=postgresql://postgres:postgres@localhost:5432/synteraiq_engine

# Redis Configuration
REDIS_URL=redis://localhost:6379/0
REDIS_HOST=localhost
REDIS_PORT=6379
REDIS_DB=0
REDIS_MAX_CONNECTIONS=20

# Cache Configuration  
CACHE_ENABLED=true
CACHE_DEFAULT_TTL=3600
CACHE_SESSION_TTL=86400
CACHE_RBAC_TTL=1800
CACHE_LLM_TTL=7200

# Security
SECRET_KEY=your-secret-key-here-change-in-production
JWT_ALGORITHM=HS256
ACCESS_TOKEN_EXPIRE_MINUTES=30

# OpenAI (for AI features)
OPENAI_API_KEY=your-openai-api-key-here

# Pinecone (for vector storage)
PINECONE_API_KEY=pcsk_3S2STa_4btY1RKRExDu5B9gAquGrKonZX7FYeRKE647gETh3B6LQ88NDULnyPhtSgx5Ao4
PINECONE_ENVIRONMENT=us-east-1
PINECONE_INDEX_NAME=synteraiq-knowledge

# Temporal
TEMPORAL_HOST=localhost:7233

# Environment
ENVIRONMENT=development
DEBUG=true
EOF
        echo -e "${GREEN}✅ Created .env with default settings${NC}"
        echo -e "${YELLOW}Please update .env with your API keys${NC}"
    fi
fi

# Create databases
echo -e "\n${YELLOW}Setting up databases...${NC}"
if psql -lqt | cut -d \| -f 1 | grep -qw synteraiq_engine; then
    echo "Database 'synteraiq_engine' already exists"
else
    createdb synteraiq_engine || echo "Failed to create main database"
    echo -e "${GREEN}✅ Created main database${NC}"
fi

if psql -lqt | cut -d \| -f 1 | grep -qw synteraiq_engine_test; then
    echo "Database 'synteraiq_engine_test' already exists"
else
    createdb synteraiq_engine_test || echo "Failed to create test database"
    echo -e "${GREEN}✅ Created test database${NC}"
fi

# Initialize database
echo -e "\n${YELLOW}Initializing database...${NC}"
if command -v task &> /dev/null; then
    task db:reset
else
    # Fallback if task is not installed
    python -c "from api.db.init_db import init_db; init_db()"
fi
echo -e "${GREEN}✅ Database initialized${NC}"

# Run syntax validation
echo -e "\n${YELLOW}Validating Python syntax...${NC}"
if [ -f "scripts/validate_syntax.py" ]; then
    python scripts/validate_syntax.py || echo -e "${YELLOW}⚠️  Some files have syntax issues${NC}"
fi

# Create necessary directories
echo -e "\n${YELLOW}Creating directories...${NC}"
mkdir -p logs
mkdir -p uploads
mkdir -p temp
echo -e "${GREEN}✅ Directories created${NC}"

# Final instructions
echo -e "\n${GREEN}🎉 Setup complete!${NC}"
echo -e "\nTo start developing:"
echo "1. Activate the virtual environment:"
echo "   source venv/bin/activate"
echo ""
echo "2. Start the development server:"
echo "   task api:dev"
echo "   or"
echo "   python -m uvicorn api.main:app --reload --port 5001"
echo ""
echo "3. View the API documentation:"
echo "   http://localhost:5001/docs"
echo ""
echo "4. Run tests:"
echo "   pytest"
echo ""
echo -e "${YELLOW}Don't forget to:${NC}"
echo "- Update .env with your API keys (OpenAI and Pinecone)"
echo "- Set up your IDE with Black and isort"
echo "- Read ONBOARDING.md for more details"
echo "- Get Pinecone API key from https://www.pinecone.io/"
echo "- Get OpenAI API key from https://platform.openai.com/"
echo ""
echo "Happy coding! 🚀"
