## IAMRealtimeRule
Event pattern:
{
  "source": ["aws.iam"],
  "detail-type": ["AWS API Call via CloudTrail"],
  "detail": {
    "eventSource": ["iam.amazonaws.com"]
  }
}

Target:
- IAMRealtimeDetector