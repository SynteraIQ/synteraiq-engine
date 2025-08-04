# CapEx Workflow Management Scripts

This document describes the management scripts for the CapEx approval workflow system using Temporal.

## 📁 Available Scripts

### **🚀 Startup Scripts**

#### **`start_capex_workflow.sh`** - Complete System Startup
Starts the entire CapEx workflow system including Temporal server, worker, and API server.

```bash
./start_capex_workflow.sh
```

**What it does:**
- ✅ Checks Docker is running
- ✅ Verifies port availability
- ✅ Installs Python dependencies
- ✅ Starts Temporal server with PostgreSQL
- ✅ Starts workflow worker
- ✅ Starts API server
- ✅ Provides system status and access URLs

**Features:**
- **Smart error handling** with helpful messages
- **Graceful shutdown** on Ctrl+C
- **Colored output** for easy reading
- **Automatic dependency installation**

### **🛑 Kill Scripts**

#### **`kill_capex_workflow.sh`** - Complete System Shutdown
Kills all processes related to the CapEx workflow system.

```bash
./kill_capex_workflow.sh
```

**What it kills:**
- ✅ **Python Processes**: Worker, API server, test scripts
- ✅ **Port-based Processes**: Any process using workflow ports
- ✅ **Docker Runner Processes**: Docker-related background processes
- ✅ **Docker Containers**: Temporal, PostgreSQL, and related containers
- ✅ **Temporary Files**: Log files, PID files, etc.

**Features:**
- **Graceful termination** before force killing
- **Docker-aware** (handles when Docker is not running)
- **Comprehensive cleanup** of all related processes
- **Verification** that processes are actually stopped

### **📊 Status Scripts**

#### **`status_capex_workflow.sh`** - System Status Check
Shows the current status of all CapEx workflow components.

```bash
./status_capex_workflow.sh
```

**What it shows:**
- ✅ **Docker Status**: Running/stopped with container details
- ✅ **Python Processes**: Worker, API server, test scripts status
- ✅ **Port Usage**: Which ports are active and by which processes
- ✅ **Docker Runner Processes**: Docker-related background processes
- ✅ **System Summary**: Overall health and component count

**Features:**
- **Real-time status** of all components
- **Colored output** (green=running, red=stopped, yellow=warning)
- **Quick action suggestions**
- **Access point URLs**

## 🔧 Usage Examples

### **Complete Workflow**

```bash
# 1. Check current status
./status_capex_workflow.sh

# 2. Start the complete system
./start_capex_workflow.sh

# 3. Test the workflow
python3 test_capex_workflow.py

# 4. Monitor in Temporal Web UI
open http://localhost:8088

# 5. Stop everything when done
./kill_capex_workflow.sh
```

### **Development Workflow**

```bash
# Start only what you need
docker-compose -f docker-compose.temporal.yml up -d  # Just Temporal
python3 run_worker.py &                              # Just worker
python3 run_server.py &                              # Just API

# Check what's running
./status_capex_workflow.sh

# Kill specific components
./kill_capex_workflow.sh
```

### **Troubleshooting**

```bash
# Check if Docker is running
docker info

# Check port conflicts
lsof -i :7233
lsof -i :8088
lsof -i :8000

# View Temporal logs
docker-compose -f docker-compose.temporal.yml logs

# Force kill stubborn processes
pkill -f "run_worker.py"
pkill -f "run_server.py"
```

## 🚨 Common Issues & Solutions

### **Docker Not Running**
```
[ERROR] Docker is not running. Please start Docker and try again.
```

**Solutions:**
- **macOS**: Start Docker Desktop application
- **Linux**: `sudo systemctl start docker`
- **Windows**: Start Docker Desktop application

### **Port Already in Use**
```
[WARNING] Port 7233 is already in use
```

**Solutions:**
- Run `./kill_capex_workflow.sh` to stop existing processes
- Check what's using the port: `lsof -i :7233`
- Kill the process manually: `kill -9 <PID>`

