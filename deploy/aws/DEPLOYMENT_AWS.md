# AWS-Compatible Deployment Guide (PREVENTIQ AI)

PREVENTIQ AI runs 100% locally with SQLite and zero cloud dependencies, and includes a ready-to-deploy AWS reference configuration:

## Target AWS Topology
- **Frontend (`frontend/Dockerfile`):** Static React bundle served via **Amazon S3 + CloudFront** (or Nginx container on ECS behind ALB).
- **Backend API (`backend/Dockerfile`):** **Amazon ECS Fargate** running `uvicorn app.main:app` behind an **Application Load Balancer (ALB)** routing `/api/*` and `/docs`.
- **Shared Database:** **Amazon RDS for PostgreSQL** (via `DATABASE_URL` injected from AWS Secrets Manager). Note: add `psycopg2-binary` when building PostgreSQL images.
- **Persistent Files & Model Artifacts:** **Amazon EFS** mounted at `/mnt/efs/preventiq` (configured via `UPLOAD_DIR`, `PROCESSED_DIR`, `MODEL_REGISTRY_DIR`), preserving raw uploaded datasets, engineered feature matrices, and trained `.joblib` ML bundles across task restarts.
- **Observability & Security:** CloudWatch Logs (`/ecs/preventiq-ai`), AWS Secrets Manager for `SECRET_KEY` and `DATABASE_URL`, and `SEED_DEFAULT_USERS=false` in production.

## Local Container Verification (Optional)
```powershell
docker compose up --build
```
