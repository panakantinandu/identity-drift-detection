# Threat Model

## Executive Summary

This document outlines the threat actor, attack scenarios, and detection gaps 
for the Identity Drift Detection system.

---

## Threat Actor Profile

### Type: Post-Compromise IAM Escalator

**Prerequisites:**
- Attacker has stolen or hijacked AWS credentials for a **low-privilege** principal
  - Example: Lambda execution role, EC2 instance role, OIDC-federated user
  - **Not** the root account or primary IAM user

**Capability:**
- Can call AWS APIs (any action the initial principal allows)
- Can assume roles that trust the initial principal
- Cannot modify IAM policies (if they could, the system is already broken)

**Goal:**
- Escalate from low privilege to **administrator** or equivalent
- Establish **persistence** for re-entry if initial access is revoked
- Exfiltrate data or disrupt services

**Timeline:**
- Discovery → exploitation → escalation → persistence → exfiltration
- **Total window: minutes to hours** (faster than manual response)

---

## Attack Scenarios

### Scenario 1: Service Role Compromise + Managed Policy Escalation

**Setup:**
```
Lambda: my-data-processor
  - Execution role: DataProcessorRole
  - Attached policy: S3:ReadOnly
  - Trust policy: only Lambda service can assume
```

**Attack:**
```
1. Attacker steals DataProcessorRole credentials (via environment variable exposure)
2. Attacker calls iam:AttachRolePolicy(DataProcessorRole, AdministratorAccess)
   - Wait, DataProcessorRole has no IAM permissions!
   - Attack fails

3. Attacker assumes a role that *does* have iam:PassRole + iam:AttachRolePolicy
   (if available in account)
   - Attacker calls:
     aws iam create-role --assume-role-policy-document <attacker-controlled>
     aws iam attach-role-policy --role-name <admin-role>
   - Attacker creates a new administrative role
   - Attack succeeds
```

**Detection:**
- New role ARN appears in today's snapshot
- System **does not alert** (only monitors existing roles)
- **Gap: This attack goes undetected**

**Mitigation:**
- Monitor `iam:CreateRole` via CloudTrail (real-time)
- Or: Configure SCPs to prevent role creation outside allowlist

---

### Scenario 2: Federated User Role Compromise + Inline Policy Escalation

**Setup:**
```
OIDC IdP: GitHub Actions
  - Federated role: GitHubActionsRole
  - Attached policy: EC2:Describe*, S3:Read*
  - Trust policy: GitHub OIDC provider
```

**Attack:**
```
1. Attacker compromises GitHub Actions workflow secret
   (pushes malicious code, steals OIDC token)
2. Attacker assumes GitHubActionsRole via OIDC
3. Attacker calls iam:PutRolePolicy to add inline admin policy
   - GitHubActionsRole has NO IAM permissions
   - Attack fails

4. Attacker exploits STS:AssumeRole to switch to another role
   (if trust policy allows)
   - Attacker assumes RoleB (which has iam:PutRolePolicy)
   - Attacker adds inline policy to RoleB
   - Attack succeeds
```

**Detection:**
- If attacker modifies RoleB's inline policies, system detects +4 risk
- Alerts SNS: `RoleB risk_score 4`
- **System catches this scenario ✓**

**Response:**
- On-call engineer receives SNS alert
- Logs in; queries CloudTrail for who called iam:PutRolePolicy
- Sees GitHubActionsRole → RoleB assumption
- Initiates incident response

---

### Scenario 3: Persistence via Trust Policy Modification

**Setup:**
```
Application role: WebApiRole
  - Attached policy: AmazonEC2FullAccess
  - Trust policy: only EC2 service can assume
```

