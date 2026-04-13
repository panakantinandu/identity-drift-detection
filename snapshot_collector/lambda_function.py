import boto3
import json
import datetime

iam = boto3.client("iam")
s3 = boto3.client("s3")

BUCKET = "iam-identity-drift-state"

def lambda_handler(event, context):
    roles = iam.list_roles()["Roles"]
    snapshot = []

    for role in roles:
        role_name = role["RoleName"]

        attached_policies = iam.list_attached_role_policies(
            RoleName=role_name
        )["AttachedPolicies"]

        inline_policy_names = iam.list_role_policies(
            RoleName=role_name
        )["PolicyNames"]

        inline_policies = {}
        for policy_name in inline_policy_names:
            inline_policies[policy_name] = iam.get_role_policy(
                RoleName=role_name,
                PolicyName=policy_name
            )["PolicyDocument"]

        snapshot.append({
            "role_name": role_name,
            "trust_policy": role["AssumeRolePolicyDocument"],
            "attached_policies": attached_policies,
            "inline_policies": inline_policies
        })

    key = f"snapshots/{datetime.date.today().isoformat()}.json"
    
    s3.put_object(
        Bucket=BUCKET,
        Key=key,
        Body=json.dumps(snapshot, default=str)
    )

    return {
        "status": "ok",
        "roles_collected": len(snapshot)
    }
