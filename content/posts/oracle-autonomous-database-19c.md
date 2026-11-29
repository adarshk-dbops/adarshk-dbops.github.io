# Provisioning Oracle Autonomous Database 19c with Terraform and GitHub Actions

**By Adarsh Kumar**

## Introduction

I have been building my DevOps and Infrastructure as Code (IaC) skills through continuous learning, hands-on practice, and implementation across my projects.

This blog opens a series of practical projects exploring modern DevOps practices for Cloud Engineers, Site Reliability Engineers (SREs), and Infrastructure Engineers. In the posts ahead, I will share implementations, design decisions, and lessons that readers can adapt to their own environments.

I used Terraform and GitHub Actions to provision an Always Free Oracle Autonomous Database 19c on Oracle Cloud Infrastructure. The database is now available, and the deployment runs through a public repository with reusable modules, automated checks, a protected deployment environment, and private remote state.

I chose OCI's Always Free tier to practice these techniques on a working cloud database while keeping infrastructure costs low. It lets me focus on Terraform modules, CI/CD, secrets management, and remote state without starting with a paid database deployment. The tier's constraints also make it useful for learning how to enforce resource limits and recognize where a production design needs additional capabilities.

The aim was to make database provisioning repeatable, reviewable, and easier to maintain. Creating the database was one part of the project. Managing credentials, protecting state, checking proposed changes, and documenting recovery were equally important.