**Attack:**
```
1. Attacker compromises EC2 instance profile (via compromised host)
2. Attacker assumes WebApiRole
3. Attacker calls iam:UpdateAssumeRolePolicyDocument
   - Wait, WebApiRole has no IAM permissions again!
   - Attack fails

4. Attacker assumes another role that *does* have iam:UpdateAssumeRolePolicyDocument
   (example: DevOpsRole)
5. Attacker modifies WebApiRole's trust policy:
   
   OLD:
   {
     "Principal": {"Service": "ec2.amazonaws.com"}
   }
   
   NEW:
   {
     "Principal": {
       "Service": "ec2.amazonaws.com",
       "AWS": "arn:aws:iam::ATTACKER-ACCOUNT:root"
     }
   }

6. Attacker establishes persistent backdoor:
   - Even if WebApiRole compromise is discovered and revoked
   - Attacker can still assume WebApiRole from their own AWS account
```

**Detection:**
- Old snapshot: trust policy = `{"Principal": {"Service": "ec2.amazonaws.com"}}`
- New snapshot: trust policy = `{... + "AWS": "arn:aws:iam::ATTACKER-ACCOUNT:root"}`
- Byte-for-byte comparison detects change
- System triggers +5 risk
- Alerts SNS: `WebApiRole risk_score 5`
- **System catches this scenario ✓**

**Response:**
- On-call engineer receives SNS alert
- Queries CloudTrail for `UpdateAssumeRolePolicyDocument` calls
- Reverts trust policy to known-good state
- Investigates which role made the change (potential lateral movement)

---

### Scenario 4: Attacker with Full IAM Permissions (Already Won)

**Setup:**
```
Attacker compromises: AdministratorRole
  - Attached policy: AdministratorAccess
  - Trust policy: attacker-controlled
```

**Attack:**
```
1. Attacker has already won
2. Attacker disables this system:
   iam:DeleteRole(DriftAnalyzerRole)
   iam:DeleteRole(SnapshotCollectorRole)
   
   Or:
   
   iam:DeleteFunction(IAMDriftAnalyzer)
   iam:DeleteFunction(IAMSnapshotCollector)
3. System stops running
```

**Detection:**
- **This system is bypassed**
- Attacker has root-level access; they can disable any detection

**Mitigation:**
- **This system assumes the attacker does NOT have full IAM permissions**
- If attacker has AdministratorAccess, use different tools:
  - AWS CloudTrail (logs all API calls)
  - VPC Flow Logs (network anomalies)
  - GuardDuty (ML-based threat detection)
  - AWS Config rules (preventive controls)

**Key insight:** Identity Drift Detection catches **mid-tier escalations** 
where attacker has compromised a service role but not yet reached admin.

---

## Detection Capabilities Matrix

| Attack | Type | Detected? | Risk Score | Notes |
|--------|------|-----------|-----------|-------|
| Managed policy added | Existing role escalation | ✓ Yes | +3 | CloudTrail visible |
| Inline policy added | Existing role escalation | ✓ Yes | +4 | API-driven; harder to revert |
| Trust policy modified | Persistence backdoor | ✓ Yes | +5 | **Most dangerous** |
| Role created | New admin role | ✗ No | — | Requires CloudTrail monitoring |
| Policy statement modified | Stealth escalation | ✗ No | — | Existing policy counts don't change |
| Credential issued | Separate principal | ✗ No | — | Outside IAM role scope |
| Root account compromised | Complete loss | ✗ N/A | — | Use different detection strategy |

---

## Non-Goals & Boundary Conditions

### This system does NOT protect against:

1. **Initial Compromise**
   - If attacker steals credentials, they have access
   - Detection happens *after* the fact
   - Use AWS Secrets Manager, EC2 IMDSv2, OIDC tokens to prevent credential exposure

2. **Insufficient Trust Relationships**
   - Example: Role A can assume any role due to overly broad trust policy
   - Use AWS Config rule: `iam-policy-no-statements-with-admin-access`
   - Or: Security Hub custom insights

3. **Overly Permissive Policies**
   - Example: Role has `iam:*` on all resources
   - Use AWS Access Analyzer or Security Hub
   - Or: Implement SCPs at organization level

4. **Data Exfiltration**
   - If attacker escalates to S3:*, they can read all data
   - Use VPC endpoints, bucket policies, encryption
   - Outside IAM scope

5. **Cross-Account Attacks**
   - Attacker assumes role in Account B from Account A
   - This system only monitors Account A
   - Deploy to each account separately

