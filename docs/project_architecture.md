# Identity Drift Detection System

## Lambda Functions
1. IAMSnapshotCollector
2. IAMDriftAnalyzer
3. IAMRealtimeDetector

## EventBridge Rules
1. IAMDriftAnalyzerDaily (scheduled)
2. IAMRealtimeRule (CloudTrail → IAM events)

## SNS
- Topic: IdentityDriftAlerts
- Subscription: your email

## CloudTrail
- Trail: IdentityDriftTrail
- Multi-region: Yes
- Management events: Enabled

## S3
- Bucket: iam-identity-drift-state

## DynamoDB
- Table: IdentityRiskState

## IAM Roles
- SnapshotCollectorRole
- DriftAnalyzerRole
- RealtimeDetectorRole