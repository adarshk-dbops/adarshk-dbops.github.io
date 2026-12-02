# Autonomous Recovery Service on Oracle DB@Azure

**By Adarsh Kumar**

## Recovery starts with the architecture

Database protection starts with three decisions: the acceptable data-loss window, the backup location, and the network capacity needed for backup and recovery.

Oracle Database Autonomous Recovery Service (ARS) brings database-aware backup and recovery to Oracle databases on OCI and Oracle's multicloud database services. Its foundation is Oracle Zero Data Loss Recovery Appliance technology. Oracle introduced the DB@Azure integration to bring that protection to databases running on Oracle Exadata infrastructure in Azure data centers. See Oracle's [DB@Azure introduction and architecture](https://blogs.oracle.com/cloud-infrastructure/zero-data-loss-capabilities-database-at-azure).

This guide focuses on Oracle Database@Azure (DB@Azure), also called Oracle AI Database@Azure, with anonymized configuration examples.

## How the DB@Azure architecture works

![DB@Azure backup architecture showing private endpoints into an Oracle-managed Recovery Service tenancy, replication across Azure availability zones, and a separate LTR path to OCI Object Storage.](/assets/recovery-service/db-at-azure-architecture.png)

*Figure 1. The model follows Oracle's [DB@Azure architecture](https://blogs.oracle.com/cloud-infrastructure/zero-data-loss-capabilities-database-at-azure): private connectivity separates the database environment from Oracle-managed recovery infrastructure. The LTR path is a separate storage decision.*

RMAN sends an initial full backup and subsequent incremental backups through private endpoints. ARS maintains virtual full backups and validates backup integrity on its managed infrastructure, reducing recurring backup and validation work on production database servers. Optional real-time data protection continuously transports redo to reduce the gap between the last protected transaction and an incident.

ARS runs in an Oracle-managed tenancy with regional backup replication. The two Azure zones illustrate regional resilience; confirm the actual region's topology and plan cross-region disaster recovery separately. See the [technical architecture](https://docs.oracle.com/en-us/iaas/recovery-service/doc/recovery-service-architecture.html).

For DB@Azure, operational backups can reside in Azure or in its associated OCI region. Azure-local storage requires a custom protection policy with **Store backups in the same cloud provider as the database** enabled. The policy's locality setting governs operational backups; on-demand long-term retention copies reside in OCI Object Storage Infrequent Access. See the [Recovery Service FAQ](https://www.oracle.com/database/zero-data-loss-autonomous-recovery-service/faq/).

## Benefits and available protection choices

The operational benefit is an incremental-forever backup strategy: after the first full backup, daily changes replace recurring weekly full transfers. Virtual full backups simplify recovery, automated validation improves confidence in recoverability, and a central dashboard exposes protection health and storage usage. Encryption and an optional retention lock add protection against data exposure and early backup deletion. Oracle discusses the wider OCI and multicloud model in [Autonomous Recovery Service for Exadata databases](https://blogs.oracle.com/cloud-infrastructure/autonomous-recovery-service-exadbd).

| Decision | OCI | DB@Azure and other supported multicloud services |
| --- | --- | --- |
| Operational backup location | Recovery Service in OCI | OCI by default, or the database's cloud provider through a custom locality policy where supported |
| Standard protection | Automated backups and archived redo protection | Same service model; validate the provider, database offering and region |
| Real-time protection | Optional premium capability | Optional premium capability for supported database releases and offerings |
| Retention | Oracle-defined policies or a custom recovery window of 14–95 days | Same policy model |
| Immutability | Optional policy retention lock | Same policy control |
| Long-term retention | Independent backups retained for 90–3,650 days | Currently documented for DB@Azure and DB@Google Cloud as well as OCI; do not assume DB@AWS parity |

For DB@Azure, DB@Google Cloud and DB@AWS, confirm provider and regional feature availability in the [FAQ](https://www.oracle.com/database/zero-data-loss-autonomous-recovery-service/faq/) and [backup automation documentation](https://docs.oracle.com/en-us/iaas/recovery-service/doc/backup-automation.html). Databases on ordinary Azure VMs use a different onboarding path from managed DB@Azure.

Real-time protection targets sub-second data-loss exposure under normal connectivity. Monitor actual exposure: redo that has not reached ARS during a network interruption cannot yet be recovered there.

DB@Azure backup usage is billed through the associated Azure subscription and can use MACC, subject to the commercial agreement. See the [service announcement](https://blogs.oracle.com/cloud-infrastructure/zero-data-loss-capabilities-database-at-azure).

## DB@Azure prerequisites: complete these first

Treat the following as a readiness checklist. The authoritative provider-specific reference is [DB@Azure backup prerequisites](https://docs.oracle.com/en-us/iaas/Content/database-at-azure/azubu-backup-prerequisites.html); Oracle's [implementation checklist](https://blogs.oracle.com/infrastructure/autonomous-recovery-service-checklist) adds practical troubleshooting guidance.

### 1. Confirm scope, subscription and capacity

Identify the database offering, Azure region, associated OCI region, tenancy and multicloud subscription. In OCI **Limits, Quotas and Usage**, filter Autonomous Recovery Service by the actual subscription and region. Check both **Protected Database Count** and **Space Used for Recovery Window (GB)**, including planned growth. A limit increase against OCI resources alone does not increase the multicloud subscription's limits. For the calculation procedure and worked example for **Space Used for Recovery Window (GB)**, see [Estimate ARS storage with the OCI Cost Estimator](#estimate-ars-storage-with-the-oci-cost-estimator) later in this article. Use that estimate for initial capacity planning, then reconcile it with the service's projected space usage after onboarding.

### 2. Use the DB@Azure IAM policy template

At the root compartment, use Policy Builder's Autonomous Recovery Service use case and DB@Azure backup template. Its subscription permission must target `ORACLEDBATAZURE`. Assign the appropriate database and network administration groups using the current [provider-specific policy statements](https://docs.oracle.com/en-us/iaas/Content/database-at-azure/azubu-backup-prerequisites.html).

### 3. Verify database and encryption readiness

Check the database release against the [current onboarding requirements](https://docs.oracle.com/en-us/iaas/recovery-service/doc/getting-started-recovery-service.html) and DB@Azure's supported versions. General ARS baselines include 19c RU 19.16 for backups and 19.18 for real-time protection, 21c RU 21.7/21.8 respectively, and Oracle AI Database 26ai RU 23.4 or later.

Verify `COMPATIBLE` is at least `19.0.0`, TDE keys exist for the CDB and every PDB, tablespaces are encrypted, and `WALLET_ROOT` is configured. Preserve the source encryption keys needed for restore. Oracle's [checklist](https://blogs.oracle.com/infrastructure/autonomous-recovery-service-checklist) covers common migration gaps.

### 4. Prepare private connectivity and associate the NSG

Use a private, IPv4-only subnet in the database VCN. On the VM cluster information page, identify the **Backup subnet**, **Backup network security groups**, and client NSG. The documented setup adds the following ARS rules to the VM clusters' default NSGs and the VCN's default security list. A security list applies through its subnet association; verify it is attached to the intended subnet(s).

All entries below are **stateful** (`Stateless: No`), use **TCP**, **all source ports**, and CIDR-based peers. Each table row represents **two rules**: one with destination port **2484** (SQL*Net/RMAN catalog) and one with destination port **8005** (backup pieces).

| Apply to | Direction | Source or destination CIDR | Destination ports |
| --- | --- | --- | --- |
| DB backup subnet default NSG | Ingress | Source: DB subnet CIDR | 2484 and 8005 |
| DB backup subnet default NSG | Egress | Destination: DB subnet CIDR | 2484 and 8005 |
| DB client subnet default NSG | Egress | Destination: backup subnet CIDR | 2484 and 8005 |
| VCN default security list, associated with the relevant subnet(s) | Ingress | Source: backup subnet CIDR | 2484 and 8005 |
| VCN default security list, associated with the relevant subnet(s) | Egress | Destination: backup subnet CIDR | 2484 and 8005 |

Replace the CIDR descriptions with the actual ranges for each cluster. The table preserves the documented deployment's complete ten ARS rules; it is not a universal minimum for every topology. Oracle's [DB@Azure prerequisites](https://docs.oracle.com/en-us/iaas/Content/database-at-azure/azubu-backup-prerequisites.html) describe VCN-wide backup NSG peers. If using narrower subnet ranges as in this example, include every required database source and registered Recovery Service subnet.

![Backup NSG rules with CIDR values redacted, showing stateful ingress and egress for TCP ports 8005 and 2484.](/assets/recovery-service/backup-nsg-rules.png)

*Figure 2. Backup NSG: ingress and egress rules for both ARS ports. Existing ICMP and service-access entries are also visible.*

![Client NSG rules with network ranges redacted, showing egress to the backup subnet on TCP destination ports 8005 and 2484.](/assets/recovery-service/client-nsg-rules.png)

*Figure 3. Client NSG: the two ARS egress rules target the backup subnet. Broad egress, ICMP and TCP entries shown above them are existing baseline rules, not additional ARS requirements.*

![Default security-list ingress rules with source backup CIDRs redacted and TCP destination ports 8005 and 2484 visible.](/assets/recovery-service/security-list-ingress.png)

*Figure 4. Default security list: stateful ingress from the backup subnet for both ARS ports.*

![Default security-list egress rules with destination backup CIDRs redacted and TCP destination ports 8005 and 2484 visible.](/assets/recovery-service/security-list-egress.png)

*Figure 5. Default security list: stateful egress to the backup subnet for both ARS ports.*

For the Object Storage path, also verify service-gateway routing and the appropriate **TCP 443 egress** service rule. NSG and security-list permissions are additive; inspect their combined effect and host firewall rules. Keep the required network paths available for every database node.

### 5. Register the ARS subnet

In the documented example, the Exadata clusters' default backup subnet was **already registered** as a Recovery Service subnet, so no additional registration was needed. Verify that state instead of assuming every new environment is preconfigured.

Open **Oracle AI Database → Database Backups → Recovery Service subnets**. Confirm the intended VCN/subnet and **Active** state, then inspect the registration's association with the VM cluster's backup NSG. If absent, select **Register Recovery Service subnet** (shown as **Add Recovery Service subnet** in the capture), choose the compartment, VCN and subnet, then under **Advanced options** enable **Use network security groups to control traffic**, select the backup NSG and register. Wait for **Active**. See the [DB@Azure registration procedure](https://docs.oracle.com/en-us/iaas/Content/database-at-azure/azubu-backup-prerequisites.html).

![Recovery Service subnets page showing an existing default database backup subnet registration in Active state; compartment, VCN and subnet identifiers are redacted.](/assets/recovery-service/registered-ars-subnet.png)

*Figure 6. Existing ARS subnet registration. This list confirms Active state; verify the NSG association in the registration details.*

### 6. Validate DNS and existing backup jobs

| Resolver used by database nodes | ARS DNS requirement |
| --- | --- |
| Default OCI VCN resolver | With the default DNS option during VM cluster provisioning, the VCN's private resolver resolves the cloud-assigned ARS endpoint names. No additional DNS configuration was needed in this example. Confirm resolution from every node. |
| Custom/corporate resolver, including Azure-hosted DNS | Preserve resolution of the VCN's private ARS names. Configure an OCI private resolver **listening endpoint** reachable from the custom DNS servers, and conditional forwarding for the relevant OCI private DNS zones to that endpoint. Validate routing, endpoint security rules and UDP/TCP 53 connectivity. |

External resolvers should forward to the reachable listening endpoint, not the VCN's link-local resolver address. Test the ARS hostname from every node; `tnsping dbrs` can help when that alias is configured. See the [DNS checklist](https://blogs.oracle.com/infrastructure/autonomous-recovery-service-checklist) and [OCI resolver endpoints](https://docs.oracle.com/en-us/iaas/Content/Network/Concepts/dns-topic-resolver_endpoints.htm).

Reconcile external RMAN schedules and archive-log deletion policies before switching to managed ARS backups. Avoid competing operational backup jobs, and retain a validated recovery path while the first ARS backup completes.

## Backup subnet sizing: reserve room for recovery

For DB@Azure, plan a **dedicated private IPv4 `/24` subnet or larger**. The [DB@Azure prerequisites](https://docs.oracle.com/en-us/iaas/Content/database-at-azure/azubu-backup-prerequisites.html) explicitly instruct administrators to create a new subnet if the backup subnet is smaller than `/24`.

Generic ARS onboarding guidance recommends `/24` and describes `/27` as a constrained minimum. That general minimum should not replace the DB@Azure-specific `/24` instruction. Likewise, the generic auto-registration check for at least 12 free addresses is an initial eligibility check, not a sizing rule for a growing estate. See [Recovery Service subnet guidance](https://docs.oracle.com/en-us/iaas/recovery-service/doc/getting-started-recovery-service.html).

| Prefix | Total addresses | Planning interpretation |
| --- | --- | --- |
| `/24` | 256 | DB@Azure baseline; leave free capacity for service endpoints and growth |
| `/25` | 128 | Smaller than the DB@Azure documented requirement |
| `/27` | 32 | Generic constrained ARS minimum; do not substitute it for the Azure requirement |

These are total addresses; subtract platform reservations and existing allocations. ARS dynamically allocates endpoint addresses, so avoid a fixed IPs-per-database formula. Reserve growth and maintenance headroom, monitor free addresses, and prefer one registration per VCN. Where supported, additional underlying subnets can extend its capacity.

IP capacity and network throughput are separate checks. Size the first full-backup window, sustained incremental and redo traffic, and concurrent restore requirements against available bandwidth. More RMAN channels will not repair an exhausted subnet or a saturated link.

## Walkthrough: Azure-local operational backups

### Create the protection policy

Under **Database Backups → Protection policies**, create a custom policy and set the recovery window. Enable **Store backups in the same cloud provider as the database** to keep operational backups in Azure. Evaluate retention lock before protecting production databases; verify the recovery workflow and retention obligations before locking the policy.

![Protection policy form showing a 14-day retention period and same-cloud storage enabled, with policy and compartment values redacted.](/assets/recovery-service/azure-protection-policy.png)

*Figure 7. Configuration example: a 14-day recovery window with Azure locality enabled. Retention lock is off in this capture; that is an observed setting, not a production security recommendation.*

### Enable automatic backups and verify the result

On the database, configure automatic backups with ARS as the destination and select the custom policy. Confirm the resolved **Backup location** says **Microsoft Azure**. Enable real-time data protection when required by the business RPO, choose a suitable daily backup window, and review what happens to backups after database termination.

![Automatic backup settings showing ARS, Microsoft Azure as the backup location, and real-time data protection enabled; identifying fields are redacted.](/assets/recovery-service/automatic-backups.png)

*Figure 8. Automatic-backup configuration. Locality and real-time protection are separate controls. Retention lock remains disabled in this example.*

Monitor the work request and first backup, then inspect protected-database health, achieved recovery window, data-loss exposure, storage usage, subscription and backup location. A successful configuration request alone does not establish recoverability. See [enabling automatic backups](https://docs.oracle.com/en-us/iaas/recovery-service/doc/enable-automatic-backup.html).

## Estimate ARS storage with the OCI Cost Estimator

Start with measured database and backup data, then use the [OCI Cost Estimator](https://www.oracle.com/cloud/costestimator.html) to price the resulting quantity. The estimator is a budgeting tool, not a substitute for measuring backup growth. Oracle lists ARS pricing in **virtualized GB per month**, with separate standard and Zero Data Loss service options; use the selected meter's definition rather than physical compressed disk consumption. See [ARS pricing](https://www.oracle.com/database/zero-data-loss-autonomous-recovery-service/pricing/).

For an initial planning model, let `F` be the retained baseline footprint, `I` the daily incremental backup volume, `A` the daily retained redo/archive volume, and `R` the recovery window in days. Use consistent GB units and avoid counting real-time redo and its generated archived-log backup twice.

```text
Planning quantity = F + R × (I + A)
Budget quantity   = Planning quantity × (1 + headroom)
```

This planning approximation is not Oracle's billing algorithm. Use consistently measured volumes; retention boundaries, growth and virtualized accounting affect actual usage.

| Illustrative input | Value |
| --- | --- |
| Baseline footprint F | 10,000 GB |
| Daily incremental volume I | 200 GB |
| Daily redo/archive volume A | 100 GB |
| Recovery window R | 35 days |
| Planning headroom | 20% |

```text
10,000 + 35 × (200 + 100) = 20,500 GB
20,500 × 1.20            = 24,600 GB budget quantity
```

To translate the example into a cost estimate:

1. Open the OCI Cost Estimator, select the applicable currency and deployment assumptions, and locate Autonomous Recovery Service.
2. Select the standard or Zero Data Loss offering to match the actual real-time protection choice. Review the displayed unit and SKU; the real-time offering is a distinct priced service, not an assumed free toggle.
3. Enter **24,600 GB** as the illustrative full-month quantity, or supply the baseline, change rate and retention if the estimator derives capacity from those inputs.
4. Apply the current quoted monthly rate `P`: illustrative monthly service cost is `24,600 × P`. Keep standard and real-time scenarios separate rather than double-charging the same capacity.
5. Add LTR separately using retained copy sizes, backup frequency, retention and applicable storage/retrieval charges. Reconcile the estimate with the DB@Azure subscription's actual commercial rates and MACC treatment.

Include the baseline, increments and redo history; do not multiply the database size by 35 full backups or apply an assumed compression discount to a virtualized-GB meter.

After onboarding, replace assumptions with **Recovery window current space used** and **Recovery window projected space used for policy**. Track LTR usage separately and revise the quota request and estimate as retention or growth changes. Oracle documents these measures in [protected database details](https://docs.oracle.com/en-us/iaas/recovery-service/doc/view-recovery-system-details.html).
