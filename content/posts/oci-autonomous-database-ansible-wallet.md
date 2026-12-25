# Provision an Always Free Oracle Autonomous Database and deploy its wallet with Ansible

**By Adarsh Kumar**

A database can be available in OCI while the application still cannot use it. The client needs the right wallet files, a working network path, and a database login. This Ansible project ties those steps together and tests the connection from the application VM before switching the wallet it uses.

## The Always Free network design

The controller and application VM share a private subnet in the tenancy home region. The Autonomous AI Transaction Processing database shares their compartment and uses a public endpoint outside the VCN. If the design requires a private endpoint in a dedicated subnet, use paid Serverless. [Oracle Always Free limits](https://docs.oracle.com/en-us/iaas/autonomous-database-serverless/doc/autonomous-always-free.html) · [Oracle private endpoints](https://docs.oracle.com/en-us/iaas/autonomous-database-serverless/doc/private-endpoints-autonomous.html)

![OCI architecture showing two private Compute instances, a NAT Gateway, Vault, and the public Always Free database endpoint. The controller reads secrets and provisions the database. It sends the wallet over private SSH to the application VM, which connects to the database over mTLS.](/assets/oci-autonomous-database-ansible-wallet/architecture.png)

The controller uses TCP 443 through the NAT Gateway to reach OCI Auth, Secrets, and Database APIs. Wallet transfer stays inside the subnet on TCP 22. Both VMs need outbound TCP 1522 through NAT for this playbook. The controller creates and checks the limited test login, then the app VM validates the installed wallet. [OCI NAT Gateway](https://docs.oracle.com/en-us/iaas/Content/Network/Tasks/NATgateway.htm) · [Autonomous Database connectivity](https://docs.oracle.com/en-us/iaas/autonomous-database-serverless/doc/connect-introduction.html)

## Separate OCI, SSH, and database credentials

The controller authenticates to OCI using its instance principal. A dynamic group identifies that Compute instance. The guide includes IAM policies for reading specific Vault secret bundles and for looking up, creating, or starting the database in its compartment. Oracle’s wallet action generates credentials for the selected database. [OCI instance principals](https://docs.oracle.com/en-us/iaas/Content/Identity/Tasks/callingservicesfrominstances.htm) · [Autonomous Database IAM permissions](https://docs.oracle.com/en-us/iaas/autonomous-database-serverless/doc/autonomous-database-iam-policies.html)

Store four separate values in OCI Vault. The deployment SSH key authenticates Ansible to the app VM. The database `ADMIN` password stays on the controller, where it is used for provisioning and to set up a connectivity-test login with `CREATE SESSION`. The app VM uses the test login password and wallet password for validation. The controller also verifies the app VM’s SSH host key against its `known_hosts` file.

## Provision, stage, and verify

1. **Find or create the database.** Ansible looks for an exact database-name match in the target compartment. An absent database is created with `is_free_tier: true`. A compatible stopped database can be started, and the playbook waits for `AVAILABLE` before downloading the wallet.
2. **Stage the instance wallet.** The controller requests a wallet for that database and copies the archive over SSH into a new app-side release directory. The example extracts `tnsnames.ora` and `ewallet.pem` for python-oracledb Thin with owner-only permissions and removes the archive. [Oracle wallet guidance](https://docs.oracle.com/en-us/iaas/autonomous-database-serverless/doc/connect-download-wallet.html) · [python-oracledb Thin mTLS setup](https://python-oracledb.readthedocs.io/en/stable/user_guide/connection_handling.html)
3. **Run SQL from the app VM.** The test uses the TNS alias and staged wallet, verifies the server’s identity, and executes this query. The result must include `1` and `tcps`. [Oracle session protocol check](https://docs.oracle.com/en/database/oracle/oracle-database/26/dbseg/configuring-transport-layer-security-encryption.html)

~~~sql
SELECT 1, SYS_CONTEXT('USERENV', 'NETWORK_PROTOCOL') FROM DUAL;
~~~

After the query succeeds, Ansible switches the `current` symlink to the new release. A failed test leaves the previous release active. The controller then removes its temporary wallet and SSH key. Keep deployment runs for the same database serialized so they cannot race during lookup, creation, or wallet activation.

## Run the example

The repository includes the playbook, example inventory and configuration, and a runbook with networking, Vault, IAM, and SSH setup. From the project folder on the controller, copy the examples to make your local settings.

~~~bash
cp inventory.example.yml inventory.yml
cp config.example.yml config.yml
~~~

Fill in the private app address, the region and compartment, and the Vault secret references. Follow the runbook to install the project dependencies and run all three Ansible plays under a local lock. The example was syntax-checked and exercised with simulated OCI and database responses. The SQL check in your own tenancy is the final validation that the deployed wallet works.
