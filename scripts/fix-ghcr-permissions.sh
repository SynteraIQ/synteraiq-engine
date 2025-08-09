#!/bin/bash

# Script to diagnose and fix GHCR permissions
set -e

echo "🔍 Checking GitHub Container Registry permissions..."

# Get repository owner in lowercase
OWNER=$(echo "${GITHUB_REPOSITORY_OWNER:-SynteraIQ}" | tr '[:upper:]' '[:lower:]')
REPO_NAME="synteraiq-engine"

echo "Repository: ${OWNER}/${REPO_NAME}"
echo ""

echo "📋 Required Settings:"
echo "1. Repository Settings → Actions → General → Workflow permissions"
echo "   ✓ Read and write permissions"
echo ""
echo "2. If package exists at ghcr.io/${OWNER}/engine:"
echo "   Go to: https://github.com/orgs/${OWNER}/packages/container/engine/settings"
echo "   ✓ Add repository access: ${OWNER}/${REPO_NAME}"
echo "   ✓ Set role: Write"
echo ""
echo "3. Organization Settings (if applicable):"
echo "   Go to: https://github.com/organizations/${OWNER}/settings/packages"
echo "   ✓ Enable package creation"
echo ""

echo "🔐 To create a Personal Access Token (if needed):"
echo "1. Go to: https://github.com/settings/tokens/new"
echo "2. Select scopes: write:packages, delete:packages, repo"
echo "3. Add as secret GHCR_TOKEN in repository settings"
echo ""

echo "🚀 Test the permissions:"
echo "1. Go to Actions tab in your repository"
echo "2. Run 'Test GHCR Permissions' workflow"
echo "3. Check if it succeeds"
echo ""

echo "📦 Manual test (requires docker login):"
echo "docker pull alpine:latest"
echo "docker tag alpine:latest ghcr.io/${OWNER}/engine:test"
echo "docker push ghcr.io/${OWNER}/engine:test"