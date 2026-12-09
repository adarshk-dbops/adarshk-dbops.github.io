# When Amazon EFS stalls your Data Pump jobs on Oracle Database@AWS

**By Adarsh Kumar**

Your first Data Pump export after cutover reaches table processing and goes quiet. An Oracle Scheduler job that writes to the same share runs past its usual finish time. You log in to the database node and find Amazon Elastic File System (EFS) mounted exactly where you expect it.

If you’ve just moved to Oracle Exadata Database Service on Dedicated Infrastructure (ExaDB-D) through Oracle Database@AWS, ask which NFS client Oracle uses when it opens the file. Amazon EFS does not support Oracle Direct NFS (dNFS). Oracle’s documented fix is to disable dNFS for the affected homes, remove EFS-related `oranfstab` mappings, and keep the EFS mount on the Linux kernel NFS client using NFSv4.1. [Oracle Database@AWS EFS troubleshooting](https://docs.oracle.com/en-us/iaas/Content/database-at-aws-exadata-awstr/awstr-tr-oracle-exadata-database-service-dedicated-infrastructure.html)

## How ExaDB-D should reach Amazon EFS

![Logical architecture showing two ExaDB-D RAC nodes in an ODB network. Each node mounts the same Amazon EFS file system at the same path using Linux kernel NFS. Private NFSv4.1 traffic on TCP 2049 reaches an EFS mount target in an Amazon VPC. Oracle Direct NFS is unsupported for EFS.](/assets/amazon-efs-exadb-d/efs-access-architecture.svg)

*Each eligible RAC node uses its own Linux NFS mount at the same path. The EFS mount target provides the private network entry point to the shared file system.*

The diagram shows the logical file I/O path. Amazon EFS listens for NFS on TCP 2049 at the mount target. [AWS guidance on EFS network access](https://docs.aws.amazon.com/efs/latest/ug/network-access.html)

## The useful wait was in the worker

The table export reached object processing and then stalled. The next step was to check the master and worker sessions.

![Data Pump export output showing table data and table statistics object processing.](/assets/amazon-efs-exadb-d/data-pump-export.png)

*Figure 1. The last visible output was object processing. It tells you how far the export got before it stalled.*

The master process (`DM00`) was in the idle wait `wait for unread message on broadcast channel`. The worker (`DW00`) was waiting on `Disk file operations I/O`. A sustained file I/O wait while progress stops is a reason to trace the path behind the Data Pump directory object. A single wait sample can only tell you where the process was at that moment.

![Data Pump worker DW00 waiting on Disk file operations I/O and master DM00 waiting for an unread message on the broadcast channel.](/assets/amazon-efs-exadb-d/data-pump-waits.png)

*Figure 2. The worker’s file I/O wait points to the next diagnostic check.*

Apply the same reasoning to a Scheduler job that stalls. Identify the step doing file I/O and check whether it uses the same mount. For an external job, check its host, OS identity, and actual file access separately. What you learn from the Data Pump worker tells you where to look.

## A Linux mount and a Direct NFS session can show up together

On the affected database node, inspect the mount options in Linux. Confirm that the specific mount behind the Oracle directory object shows `vers=4.1`.

```bash
nfsstat -m
```

Then connect as `SYSDBA` to the instance where the workload is running and check the servers Oracle has accessed via Direct NFS.

```sql
SELECT svrname, dirname FROM v$dnfs_servers;
```

In this case, the same EFS endpoint appeared in both outputs. `nfsstat -m` showed the kernel’s NFSv4.1 mount, and `V$DNFS_SERVERS` showed that Oracle had also accessed the endpoint through dNFS. Compare the server values in your environment. Rows for some other NFS server establish dNFS activity for that server, and an empty view by itself shows only that the view currently reports no servers. [Oracle Database Reference for V$DNFS_SERVERS](https://docs.oracle.com/en/database/oracle/oracle-database/19/refrn/V-DNFS_SERVERS.html)

![SQL output with an EFS server entry in V$DNFS_SERVERS, followed by Linux nfsstat output showing vers=4.1. Server and client addresses are masked.](/assets/amazon-efs-exadb-d/dnfs-and-kernel-nfs.png)

*Figure 3. Before redaction, the EFS endpoint matched in both outputs. The Linux mount options still showed NFSv4.1.*

## Move EFS access to the Linux NFS client

Plan a maintenance window and a controlled database restart. Confirm that EFS is reachable with the expected permissions, verify the Oracle home for each affected instance, and check whether other workloads in those homes depend on dNFS. Disabling dNFS changes the client used by the Oracle home, so those dependencies belong in the change plan.

As the Oracle software owner, run Oracle’s disablement target from the confirmed database home.

```bash
cd "${ORACLE_HOME:?Set ORACLE_HOME to the target database home}/rdbms/lib" &&
  make -f ins_rdbms.mk dnfs_off
```

Back up any relevant `oranfstab` configuration for rollback and remove its EFS-related mappings. Preserve the Linux NFSv4.1 mount. Restart the affected database instances through the approved procedure. For RAC, follow Oracle’s SRVCTL restart procedure and apply the documented changes on every relevant node and in each applicable Oracle or Grid home before returning services to normal. [Oracle’s corrective procedure for ExaDB-D](https://docs.oracle.com/en-us/iaas/Content/database-at-aws-exadata-awstr/awstr-tr-oracle-exadata-database-service-dedicated-infrastructure.html)

### Why RAC can make the stall look intermittent

A SCAN connection can land on any instance serving the service. If only one RAC node has the intended mount and home configuration, testing on that node may pass while the same operation fails or stalls elsewhere. Mount the same EFS file system at the expected path on every RAC node, and verify that the Data Pump directory object resolves to shared storage accessible to its workers. [Oracle EFS guidance for RAC](https://docs.oracle.com/en-us/iaas/Content/database-at-aws-exadata-awstr/awstr-tr-oracle-exadata-database-service-dedicated-infrastructure.html) · [Oracle Data Pump and RAC](https://docs.oracle.com/en/database/oracle/oracle-database/19/sutil/oracle-data-pump-overview.html)

## Prove the fix with the workloads that stalled

1. **Check the client after restart.** On every affected instance, confirm that `V$DNFS_SERVERS` is empty after a test run and that the new startup entries in the instance alert log no longer report the Direct NFS ODM library. Recheck `nfsstat -m` on each node for `vers=4.1`. [Oracle’s post-change validation](https://docs.oracle.com/en-us/iaas/Content/database-at-aws-exadata-awstr/awstr-tr-oracle-exadata-database-service-dedicated-infrastructure.html)
2. **Exercise the same EFS path.** Run a small read/write test as the workload’s OS identity, then run a small Data Pump export against the same directory object with fresh dump and log names. Verify that it finishes and leaves readable output. Rerun the affected Scheduler action and confirm its run status and expected output. If your workflow uses EFS for RMAN, include an RMAN check against that path.
3. **Check each service placement.** Exercise the service on every RAC instance eligible to run it and record the instance for each test. If an OS file test also stalls, investigate EFS reachability, DNS resolution, and NFS mount options from that node. If shell I/O works and Oracle still stalls, recheck the instance’s home, the new startup entries, the directory object, and the worker wait. [AWS Linux mount considerations for EFS](https://docs.aws.amazon.com/efs/latest/ug/mounting-fs-mount-cmd-general.html)

For the next cutover, make a small EFS-backed Data Pump export and a representative Scheduler run part of the validation. A successful mount check gets you to the start of that test. A finished job with readable output tells you the workload can use the storage.
