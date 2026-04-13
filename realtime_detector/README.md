# Real-Time IAM Drift Detection (Event-Driven)

This module extends the Identity Drift Detection system by providing **near real-time detection of high-risk IAM changes**, reducing detection latency from hours to seconds.

---

## Purpose

While the core system performs **time-based drift analysis (daily snapshots)**, this module detects **critical IAM mutations immediately** using AWS event-driven architecture.

It is designed to catch:

* Privilege escalation attempts
* Persistence mechanisms
* Unauthorized IAM modifications

---

## Architecture

CloudTrail (IAM API Calls)
↓
EventBridge (IAMRealtimeRule)
↓
Lambda: IAMRealtimeDetector
↓
SNS: IdentityDriftAlerts

---

## Trigger Mechanism

This Lambda is triggered by:

* AWS API calls via CloudTrail
* Filtered specifically for IAM events

### Event Pattern

```json
{
  "source": ["aws.iam"],
  "detail-type": ["AWS API Call via CloudTrail"],
  "detail": {
    "eventSource": ["iam.amazonaws.com"]
  }
}
```

---

## Detection Logic

The system focuses only on **high-risk IAM changes**:

* AttachRolePolicy
* PutRolePolicy
* UpdateAssumeRolePolicy

### Why these events?

| Event                  | Risk                        |
| ---------------------- | --------------------------- |
| AttachRolePolicy       | Privilege escalation        |
| PutRolePolicy          | Custom permission injection |
| UpdateAssumeRolePolicy | Persistence / trust abuse   |

---

## Alerting

When a high-risk event is detected:

* SNS notification is sent immediately
* Includes:

  * Event name
  * Affected role
  * Context for investigation

### Example Alert

```
High-Risk IAM Change Detected

Event: AttachRolePolicy
Role: example-role
```

---

## Key Differences from Batch System

| Feature         | Batch (Drift Analyzer) | Real-Time Detector    |
| --------------- | ---------------------- | --------------------- |
| Detection speed | 1–24 hours             | Seconds               |
| Method          | Snapshot comparison    | Event-driven          |
| Noise level     | Low                    | Medium                |
| Coverage        | All drift              | Critical actions only |

---

## Limitations

* Does not track historical drift trends
* May generate noise in highly dynamic environments
* Depends on CloudTrail delivery latency
* No correlation across multiple events

---

## When to Use

Use this module when:

* You need immediate detection of IAM changes
* You want defense-in-depth alongside batch analysis
* You are monitoring high-value AWS environments

---

## When NOT to Use

* Environments with frequent automated IAM updates
* Systems without proper IAM change governance
* Use cases requiring full drift analysis (use batch system instead)

---

## Testing

To trigger a real-time alert:

1. Navigate to IAM → Roles
2. Select a role
3. Attach or detach a managed policy

Expected result:

* Lambda invocation
* SNS alert delivered within seconds

---

## Summary

This module complements the core system by adding:

* Immediate detection
* Event-driven architecture
* High-risk IAM monitoring

Together, both systems provide:

* **Real-time detection (seconds)**
* **Forensic drift analysis (hours)**