[Explore the project on GitHub](https://github.com/adarshk-dbops/oci-adb19c-always-free)

## Why build this project

Manual provisioning is useful when learning a cloud service. As a repeatable process, however, a sequence of console clicks leaves several questions: Which settings were selected? Who reviewed them? How would someone recreate the environment? What happens when a change fails?

This project puts those decisions in version control. Terraform describes the desired infrastructure, GitHub pull requests provide a review path, and GitHub Actions executes a consistent delivery process. Oracle 19c and the Always Free tier give the project a specific, practical boundary for development and learning.

## The high level architecture

The architecture has two separate flows: infrastructure provisioning and database connectivity.

```mermaid
flowchart TD
    A[Developer pull request] --> B[CI validation and mocked tests]
    B --> C[Reviewed merge to main]
    C --> D[Production environment approval]
    D --> E[Terraform plan]
    E --> F[Always Free policy checks]
    F --> G[Apply the saved plan]
    G --> H[Oracle Autonomous Database 19c]
    E <--> S[Private Object Storage state and lock]
    G <--> S
    L[SQL client with wallet] -->|mTLS and IP allowlist| H
```

**Provisioning flow.** A GitHub hosted runner authenticates to OCI using an API signing credential supplied through protected environment secrets. Terraform calls OCI management APIs, reads the required metadata, creates a plan, and applies the checked plan. A private OCI Object Storage bucket holds the shared Terraform state.

**Connection flow.** A developer or application connects to the database endpoint using mTLS, an appropriate wallet, database credentials, and an allowed client address. The provisioning runner does not execute SQL and does not need to appear in the database’s client allowlist.

Keeping these flows separate makes access decisions clearer. A successful Terraform apply establishes that provisioning succeeded; an application connection test is a separate check.

## Organizing Terraform for reuse

The repository separates deployment roots from reusable modules:

```text
bootstrap/                     State storage deployment root
environments/free/             Database deployment root
modules/autonomous-database/   Database resource and validation
modules/state-bucket/          Private versioned state bucket
.github/workflows/             CI and deployment workflows
scripts/                       Credential preparation and plan policy
docs/                          IAM guidance and operations runbook
```

The database module defines the resource contract, while the environment root supplies deployment inputs and configures the provider and backend. This gives future environments a clear place for their own settings without copying the database resource definition.

State storage is bootstrapped separately because the database backend needs an existing bucket. After creating that bucket, bootstrap state is migrated to it. Bootstrap and database deployments use different state keys so their resource histories remain separate.

Terraform and provider versions are pinned in the deployment roots, and provider checksum lockfiles are committed. This reduces unexpected dependency changes during routine initialization. Dependabot proposes updates through pull requests rather than silently changing the toolchain.

## Following a change through the pipeline

### Validate proposed changes without OCI secrets

Pull requests run formatting checks, initialize Terraform without the remote backend, validate both deployment roots, execute six mocked Terraform tests, and run twelve JavaScript policy tests. These jobs do not receive OCI credentials.

The mocked tests cover the module contract and rejection cases such as a wrong region, unavailable free-version eligibility, an open allowlist, and a weak password. They catch configuration regressions without creating cloud resources. Live authentication, quota, service capacity, and SQL connectivity require additional checks.

### Deploy trusted code through a protected environment

After a reviewed merge to `main`, the deployment workflow runs CI again. Deployment also requires the repository switch `DEPLOY_ENABLED=true` and the `production` environment’s approval rules. Manual runs support a plan-only mode and an apply mode.

The deployment job prepares temporary OCI authentication files, initializes the remote backend, saves a binary plan, checks its JSON representation against the project policy, and applies that exact saved plan when apply is requested. Temporary credentials and plan files are removed afterward.

One detail matters when describing the approval design: the environment gate runs before the deployment job, so approval happens before that job creates its plan. A separate plan-only run can support human review, but a later apply run produces a fresh plan. This implementation does not claim to provide a separate human approval of the exact binary plan.

## Making the free tier an explicit policy

The configuration explicitly requests Always Free and Oracle 19c, disables autoscaling, requires mTLS, and requires a narrow IPv4 allowlist. Live preconditions check the tenancy home region and whether OCI advertises the requested version as eligible for the free tier.

A separate JavaScript policy evaluates the resolved Terraform plan. It rejects a paid-tier flag, an unexpected database version, unsafe or unknown required settings, additional managed resources, deletion or replacement, disabled mTLS, and a missing or overly broad allowlist.

This adds a check on the proposed infrastructure itself, beyond checking variable syntax. If eligibility or capacity is unavailable, the workflow fails rather than selecting a paid alternative. These are delivery controls; they are not a tenancy-wide spending cap.

## Protecting credentials state and changes

| Practice | How it helps in this project |
| --- | --- |
| GitHub environment secrets | Keep API signing credentials and the ADMIN password outside public source files. |
| Credential-free pull request jobs | Keep proposed code from forks away from OCI credentials. |
| Private remote state | Give operators and CI a shared resource record with controlled access. |
| State locking and workflow concurrency | Coordinate Terraform writers and avoid cancelling an active apply because a newer run arrived. |
| Bucket versioning | Retain prior state versions for controlled recovery. |
| Full commit SHA action pins | Make the selected action revisions explicit and reviewable. |
| Branch and environment protection | Require the configured review and validation path before deployment. |
| Deletion protection and plan checks | Block ordinary accidental database deletion or replacement through this workflow. |

Terraform state and saved plans can contain the ADMIN password even when inputs are marked `sensitive`. The project therefore keeps these files out of Git and public workflow artifacts. Bucket versions require the same careful access control as current state; state versioning is not a backup of database data.

The native OCI backend supports locking, and HashiCorp recommends bucket versioning for state recovery. [Read the OCI backend documentation](https://developer.hashicorp.com/terraform/language/backend/oci).

Scoped IAM permissions are another important part of the design. The repository documents a dedicated automation identity and compartment- and bucket-scoped policies. Effective permissions still need to be reviewed in the target tenancy; repository settings alone cannot establish least privilege.

## Where this approach is useful

**Development and proof of concept work.** Teams can review the database definition alongside application changes and reuse the module when preparing another suitable environment. This project manages infrastructure; schema migrations and application deployment would be separate stages.

**Team handover.** A new maintainer can follow the module inputs, workflow, IAM guidance, and runbook instead of reconstructing provisioning choices from memory. The repository explains how to investigate failed applies, inspect drift, recover state, and rotate credentials.

**Safer routine changes.** A proposed change is visible in a pull request, checked automatically, and evaluated as a real plan before execution. This reduces reliance on manual checks while preserving an explicit review point.

**Learning and interview preparation.** The project connects cloud databases, infrastructure as code, CI/CD, secrets, IAM, state management, and policy checks in one working implementation. It also offers concrete tradeoffs to discuss, including credential lifetime, approval placement, and the limits of a free service.

## Knowing the operational limits

Always Free does not support a private database endpoint, which is why this implementation uses a public endpoint with mTLS and an explicit allowlist. Oracle also documents home-region placement, service limits, inactivity handling, and restricted backup and restore capabilities. Those conditions matter when choosing workloads. [Read Oracle’s current Always Free documentation](https://docs.oracle.com/en-us/iaas/autonomous-database-serverless/doc/autonomous-always-free.html).

The database is configured as Always Free, but the entire tenancy is not automatically cost-free. Object Storage consumption, retained versions, requests, other resources, and applicable service terms still need attention. A failed apply also does not guarantee rollback; operators must inspect OCI and state before retrying.

For a production deployment, I would evaluate private connectivity, independent reviewers, short-lived workload identity where supported, monitoring, tested data recovery, application-specific database users, and SQL connection tests. These are requirements to assess and implement, rather than capabilities to assume from a successful infrastructure deployment.

## What the completed project demonstrates

The completed GitHub Actions run successfully planned and applied the database, and OCI reports the instance as available on 19c and marked Always Free, with 20 GB of storage and mTLS enabled.

The broader value is the delivery process around that database: configuration that can be reviewed, tests that catch regressions, secrets kept outside source control, shared state with locking, and operational guidance for the next maintainer.

[Browse the implementation](https://github.com/adarshk-dbops/oci-adb19c-always-free) · [View the successful deployment](https://github.com/adarshk-dbops/oci-adb19c-always-free/actions/runs/46297735632)
