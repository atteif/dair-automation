# Digital.ai Release 25.3.4 - GitOps ArgoCD Helm Framework

## Overview
This framework orchestrates Kubernetes deployments using:
- Digital.ai Release (orchestration)
- ArgoCD (GitOps deployment)
- Helm (application packaging)
- GitLab (source of truth)

## Flow
1. Validate inputs
2. Validate Git repo
3. Trigger ArgoCD Sync
4. Wait Healthy/Synced
5. Optional rollback
6. Notifications

## Components
- frontend
- backend
- payment

## Usage
Set variables in Digital.ai Release:
- gitRepository
- gitRevision
- applications
- environment
- argocdServer
- namespace