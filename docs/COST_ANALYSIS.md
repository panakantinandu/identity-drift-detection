# Cost Analysis

## Current Monthly Spend (AWS Free Tier)

| Service | Limit | Usage | Cost |
|---------|-------|-------|------|
| Lambda | 1,000,000 invocations/month | ~60 invocations | $0.00 |
| S3 | 5 GB storage | ~10 MB (30 snapshots × 350 KB) | $0.00 |
| DynamoDB | 25 write units/month | ~30 writes | $0.00 |
| EventBridge | Varies by region | 60 rule triggers | $0.00 |
| SNS | 1,000 notifications/month | ~3 notifications | $0.00 |
| **Total Monthly** | — | — | **$0.00** |

### Assumptions
- 30 IAM roles per snapshot (~350 KB each)
- Snapshots run daily (30/month)
- DynamoDB write per drift-detected role (~1 per day)
- SNS alerts only when RiskScore >= 7 (rare, ~3/month)

---

## Scaling Costs (If You Exceed Free Tier)

### Scenario 1: 100 Roles (Medium Account)

| Service | Monthly Usage | Unit Price | Monthly Cost |
|---------|---------------|------------|--------------|
| Lambda | 60 invocations | $0.20 per 1M | < $0.01 |
| S3 | 30 MB storage | $0.023 per GB | < $0.01 |
| DynamoDB | 30 writes | $1.25 per 1M WU | < $0.01 |
| EventBridge | 60 triggers | $0.10 per 1M invocations | < $0.01 |
| SNS | 10 notifications | $0.50 per 1M | < $0.01 |
| **Total** | — | — | **< $0.10** |

### Scenario 2: 1000 Roles (Large Enterprise Account)

| Service | Monthly Usage | Unit Price | Monthly Cost |
|---------|---------------|------------|--------------|
| Lambda | 60 invocations | $0.20 per 1M | < $0.01 |
| S3 | 300 MB storage | $0.023 per GB | ~$0.01 |
| DynamoDB | 300 writes | $1.25 per 1M WU | < $0.01 |
| EventBridge | 60 triggers | $0.10 per 1M invocations | < $0.01 |
| SNS | 50 notifications | $0.50 per 1M | < $0.01 |
| **Total** | — | — | **< $0.10** |

---

## Cost Drivers

### What Costs Nothing:
1. **EventBridge rule triggering** (~60/month)
   - EventBridge is included in AWS free tier
   
2. **Lambda invocations** (~60/month)
   - 1M invocations/month free
   
3. **S3 storage** (~10 MB)
   - 5 GB free tier
   
4. **DynamoDB writes** (~30-300/month)
   - 25 write units/month free
   - Beyond that: $1.25 per million WU

5. **SNS notifications** (~3-50/month)
   - 1000 notifications/month free

### What Could Cost Money:
1. **S3 storage beyond 5 GB**
   - Unlikely unless you run snapshots every hour
   
2. **DynamoDB beyond 25 WU/month**
   - Happens if you have >25 drift-detected roles per month
   - Each drift entry = 1 write unit
   - Manageable even at scale

3. **Lambda execution time beyond 400,000 GB-seconds**
   - Each snapshot takes ~1-5 seconds per 100 roles
   - Entire system uses <1 GB-second/month
   - Not a concern

---

## Comparison to Alternatives

| Solution | Monthly Cost | Latency | Coverage |
|----------|--------------|---------|----------|
| **This system** | $0 | 24 hours | Drift only |
| AWS Config rules | $0.003 per config item × 100 items | 6 hours | Static compliance |
| CloudTrail + Lambda | $2 (CT) + logs | Seconds | All IAM events |
| AWS Security Hub | $0.10 per finding | Varies | Comprehensive |
| GuardDuty | $2-3 per account | Real-time | ML-based threats |
| Third-party SIEM | $100+ | Varies | Requires integration |

**Key insight:** This system is **free**. It's not a replacement for 
Config or Security Hub, but it's a fantastic complement.

---

## Break-Even Analysis

**Question:** At what scale does this system become expensive?

