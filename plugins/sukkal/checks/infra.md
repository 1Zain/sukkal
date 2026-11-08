---
name: infra
description: Containers, infrastructure-as-code and deployment config are safe
applies_to: ["**/Dockerfile*", "**/*.dockerfile", "**/docker-compose*.yml", "**/compose*.yml", "**/*.tf", "**/*.tfvars", "**/k8s/**", "**/kubernetes/**", "**/helm/**", "**/charts/**", "**/manifests/**", "**/serverless.yml", "**/cloudformation/**", "**/*.bicep", "**/nginx*.conf"]
severity: critical
default: on
---
Infrastructure mistakes hit everyone at once.

Look for:
- Public exposure: open security groups (`0.0.0.0/0`), public buckets, services exposed without auth
- Secrets in plain text in manifests, Dockerfiles, tfvars or environment blocks
- Containers running as root, `privileged: true`, host mounts, or `latest` image tags in production
- Missing resource limits / requests, health checks, or replicas that drop to one
- Destructive Terraform changes: resources that will be replaced or destroyed (renames, changed
  immutable fields), missing `prevent_destroy` on stateful resources
- IAM policies with `*` actions or resources
- Config that differs between environments by accident

Don't report:
- Formatting of YAML or HCL
- Choices the project clearly made on purpose elsewhere in the repo
