# Validation Guide

## Testing the System with Controlled Drift

This guide walks you through validating that Identity Drift Detection 
works end-to-end.

**Prerequisites:**
- AWS CLI configured with credentials
- Admin or IAM full access to create test roles and policies
- All Lambdas deployed and EventBridge rules active

---

## Test 1: Baseline Snapshot & DynamoDB Scan

### Objective
Verify that:
1. Snapshots are created in S3
2. DynamoDB table is initialized
3. Analyzer finds no drift (empty baseline)

### Steps

**1a. Check DynamoDB baseline**
```bash
aws dynamodb scan --table-name IdentityRiskState \
  --region us-east-1
```

**Expected output:**
```json
{
  "Items": [],
  "Count": 0,
  "ScannedCount": 0
}
```

If not empty, clear it (optional):
```bash
aws dynamodb scan --table-name IdentityRiskState --region us-east-1 \
  --query 'Items[].RoleName' --output text | \
  xargs -I {} aws dynamodb delete-item --table-name IdentityRiskState \
    --key '{"RoleName":{"S":"{}"}}' --region us-east-1
```

**1b. Trigger snapshot collector manually**
```bash
aws lambda invoke \
  --function-name IAMSnapshotCollector \
  --cli-binary-format raw-in-base64-out \
  --payload '{}' \
  response1.json \
  --region us-east-1
```

**Expected output:**
```json
{
  "StatusCode": 200,
  "ExecutedVersion": "$LATEST"
}
```

**1c. Verify snapshot exists in S3**
```bash
aws s3 ls s3://iam-identity-drift-state/snapshots/ --region us-east-1
```

**Expected output:**
```
2026-01-26 13:45:00      56464 2026-01-26.json
```

**1d. Preview snapshot content (first 50 lines)**
```bash
aws s3 cp s3://iam-identity-drift-state/snapshots/2026-01-26.json - \
  --region us-east-1 | head -50
```

Should see JSON array of roles.

**1e. Run analyzer (comparing same day to same day)**
```bash
aws lambda invoke \
  --function-name IAMDriftAnalyzer \
  --cli-binary-format raw-in-base64-out \
  --payload '{"yesterday":"snapshots/2026-01-26.json","today":"snapshots/2026-01-26.json"}' \
  response2.json \
  --region us-east-1
```

**1f. Check DynamoDB (should still be empty)**
```bash
aws dynamodb scan --table-name IdentityRiskState --region us-east-1
```

**Expected output:** No items (because no drift when comparing same day).

---

## Test 2: Create Drift & Detect It

### Objective
Prove the system detects when a managed policy is attached to a role.

### Steps

**2a. Create a test role**
```bash
cat > /tmp/trust-policy.json << 'EOF'
{
  "Version": "2012-10-17",
  "Statement": [
    {
      "Effect": "Allow",
      "Principal": {"Service": "lambda.amazonaws.com"},
      "Action": "sts:AssumeRole"
    }
  ]
}
EOF

aws iam create-role \
  --role-name test-drift-detector \
  --assume-role-policy-document file:///tmp/trust-policy.json \
  --region us-east-1
```

**2b. Take first snapshot (baseline with test role)**
```bash
aws lambda invoke \
  --function-name IAMSnapshotCollector \
  --cli-binary-format raw-in-base64-out \
  --payload '{}' \
  response3.json \
  --region us-east-1
```

Note the snapshot date. This is "day 1".

**2c. Attach a managed policy to the test role**
```bash
aws iam attach-role-policy \
  --role-name test-drift-detector \
  --policy-arn arn:aws:iam::aws:policy/ReadOnlyAccess \
  --region us-east-1
```

**Expected:** Command succeeds with no output.

**2d. Take second snapshot (with drift)**
```bash
aws lambda invoke \
  --function-name IAMSnapshotCollector \
  --cli-binary-format raw-in-base64-out \
  --payload '{}' \
  response4.json \
  --region us-east-1
```

Note the snapshot date. This is "day 2".

**2e. Run the analyzer comparing day 1 → day 2**
```bash
aws lambda invoke \
  --function-name IAMDriftAnalyzer \
  --cli-binary-format raw-in-base64-out \
  --payload '{"yesterday":"snapshots/2026-01-26.json","today":"snapshots/2026-01-27.json"}' \
  response5.json \
  --region us-east-1
```

(Replace dates with your actual snapshot dates.)

**2f. Scan DynamoDB for the test role**
```bash
aws dynamodb scan \
  --table-name IdentityRiskState \
  --filter-expression "RoleName = :name" \
  --expression-attribute-values '{":name":{"S":"test-drift-detector"}}' \
  --region us-east-1
```

**Expected output:**
```json
{
  "Items": [
    {
      "RoleName": {"S": "test-drift-detector"},
      "RiskScore": {"N": "3"},
      "Reasons": {"L": [{"S": "Added 1 managed policy(ies)"}]}
    }
  ],
  "Count": 1,
  "ScannedCount": 1
}
```