**Answer:** It doesn't.

- At 10,000 roles: still <$1/month
- At 100,000 roles: still <$1/month (S3 storage dominates)
- Beyond that: S3 storage = 100,000 × 350 KB × 365 days ÷ 1 GB = 12.7 TB/year

S3 pricing at 12.7 TB/year:
```
12.7 TB × 12 months × $0.023 per GB
= 12,700 GB × 12 × $0.023
= ~$3,500/year
```

At that scale, you'd want to:
- Compress snapshots (gzip → ~50 KB each)
- Implement retention policy (delete snapshots >90 days old)
- Or: Use a custom solution with cheaper storage

**Realistic upper bound:** < $10/month even for massive accounts.

---

## Cost Optimization Tips

### If DynamoDB Costs are High (>$1/month)

**Symptom:** Thousands of drift-detected entries per month

**Causes:**
1. Too many low-risk alerts (RiskScore = 3)
2. Legitimate permission changes happening daily

**Solutions:**
1. **Increase alert threshold:** Change SNS threshold from 7 to 10
   - Only alert on high-confidence drift
   
2. **Implement role filtering:** Only monitor critical roles
   ```python
   if role_name not in CRITICAL_ROLES:
       continue  # Skip this role
   ```
   
3. **Archive old entries:** Move DynamoDB entries to S3 quarterly
   ```bash
   aws dynamodb scan --table-name IdentityRiskState | \
     aws s3 cp - s3://drift-archive/2026-Q1.json
   aws dynamodb delete-item --table-name IdentityRiskState ...
   ```

### If S3 Storage Costs are High (>$0.50/month)

**Symptom:** Hundreds of GB of snapshots in S3

**Causes:**
1. Running snapshots more frequently than daily
2. Not deleting old snapshots

**Solutions:**
1. **Enable S3 Lifecycle Policy:** Auto-delete snapshots >90 days old
   ```json
   {
     "Rules": [
       {
         "Filter": {"Prefix": "snapshots/"},
         "Expiration": {"Days": 90}
       }
     ]
   }
   ```
   
2. **Compress snapshots:** Gzip before storing
   ```python
   import gzip
   compressed = gzip.compress(json.dumps(snapshot_data))
   s3.put_object(Bucket=bucket, Key=f"{date}.json.gz", Body=compressed)
   ```

### If Lambda Costs are High (>$0.10/month)

**Very unlikely.** Snapshots execute in <5 seconds each.

If this happens:
1. Increase Lambda memory (reduces execution time, changes cost calculation)
2. Optimize IAM API calls (batch operations, caching)

---

## Long-Term Economics

### 3-Year Cost Projection (100 roles)

| Year | Compute | Storage | Total | Cumulative |
|------|---------|---------|-------|-----------|
| Year 1 | $0.00 | $0.12 | **$0.12** | $0.12 |
| Year 2 | $0.00 | $0.12 | **$0.12** | $0.24 |
| Year 3 | $0.00 | $0.12 | **$0.12** | $0.36 |

**Conclusion:** This system costs **effectively nothing** for 3 years.

Even if you implemented alerts + escalations:
- Slack bot to send alerts: free (Slack API)
- PagerDuty integration: ~$15/month (not this system's cost)

---

## Budget Planning

### For Finance/Procurement

**Recommendation to include in cloud budget:**

```
Identity Drift Detection System
- CloudWatch Logs: $0.00 (included in Lambda)
- Lambda: $0.00 (free tier)
- S3: $0.00-0.12/month
- DynamoDB: $0.00-0.01/month
- SNS: $0.00/month
- EventBridge: $0.00 (free tier)
- Total: $0.00-0.15/month

Annual cost: < $2
Replacement cost (manual security engineer): $50-100/hour
ROI: Immediate
```

---

## Conclusion

This system is **free-tier safe** and will likely remain **free** even at 
enterprise scale. Storage is the only potential cost, and it's negligible.

Use this budget to invest in complementary tools:
- CloudTrail (already in free tier; ensure it's enabled)
- AWS Config (free tier for basic rules)
- Security Hub (consider for large organizations)
