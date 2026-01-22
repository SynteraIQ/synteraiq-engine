# Multi-stage build for Python application
# Stage 1: Build dependencies and compile packages
FROM --platform=linux/amd64 python:3.11-slim as builder
# Set build-time environment variables
ENV PYTHONDONTWRITEBYTECODE=1
ENV PYTHONUNBUFFERED=1
ENV PIP_NO_CACHE_DIR=1
ENV PIP_DISABLE_PIP_VERSION_CHECK=1
# Install build dependencies
RUN apt-get update && apt-get install -y --no-install-recommends \
    gcc \
    g++ \
    libpq-dev \
    build-essential \
    && rm -rf /var/lib/apt/lists/*
# Create virtual environment
RUN python -m venv /opt/venv
ENV PATH="/opt/venv/bin:$PATH"
# Copy and install Python dependencies
COPY requirements.txt /tmp/requirements.txt
RUN pip install --upgrade pip setuptools wheel && \
    pip install --no-cache-dir -r /tmp/requirements.txt
# Stage 2: Production image
FROM python:3.11-slim as production
# Set production environment variables
ENV PYTHONDONTWRITEBYTECODE=1
ENV PYTHONUNBUFFERED=1
ENV PYTHONPATH=/app
ENV ENVIRONMENT=production
ENV PATH="/opt/venv/bin:$PATH"
# LibreOffice headless mode environment variables
ENV HOME=/home/appuser
ENV USER=appuser
ENV DISPLAY=:99
# Install only runtime dependencies including LibreOffice for document conversion
RUN apt-get update && apt-get install -y --no-install-recommends \
    libpq5 \
    postgresql-client \
    curl \
    dumb-init \
    gcc \
    g++ \
    libpq-dev \
    build-essential \
    libreoffice \
    default-jre-headless \
    && rm -rf /var/lib/apt/lists/* \
    && apt-get clean
# Create non-root user with specific UID/GID for security
RUN groupadd --gid 1001 appgroup && \
    useradd --uid 1001 --gid 1001 --no-create-home --shell /bin/bash appuser
# Set working directory
WORKDIR /app
# Copy requirements and install Python dependencies
COPY requirements.txt /tmp/requirements.txt
RUN pip install --upgrade pip setuptools wheel && \
    pip install --no-cache-dir -r /tmp/requirements.txt
# Copy application code with proper ownership
COPY --chown=appuser:appgroup . .
# Create necessary directories with proper permissions
RUN mkdir -p /app/logs /app/tmp /home/appuser/.cache /home/appuser/.config && \
    chown -R appuser:appgroup /app /home/appuser && \
    chmod -R 755 /app /home/appuser
# Debug: List contents after copying
RUN ls -la /app/ && echo "=== Scripts directory ===" && ls -la /app/scripts/ || echo "Scripts directory not found"
# Remove unnecessary files for production (keep scripts/init-test-data.sh for entrypoint and preserve public directory)
RUN rm -rf \
    tests/ \
    test_* \
    *.md \
    .git* \
    __pycache__/ \
    *.pyc \
    *.pyo \
    .pytest_cache/ \
    .coverage \
    documentation/ \
    postman/ \
    .env.example \
    scripts/check_system.sh \
    scripts/install.sh \
    scripts/documentations/ \
    scripts/INSTALLATION_* && \
    ls -la scripts/ || echo "Scripts directory listing failed"
# Copy and set up entrypoint script
COPY --chown=appuser:appgroup docker-entrypoint.sh /app/entrypoint.sh
RUN chmod +x /app/entrypoint.sh && \
    if [ -f scripts/init-test-data.sh ]; then \
    chmod +x scripts/init-test-data.sh && \
    echo "init-test-data.sh found and made executable"; \
    else \
    echo "WARNING: init-test-data.sh not found"; \
    fi
# Switch to non-root user
USER appuser
# Expose default port (can be overridden at runtime via API_PORT)
EXPOSE 5001
# Health check (uses API_PORT if provided)
HEALTHCHECK --interval=30s --timeout=10s --start-period=30s --retries=3 \
    CMD sh -c 'curl -fsS "http://localhost:${API_PORT:-5001}/health"'
# Use dumb-init to handle signals properly
ENTRYPOINT ["/usr/bin/dumb-init", "--", "/app/entrypoint.sh"]
# Default command (port configurable via API_PORT)
CMD ["sh", "-c", "uvicorn api_gateway.main:app --host 0.0.0.0 --port ${API_PORT:-5001} --workers ${UVICORN_WORKERS:-1}"]
