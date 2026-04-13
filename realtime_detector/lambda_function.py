import json
import boto3

sns = boto3.client("sns", region_name="us-east-1")

TOPIC_ARN = "arn:aws:sns:us-east-1:466787509377:IdentityDriftAlerts"


def lambda_handler(event, context):
    try:
        print("START FUNCTION")
        print("===== EVENT RECEIVED =====")
        print(str(event))

        detail = event.get("detail", {})

        if not isinstance(detail, dict):
            print("Invalid detail format")
            return {"status": "invalid_event"}

        event_name = detail.get("eventName")
        if not event_name:
            print("No eventName found")
            return {"status": "ignored"}

        print(f"Event Name: {event_name}")

        if "Policy" not in event_name:
            print("Ignored: Not a policy event")
            return {"status": "ignored"}

        user_identity = detail.get("userIdentity") or {}
        user_name = user_identity.get("userName") or user_identity.get("arn", "UNKNOWN")

        request_params = detail.get("requestParameters") or {}
        if not isinstance(request_params, dict):
            request_params = {}

        target = (
            request_params.get("roleName")
            or request_params.get("userName")
            or request_params.get("groupName")
            or "UNKNOWN"
        )

        policy_arn = request_params.get("policyArn")
        source_ip = detail.get("sourceIPAddress", "UNKNOWN")

        if "Attach" in event_name or "Put" in event_name:
            severity = "HIGH"
        elif "Detach" in event_name or "Delete" in event_name:
            severity = "MEDIUM"
        else:
            severity = "LOW"

        message = f"""
IAM Policy Change Detected

Severity: {severity}
Event: {event_name}
Target: {target}
Policy: {policy_arn}
Actor: {user_name}
Source IP: {source_ip}
"""

        print("ABOUT TO PUBLISH")
        print("TOPIC ARN:", TOPIC_ARN)

        # ✅ CORRECTLY INSIDE FUNCTION
        response = sns.publish(
            TopicArn=TOPIC_ARN,
            Subject=f"IAM Alert [{severity}]",
            Message=message
        )

        print("SNS SUCCESS:", response)

        return {
            "status": "success",
            "event": event_name
        }

    except Exception as e:
        print("ERROR:", str(e))
        raise e