✅ **Test passed.** System detected the managed policy addition.

---

## Test 3: Exceed Alert Threshold (SNS)

### Objective
Prove the system sends SNS alerts when RiskScore >= 7.

### Steps

**3a. Subscribe to SNS topic**

Get the topic ARN:
```bash
aws sns list-topics --region us-east-1 | grep IdentityDriftAlerts
```

Expected output (partial):
```
"TopicArn": "arn:aws:sns:us-east-1:466787509377:IdentityDriftAlerts"
```

Subscribe your email:
```bash
aws sns subscribe \
  --topic-arn arn:aws:sns:us-east-1:466787509377:IdentityDriftAlerts \
  --protocol email \
  --notification-endpoint your-email@example.com \
  --region us-east-1
```

**Check your email** for AWS SNS confirmation and click "Confirm subscription".

**3b. Attach a second managed policy (to breach RiskScore >= 7)**
```bash
aws iam attach-role-policy \
  --role-name test-drift-detector \
  --policy-arn arn:aws:iam::aws:policy/PowerUserAccess \
  --region us-east-1
```

**3c. Take another snapshot**
```bash
aws lambda invoke \
  --function-name IAMSnapshotCollector \
  --cli-binary-format raw-in-base64-out \
  --payload '{}' \
  response6.json \
  --region us-east-1
```

This is "day 3".

**3d. Run analyzer (day 2 → day 3)**
```bash
aws lambda invoke \
  --function-name IAMDriftAnalyzer \
  --cli-binary-format raw-in-base64-out \
  --payload '{"yesterday":"snapshots/2026-01-27.json","today":"snapshots/2026-01-28.json"}' \
  response7.json \
  --region us-east-1
```

**3e. Check your email**

You should receive an SNS notification with:
```
Subject: IAM Drift Risk for test-drift-detector

Message:
{
  "role": "test-drift-detector",
  "risk_score": 6,
  "reasons": ["Added 1 managed policy(ies)"]
}
```

(Risk score is 6, not 8, because only 1 new policy was added between day 2 → day 3.)

**To reach 8:**
```bash
aws iam attach-role-policy \
  --role-name test-drift-detector \
  --policy-arn arn:aws:iam::aws:policy/IAMFullAccess \
  --region us-east-1
```

Then repeat snapshots to get 2+ attached policies in one day.

✅ **Test passed.** SNS alerts work.

---

## Test 4: Inline Policy Detection

### Objective
Prove the system detects inline policy additions (+4 risk).

### Steps

**4a. Add an inline policy to the test role**
```bash
cat > /tmp/inline-policy.json << 'EOF'
{
  "Version": "2012-10-17",
  "Statement": [
    {
      "Effect": "Allow",
      "Action": "ec2:*",
      "Resource": "*"
    }
  ]
}
EOF

aws iam put-role-policy \
  --role-name test-drift-detector \
  --policy-name test-inline-policy \
  --policy-document file:///tmp/inline-policy.json \
  --region us-east-1
```

**4b. Take snapshot**
```bash
aws lambda invoke \
  --function-name IAMSnapshotCollector \
  --cli-binary-format raw-in-base64-out \
  --payload '{}' \
  response8.json \
  --region us-east-1
```

**4c. Run analyzer**
```bash
aws lambda invoke \
  --function-name IAMDriftAnalyzer \
  --cli-binary-format raw-in-base64-out \
  --payload '{"yesterday":"snapshots/2026-01-28.json","today":"snapshots/2026-01-29.json"}' \
  response9.json \
  --region us-east-1
```

**4d. Check DynamoDB**
```bash
aws dynamodb scan \
  --table-name IdentityRiskState \
  --filter-expression "RoleName = :name" \
  --expression-attribute-values '{":name":{"S":"test-drift-detector"}}' \
  --region us-east-1
```

**Expected output:**
```json
{
  "RiskScore": {"N": "4"},
  "Reasons": {"L": [{"S": "Added 1 inline policy(ies)"}]}
}
```

✅ **Test passed.** System detects inline policies.

---

## Test 5: Trust Policy Modification

### Objective
Prove the system detects trust policy changes (+5 risk).

### Steps

**5a. Modify trust policy (add a backdoor principal)**
```bash
cat > /tmp/modified-trust-policy.json << 'EOF'
{
  "Version": "2012-10-17",
  "Statement": [
    {
      "Effect": "Allow",
      "Principal": {"Service": "lambda.amazonaws.com"},
      "Action": "sts:AssumeRole"
    },
    {
      "Effect": "Allow",
      "Principal": {"AWS": "arn:aws:iam::123456789012:root"},
      "Action": "sts:AssumeRole"
    }
  ]
}
EOF

aws iam update-assume-role-policy-document \
  --role-name test-drift-detector \
  --policy-document file:///tmp/modified-trust-policy.json \
  --region us-east-1
```

