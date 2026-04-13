# Design Decisions

## Why Daily Snapshots, Not Real-Time CloudTrail?

### CloudTrail Approach (Real-Time)
**Pros:**
- Instant detection (seconds)
- Captures all API calls with full context
- Perfect for compliance logging

**Cons:**
- High noise (thousands of routine API calls daily)
- Expensive to process at scale ($5+/month for processing)
- Requires complex state machine to correlate events
- 90-day retention limit; forensic value decays quickly

### Snapshot Approach (Daily)
**Pros:**
- Clean audit trail (state before/after)
- Low false positives (only detect actual drift)
- Permanent S3 versioning (forensically sound)
- Free-tier safe (zero cost)
- Easy to explain and debug

**Cons:**
- 24-hour detection latency
- Misses rapid escalation/revert within same day (<1% of incidents)

**Decision:** Snapshot approach for post-compromise forensics (our goal). 
If you need real-time detection of *any* IAM modification, layer CloudTrail + EventBridge separately.

---

## Why DynamoDB (Partition Key), Not Time-Series Database?

### Time-Series Approach (InfluxDB, Timestream)
**Pros:**
- Natural fit for time-windowed queries
- Easy to graph drift over time

**Cons:**
- Additional AWS service = additional cost and operational overhead
- Timestream: ~$0.30/million ingested data points (not free-tier)
- Requires schema management

### DynamoDB (On-Demand)
**Pros:**
- Free-tier safe (25 WU/month included)
- Simple: partition key = RoleName, scan for drift history
- Immutable audit trail (never overwrite, only append in manual tests)

**Cons:**
- Less natural for time-series queries (requires scan + filter)
- Can't easily graph "drift over time" without exporting to GraphQL/QuickSight

**Decision:** DynamoDB for simplicity and cost. If you need historical graphing, 
export DynamoDB data to S3 nightly and use Athena for queries.

---

## Why SNS (vs. Email / Slack / Webhook)?

### Direct Email Approach
**Cons:**
- Tightly couples the system to your email provider
- Hard to change notification method later
- No audit trail of who subscribed to alerts

### SNS (Decoupled)
**Pros:**
- System publishes to one place (SNS topic)
- Operator subscribes independently (email, Slack, Lambda webhook, etc.)
- Easy to add/remove subscribers without changing Lambda code
- Built-in retry logic and delivery guarantees

**Decision:** SNS for decoupling. Operator can subscribe email/Slack/webhook 
without touching this codebase.

---

## Why No Inline Policy Diffing?

**Option 1: Full diff of inline policies**
- Would capture exact changes (which permissions added)
- Requires storing policy history
- Doubles storage and comparison complexity

**Option 2: Count inline policies (current approach)**
- Detects "new stuff was added" without knowing what
- Simple: compare `len(today_inline) > len(yesterday_inline)`
- Trade-off: Might alert if inline policy is renamed (benign)

**Decision:** Count approach. Inline policy diffing adds complexity without 
proportional security benefit. If an attacker adds *any* inline policy, 
that's suspicious enough to investigate.

---

## Why Trust Policy Changes Trigger the Highest Risk (+5)?

**Severity ranking:**
1. Managed policy (+3): Discoverable by anyone with IAM console access
2. Inline policy (+4): Requires API knowledge; often invisible in console
3. Trust policy (+5): **Persistence mechanism** — grants another principal the right to assume the role

**Rationale for +5:**
- Trust policy change is the **most dangerous** escalation path
- Attacker can add themselves as a trusted principal
- Enables backdoor re-entry (even if principal is later compromised)
- Hardest to detect manually (requires cross-referencing role ARNs)

**Example:**
```json
// Original trust policy
{
  "Principal": {"Service": "lambda.amazonaws.com"},
  "Action": "sts:AssumeRole"
}

// Attacker's modified trust policy
{
  "Principal": {
    "Service": "lambda.amazonaws.com",
    "AWS": "arn:aws:iam::ATTACKER-ACCOUNT:root"  // <-- backdoor
  },
  "Action": "sts:AssumeRole"
}
```

The attacker can now assume this role from their own AWS account, even 
if the original compromise is remediated.

---

## Why Only +3 for Managed Policies?

Managed policies are **less dangerous** than inline policies because:
1. **Discoverability**: Listed in AWS console under "Permissions"
2. **Auditability**: CloudTrail logs the exact policy ARN
3. **Reversibility**: Easy to detach and audit

But they're still critical. A single `AdministratorAccess` attachment 
is an instant game-over for the account.

Score of +3 means: "Alert if 2+ managed policies added" (3+3 >= 7).

---

## Why EventBridge, Not Lambda@Edge or Step Functions?

### Lambda@Edge
- For CloudFront distribution filtering
- Not suitable for scheduled tasks

### Step Functions
- Overkill for simple sequential execution
- Adds $0.000025 per state transition
- Adds operational complexity (state machines to debug)

### EventBridge Rules
- Purpose-built for scheduled tasks
- Declarative (CRON/rate expressions)
- Zero cost within free tier
- Simple to understand and test

**Decision:** EventBridge for scheduling simplicity.

---

## Why UTC Time, Not Account Timezone?

**Account Timezone Approach:**
- "7 PM local time" makes sense operationally
- But requires timezone configuration per account

**UTC Approach (current):**
- Consistent across all regions
- Easier for multi-region/multi-account rollout
- Standard practice in cloud ops

**Trade-off:** You see snapshot times in UTC in logs. 
If running in us-west-2, 1:00 AM UTC = 5 PM previous day PST.

**Mitigation:** Document the offset in runbooks.

---

## Why No Auto-Remediation?

**Tempting to add:**
```python
if risk_score > 10:
    iam.detach_role_policy(role_name, policy_arn)
```

**Reasons we don't:**
1. **False positives are catastrophic.** Detaching a policy breaks production.
2. **Requires human judgment.** Is this drift malicious or a DevOps engineer's legitimate change?
3. **Liability.** Who's responsible if auto-remediation breaks the app?
4. **Auditability.** Humans can approve; systems can't.

**Better approach:** SNS alert → on-call engineer → manual remediation + investigation.

---

## Why Not Monitor Cross-Account Roles?

**Scope limitation:** This system monitors roles **within one AWS account**.

If you have:
- Account A: Compromised Lambda role
- Account B: Cross-account role that A can assume

This system monitors Account A only. Account B's role changes are 
invisible (unless you deploy the same system in Account B).

**Why:** Simplicity. Each account operates independently.

**For multi-account:** Either:
1. Deploy this system to each account
2. Use AWS Config Aggregator for centralized compliance (different tool)
3. Use EventBridge cross-account rules to forward events to central account

---

## Future Considerations

### If You Add Real-Time Detection
- Layer CloudTrail + EventBridge on top
- Trigger lambda on `AttachUserPolicy`, `PutUserPolicy`, `UpdateAssumeRolePolicy` events
- Alert within seconds instead of hours
- Accept higher false positive rate

### If You Add Multi-Account
- Deploy Lambda to each account
- Forward high-risk alerts to central SNS topic
- Use EventBridge cross-account rules for aggregation

### If You Add Remediation
- Implement approval workflow (Slack bot, approval Lambda)
- Add dry-run mode (preview changes before executing)
- Log all remediation actions to S3 for audit trail

---

## Summary

This system prioritizes:
1. **Simplicity** (easy to understand and debug)
2. **Forensic soundness** (immutable audit trail)
3. **Cost** (free-tier only)
4. **Low false positives** (drift = real signal)

Over:
- Real-time detection
- Auto-remediation
- Pretty visualizations
- Cross-account coverage