### **Worker Not Connecting**
```
Failed to connect to Temporal: Connection refused
```

**Solutions:**
- Ensure Temporal server is running: `docker-compose -f docker-compose.temporal.yml ps`
- Check Temporal logs: `docker-compose -f docker-compose.temporal.yml logs temporal`
- Restart Temporal: `docker-compose -f docker-compose.temporal.yml restart`

### **API Server Not Starting**
```
Address already in use
```

**Solutions:**
- Kill existing API server: `pkill -f "run_server.py"`
- Check port usage: `lsof -i :8000`
- Use different port in configuration

## 📋 Script Dependencies

### **System Requirements**
- **Bash shell** (macOS, Linux, WSL)
- **Docker** and **Docker Compose**
- **Python 3.8+**
- **pip** for package management

### **Port Requirements**
| Port | Service | Description |
|------|---------|-------------|
| 7233 | Temporal Server | Workflow orchestration |
| 8088 | Temporal Web UI | Monitoring interface |
| 5433 | PostgreSQL | Temporal database |
| 5001 | Docker Runner | Backend server |
| 8000 | API Server | REST API endpoints |

### **File Dependencies**
```
synteraiq-engine/
├── start_capex_workflow.sh      # Startup script
├── kill_capex_workflow.sh       # Kill script
├── status_capex_workflow.sh     # Status script
├── docker-compose.temporal.yml  # Temporal setup
├── requirements.txt             # Python dependencies
├── run_worker.py               # Worker startup
├── run_server.py               # API server
└── test_capex_workflow.py      # Test script
```

## 🔐 Security Considerations

### **Process Management**
- Scripts use **graceful termination** (SIGTERM) before force killing (SIGKILL)
- **Docker-aware** cleanup prevents errors when Docker is not running
- **Port verification** ensures no conflicts

### **File Cleanup**
- **Temporary files** are automatically cleaned up
- **Log files** are removed to prevent disk space issues
- **PID files** are cleaned to prevent stale process references

### **Error Handling**
- **Comprehensive error checking** for all operations
- **Helpful error messages** with suggested solutions
- **Graceful degradation** when components are missing

## 🎯 Best Practices

### **Development**
1. **Always check status** before starting: `./status_capex_workflow.sh`
2. **Use the kill script** instead of manual process killing
3. **Monitor logs** for debugging: `docker-compose -f docker-compose.temporal.yml logs -f`
4. **Test workflows** after startup: `python3 test_capex_workflow.py`

### **Production**
1. **Use process managers** (systemd, supervisor) for production deployment
2. **Set up monitoring** for all components
3. **Configure logging** to external systems
4. **Use environment variables** for configuration

### **Troubleshooting**
1. **Check status first**: `./status_capex_workflow.sh`
2. **View logs**: `docker-compose -f docker-compose.temporal.yml logs`
3. **Kill and restart**: `./kill_capex_workflow.sh && ./start_capex_workflow.sh`
4. **Verify ports**: `lsof -i :7233 -i :8088 -i :8000`

## 📞 Support

### **Quick Reference**
```bash
# Start everything
./start_capex_workflow.sh

# Check status
./status_capex_workflow.sh

# Stop everything
./kill_capex_workflow.sh

# Test workflow
python3 test_capex_workflow.py

# View Temporal UI
open http://localhost:8088
```

### **Log Locations**
- **Temporal logs**: `docker-compose -f docker-compose.temporal.yml logs`
- **Worker logs**: Check terminal output or `worker_*.log`
- **API logs**: Check terminal output or `api_*.log`

### **Common Commands**
```bash
# Restart just Temporal
docker-compose -f docker-compose.temporal.yml restart

# View running containers
docker ps --filter "name=temporal"

# Check Python processes
ps aux | grep python

# Check port usage
netstat -tulpn | grep :7233
```

---

These scripts provide a complete management solution for the CapEx workflow system, making it easy to start, stop, monitor, and troubleshoot the entire system with simple commands! 🚀
