# SynteraIQ Documentation

## 📚 Documentation Structure

This documentation is organized into logical categories for easy navigation.

### Quick Start

**New to SynteraIQ?**
1. Start with `README.md` (this file)
2. Read `architecture/ai_platform/README.md` for AI platform overview
3. Check `DOCUMENTATION_STRUCTURE.md` for complete navigation guide

---

## 📁 Main Categories

### 🏛️ Architecture (`architecture/`)
**System design and architecture documentation**

- `ai_platform/` - AI/LLM platform architecture (7 documents)
- `playbook/` - Playbook system architecture
- System architecture diagrams

**Start here if**: You're new to the codebase or planning major changes

---

### 🔐 AI Governance (`ai-governance/`)
**User management, access control, compliance**

Topics:
- User and role management
- RBAC (Role-Based Access Control)
- Workspace and department organization
- Permissions and policies
- Audit trails and compliance
- Data isolation strategies
- Agent authorization

**Start here if**: Working on security, compliance, or user management

---

### ⚙️ AI Automation (`ai-automation/`)
**Workflow automation and playbook execution**

Topics:
- Playbook execution engine
- Workflow definitions and triggers
- Workflow builder
- Dynamic entity system
- Automation patterns

**Start here if**: Building workflows or automation features

---

### 🔌 AI Integrations (`ai-integrations/`)
**External connectors and playbook implementations**

Structure:
- `playbooks/` - Individual playbook implementations (12 playbooks)
- `connectors/` - Integration frameworks (ConnectIQ, etc.)

**Start here if**: Building integrations or new playbooks

---

### 🌐 API Documentation (`api/`)
**API design patterns and guides**

Topics:
- Infinite scrolling implementation
- Search and filter metadata system
- API integration guides
- API best practices

**Start here if**: Building frontend or API clients

---

### 💰 Finance (`finance/`)
**Finance module documentation**

Structure:
- `capex/` - CapEx module documentation
  - `ai/` - CapEx AI features

Topics:
- CapEx proposals and approvals
- Budget management
- Cross-utilization
- AOP (Annual Operating Plan)

**Start here if**: Working on financial features

---

### 🎨 Frontend (`frontend/`)
**Frontend development guides**

Topics:
- UI implementation guides
- Component documentation
- Integration patterns
- Design system usage

**Start here if**: Frontend development

---

### 🚀 DevOps (`devops/`)
**Deployment, operations, testing**

Topics:
- Production deployment guides
- Testing strategies
- Setup and configuration
- Monitoring and alerting
- [Monitoring and Backup](devops/MONITORING_AND_BACKUP_GUIDE.md) - Health checks, logging, backup (PostgreSQL, Redis, S3), recovery
- [LDAP Configuration and Testing](devops/LDAP_TESTING.md) - LDAP env vars, direct bind vs search-then-bind, testing steps, troubleshooting

**Start here if**: DevOps, deployment, or testing

---

### 📋 Specifications (`specs/`)
**Technical specifications and data models**

Topics:
- API specifications
- Data models
- Integration specs

**Start here if**: Need technical specifications

---

### 📝 Planning (`planning/`)
**Project planning and roadmaps**

Topics:
- Feature planning
- Implementation plans
- Vision documents

**Start here if**: Planning new features

---

## 🎯 Common Tasks

### "I want to implement infinite scrolling"
→ Read: `api/INFINITE_SCROLLING_GUIDE.md`

### "I need to understand the AI platform architecture"
→ Read: `architecture/ai_platform/README.md` (start here!)

### "I'm building a new playbook"
→ Read: `architecture/playbook/playbook_architecture.md`  
→ Examples: `ai-integrations/playbooks/`

### "I need to add RBAC to a feature"
→ Read: `ai-governance/RBAC_*.md`

### "I'm setting up for production"
→ Read: `devops/PRODUCTION_*.md`

### "I need monitoring and backup procedures"
→ Read: [devops/MONITORING_AND_BACKUP_GUIDE.md](devops/MONITORING_AND_BACKUP_GUIDE.md)

### "I'm configuring or testing LDAP auth"
→ Read: [devops/LDAP_TESTING.md](devops/LDAP_TESTING.md)

### "I want to build a workflow"
→ Read: `ai-automation/WORKFLOW_*.md`

### "I'm implementing dynamic filters"
→ Read: `api/SEARCH_FILTER_METADATA_DESIGN.md`

---

## 📖 Architecture Documentation Series

**Location**: `architecture/ai_platform/`

**Complete series** (read in order):
1. Current State Analysis
2. Vision and Goals
3. Architecture Blueprint
4. MCP & Unified Agent Design
5. Agent Patterns & Best Practices
6. Go vs Python Analysis (Decision: Python ✅)
7. Implementation Roadmap (8-week plan)

**Total**: 6,000+ lines of architecture documentation

---

## 🆕 Recently Added (Nov 1, 2025)

**API Infrastructure**:
- `api/INFINITE_SCROLLING_GUIDE.md` - Infinite scrolling guide
- `api/SEARCH_FILTER_METADATA_DESIGN.md` - Dynamic filtering system
- `../scripts/check_pagination_pattern.py` - Validation tool

**AI Platform Architecture**:
- `architecture/ai_platform/4_MCP_UNIFIED_AGENT_DESIGN.md`
- `architecture/ai_platform/5_AGENT_PATTERNS_BEST_PRACTICES.md`
- `architecture/ai_platform/GO_VS_PYTHON_ANALYSIS.md`
- `architecture/ai_platform/6_IMPLEMENTATION_ROADMAP.md`

---

## 🛠️ Tools and Scripts

**Location**: `../scripts/`

- `check_pagination_pattern.py` - Validate pagination compliance
- `generate-all-types.sh` - Generate TypeScript types
- Other utility scripts

---

## 📞 Getting Help

**Can't find what you're looking for?**
1. Check `DOCUMENTATION_STRUCTURE.md` for detailed navigation
2. Use grep: `grep -r "keyword" .`
3. Check git history: `git log --all --grep="keyword"`

---

## 🔄 Maintenance

**Adding new docs?**
1. Choose appropriate category folder
2. Use clear, descriptive filename
3. Add entry to category README if major doc
4. Update this file if creating new category

**Reorganizing docs?**
1. Maintain git history (use `git mv`)
2. Update references in other docs
3. Test links after moving
4. Commit with clear message

---

**Last Updated**: November 1, 2025  
**Documentation Version**: 2.0  
**Status**: ✅ Organized and Current
