# Identity Drift Detection for AWS

A production-grade cloud security system that detects **post-compromise IAM privilege escalation** using both:

* **Time-based forensic analysis (batch)**
* **Real-time event-driven detection**

This system focuses on **how identities evolve over time**, not just how they appear at a single moment.

---

## 🚨 Why This Exists

Most AWS security tools detect **static misconfigurations**, such as:

* Overly permissive roles
* Public trust relationships
* Unused identities

They do **not** detect how attackers actually behave after compromise.

### Real attacker behavior:

* Gradual privilege escalation
* Silent policy attachments
* Trust policy manipulation for persistence

This project detects that behavior.

---

## 🧠 System Overview

This system combines **two complementary detection models**:

### 1. Batch Drift Detection (Forensic)

* Daily IAM snapshots
* Detects changes over time
* High-confidence, low-noise alerts

### 2. Real-Time Detection (Immediate)

* Event-driven via CloudTrail
* Detects critical IAM changes instantly
* Reduces detection latency to seconds

---

## 🏗️ Architecture

### Batch Detection Flow

EventBridge (01:00 UTC)
↓
IAMSnapshotCollector (Lambda)
↓
S3 (Versioned Snapshots)
↓
EventBridge (01:15 UTC)
↓
IAMDriftAnalyzer (Lambda)
↓
DynamoDB (Risk State)
↓
SNS Alerts

---

### Real-Time Detection Flow

CloudTrail (IAM API Calls)
↓
EventBridge (IAMRealtimeRule)
↓
IAMRealtimeDetector (Lambda)
↓
SNS Alerts

---

## 🔍 Detection Logic

### High-Risk IAM Events (Real-Time)

* AttachRolePolicy → privilege escalation
* PutRolePolicy → custom permission injection
* UpdateAssumeRolePolicy → persistence mechanism

---

### Drift Detection (Batch)

| Change Type           | Score |
| --------------------- | ----- |
| Managed policy added  | +3    |
| Inline policy added   | +4    |
| Trust policy modified | +5    |

---

### Alert Threshold

* **Risk Score ≥ 7 → Alert (SNS)**
* **Risk Score > 0 → Stored in DynamoDB**

---

## ⚖️ Detection Strategy

| Approach  | Strength            |
| --------- | ------------------- |
| Batch     | Accurate, low noise |
| Real-time | Fast, reactive      |

👉 Together they provide:

```text
Immediate detection + historical analysis
```

---

## 🧪 Example Attack Timeline

T+0 min  → Attacker gains credentials
T+5 min  → Attaches managed policy
T+7 min  → Adds inline policy
T+10 min → Modifies trust policy

### Detection:

* **Real-time system** → alerts within seconds
* **Batch system** → confirms drift and risk scoring

---

## 🔔 Alerting

Alerts are sent via SNS:

Example:

```json
{
  "role": "example-role",
  "event": "AttachRolePolicy",
  "risk_score": 8
}
```

---

## 💰 Cost

| Service     | Monthly Cost |
| ----------- | ------------ |
| Lambda      | $0           |
| S3          | $0           |
| DynamoDB    | $0           |
| EventBridge | $0           |
| SNS         | $0           |

👉 Entire system runs in **AWS Free Tier**

---

## ⚠️ Limitations

* No UI/dashboard (by design)
* No auto-remediation
* Single-account scope
* Real-time detection limited to high-risk actions

---

## 📁 Project Structure

```text
identity-drift/
│
├── snapshot_collector/
├── drift_analyzer/
├── realtime_detector/
│
├── docs/
├── README.md
```

---

## 📘 Documentation

* `docs/THREAT_MODEL.md` → attack scenarios
* `docs/VALIDATION_GUIDE.md` → testing steps
* `docs/COST_ANALYSIS.md` → scaling considerations
* `DESIGN_DECISIONS.md` → architecture tradeoffs

---

## 🧪 How to Test

### Real-Time Detection

1. Go to IAM → Roles
2. Attach a policy to any role

Expected:

* Lambda invoked
* SNS alert received within seconds

---

### Batch Detection

1. Introduce IAM changes
2. Wait for scheduled run

Expected:

* Drift detected
* Stored in DynamoDB
* Alert if risk ≥ 7

---

## 🎯 Use Cases

* Detect post-compromise IAM activity
* Monitor privilege escalation
* Add detection layer to AWS accounts
* Support incident response workflows

---

## 🚀 Future Improvements

* Multi-account support
* Terraform-based deployment
* SIEM integration (Splunk / ELK)
* Risk scoring tuning
* Lightweight dashboard

---

## 🧠 Key Takeaway

This system is not about misconfigurations.

It is about detecting:

```text
How attackers evolve access after compromise
```

---

## 👤 Author

Built as a cloud security detection engineering project focused on:

* IAM threat detection
* Event-driven architecture
* Practical AWS security design