**5b. Take snapshot**
```bash
aws lambda invoke \
  --function-name IAMSnapshotCollector \
  --cli-binary-format raw-in-base64-out \
  --payload '{}' \
  response10.json \
  --region us-east-1
```

**5c. Run analyzer**
```bash
aws lambda invoke \
  --function-name IAMDriftAnalyzer \
  --cli-binary-format raw-in-base64-out \
  --payload '{"yesterday":"snapshots/2026-01-29.json","today":"snapshots/2026-01-30.json"}' \
  response11.json \
  --region us-east-1
```

**5d. Check DynamoDB**
```bash
aws dynamodb scan \
  --table-name IdentityRiskState \
  --filter-expression "RoleName = :name" \
  --expression-attribute-values '{":name":{"S":"test-drift-detector"}}' \
  --region us-east-1
```

**Expected output:**
```json
{
  "RiskScore": {"N": "5"},
  "Reasons": {"L": [{"S": "Trust policy changed"}]}
}
```

✅ **Test passed.** System detects trust policy mutations.

---

## Test 6: Cleanup

### Objective
Remove test artifacts.

### Steps

**6a. Detach all policies**
```bash
aws iam detach-role-policy \
  --role-name test-drift-detector \
  --policy-arn arn:aws:iam::aws:policy/ReadOnlyAccess \
  --region us-east-1

aws iam detach-role-policy \
  --role-name test-drift-detector \
  --policy-arn arn:aws:iam::aws:policy/PowerUserAccess \
  --region us-east-1

aws iam detach-role-policy \
  --role-name test-drift-detector \
  --policy-arn arn:aws:iam::aws:policy/IAMFullAccess \
  --region us-east-1
```

**6b. Delete inline policy**
```bash
aws iam delete-role-policy \
  --role-name test-drift-detector \
  --policy-name test-inline-policy \
  --region us-east-1
```

**6c. Delete role**
```bash
aws iam delete-role \
  --role-name test-drift-detector \
  --region us-east-1
```

**6d. Clear DynamoDB test entries**
```bash
aws dynamodb delete-item \
  --table-name IdentityRiskState \
  --key '{"RoleName":{"S":"test-drift-detector"}}' \
  --region us-east-1
```

**6e. Unsubscribe from SNS (optional)**
```bash
# Find subscription ARN
aws sns list-subscriptions-by-topic \
  --topic-arn arn:aws:sns:us-east-1:466787509377:IdentityDriftAlerts \
  --region us-east-1

# Unsubscribe
aws sns unsubscribe \
  --subscription-arn <SubscriptionArn> \
  --region us-east-1
```

---

## Continuous Validation

### Daily Checks

Every morning at 1:30 AM UTC (after system runs):

```bash
# Check for unexpected drift
aws dynamodb scan --table-name IdentityRiskState --region us-east-1

# If results are empty: system is healthy (no drift detected)
# If results have entries: investigate the role and drift reason
```

### Monthly Checks

Once per month, repeat **Tests 1-5** to verify system still works.

### Quarterly Checks

Run a **full security audit** comparing your IAM configuration 
to your security baselines.

---

## Troubleshooting

### Lambda Returns Error Status

**Symptom:** Lambda invoke returns `FunctionError: Unhandled`

**Diagnosis:**
```bash
aws logs tail /aws/lambda/IAMDriftAnalyzer --follow --region us-east-1
```

**Common causes:**
- Snapshot doesn't exist (check S3)
- DynamoDB table doesn't exist (check table name)
- Lambda role lacks permissions (review inline policies)

### SNS Alert Not Received

**Symptom:** RiskScore > 7 but no email

**Diagnosis:**
1. Check SNS subscription status
   ```bash
   aws sns list-subscriptions --region us-east-1
   ```
   
2. Look for "PendingConfirmation" status
   - If pending: check your email and confirm subscription
   
3. Check SNS topic access
   - Lambda role must have `sns:Publish` permission

### DynamoDB Entry Doesn't Appear

**Symptom:** Analyzer runs (200 status) but no DynamoDB entry

**Diagnosis:**
1. Check if drift was detected (RiskScore > 0)
   - If RiskScore = 0, no entry created (this is correct)

2. Check Lambda logs for errors
   ```bash
   aws logs tail /aws/lambda/IAMDriftAnalyzer --region us-east-1
   ```

3. Verify DynamoDB permissions
   ```bash
   aws iam get-role-policy --role-name DriftAnalyzerRole --policy-name DriftAnalyzerDynamoDBPolicy --region us-east-1
   ```

---

## Success Criteria

System is **working correctly** if:

- [ ] ✅ Snapshots are created daily in S3 (snapshots/ prefix)
- [ ] ✅ Analyzer runs daily and compares snapshots
- [ ] ✅ DynamoDB records drift with RiskScore > 0
- [ ] ✅ SNS alerts send when RiskScore >= 7
- [ ] ✅ All alerts include role name, score, and reasons
- [ ] ✅ Manual test detects managed policy, inline policy, and trust policy drift

If all checks pass, **Identity Drift Detection is production-ready.**