---

## Response Playbook

### Upon SNS Alert (RiskScore >= 7)

**Immediate (< 5 min):**
1. Acknowledge alert in Slack / email
2. Log in to AWS account (MFA required)
3. Navigate to IAM → Roles → [RoleName from alert]
4. Review "Trust relationships" and "Permissions" tabs
5. Compare against last known-good configuration

**Investigation (5-30 min):**
```bash
# Query CloudTrail for recent changes to this role
aws cloudtrail lookup-events \
  --lookup-attributes AttributeKey=ResourceName,AttributeValue=<RoleName> \
  --max-results 20

# Identify who made the change
# Escalate if: principal = unexpected user/role
```

**Remediation (30-60 min):**
```bash
# Option 1: Revert to known-good configuration
aws iam update-assume-role-policy-document \
  --role-name <RoleName> \
  --policy-document file://known-good-trust-policy.json

# Option 2: Detach recently added policies
aws iam detach-role-policy \
  --role-name <RoleName> \
  --policy-arn arn:aws:iam::aws:policy/...

# Option 3: If compromised principal is unknown, rotate credentials
aws iam delete-access-key --user-name <suspected-user> --access-key-id <key>
```

**Post-Incident (> 1 hour):**
1. Document findings in runbook / incident report
2. Update DynamoDB manual entry (remove drift entry post-fix)
3. Escalate to security team for root cause analysis
4. Identify which principal was compromised (and how)
5. Implement preventive control (SCPs, trust policy templates, etc.)

---

## Assumptions & Limitations

### Assumptions (Critical)

1. **Snapshots are accurate:**
   - AWS IAM API returns correct state
   - No eventual consistency issues in IAM

2. **Attacker cannot delete snapshots:**
   - S3 versioning is enabled
   - S3 bucket is not writable by compromised role

3. **Attacker has limited IAM permissions:**
   - Can assume a specific role
   - Cannot call iam:DetachRolePolicy, iam:PutRolePolicy, etc. on other roles
   - (If they can, they've already won)

4. **24-hour detection latency is acceptable:**
   - For breach forensics, not breach prevention
   - If you need real-time, layer CloudTrail monitoring separately

### Limitations

1. **Daily granularity:**
   - Rapid escalation/revert within 24 hours goes undetected
   - Estimated risk: <1% of real incidents (most attackers don't revert)

2. **Single-account only:**
   - No visibility into cross-account assume-role chains
   - Requires separate deployment per account

3. **Snapshot timing:**
   - Always runs at 1:00 AM UTC
   - If your account is in APAC, this is midday
   - You may want custom timing; modify cron expression

4. **No policy diffing:**
   - Detects "inline policy was added" but not "what permissions were added"
   - Requires separate CloudTrail + Athena queries for detail

---

## Comparison to AWS Native Services

| Service | Real-Time | Drift Detection | Cross-Account | Cost |
|---------|-----------|-----------------|----------------|------|
| **This system** | No (24h) | ✓ Yes | No | Free tier |
| CloudTrail | Yes | Maybe* | Yes | $2/month+ |
| Config | No (6h) | ✓ Limited | Yes | $0.003/config item/month |
| Security Hub | No (varies) | ✓ Yes | Yes | $0.10/finding/month |
| GuardDuty | Yes | No | Yes | $2-3/account/month |

*CloudTrail detects the *event*, but requires custom logic to correlate 
and identify "malicious" drift vs. legitimate changes.

---

## Conclusion

Identity Drift Detection is a **post-compromise forensic tool** for the 
**mid-tier escalation window**: after initial access, before admin access.

It complements (not replaces) AWS Config, Security Hub, GuardDuty, 
and CloudTrail.

**Use it when:**
- You want a simple, low-cost drift detector
- 24-hour latency is acceptable
- You have 1 AWS account (or multiple independent accounts)

**Don't use it if:**
- You need real-time alerts (CloudTrail + EventBridge)
- You need comprehensive IAM auditing (Config + Security Hub)
- You need to detect all privilege escalations (GuardDuty + Security Hub)
