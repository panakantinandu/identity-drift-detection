import json
import time
import boto3

s3 = boto3.client('s3')
dynamodb = boto3.resource('dynamodb')
sns = boto3.client('sns')

BUCKET = 'iam-identity-drift-state'
TABLE_NAME = 'IdentityRiskState'
TOPIC_ARN = 'arn:aws:sns:us-east-1:466787509377:IdentityDriftAlerts'

table = dynamodb.Table(TABLE_NAME)


def get_latest_snapshots():
    response = s3.list_objects_v2(
        Bucket=BUCKET,
        Prefix='snapshots/'
    )

    files = sorted(
    [obj['Key'] for obj in response['Contents'] if obj['Key'].endswith('.json')],
    reverse=True
    )

    if len(files) < 2:
        raise Exception("Not enough snapshots to compare")

    return files[1], files[0]  # yesterday, today


def load_snapshot(key):
    obj = s3.get_object(Bucket=BUCKET, Key=key)
    data = json.loads(obj['Body'].read())
    return {role['role_name']: role for role in data}


def extract_policy_names(policies):
    return set(p.get('PolicyName') for p in policies)


def lambda_handler(event, context):
    try:
        print("START DRIFT ANALYSIS")

        # 🔥 AUTO SELECT SNAPSHOTS
        yesterday_key, today_key = get_latest_snapshots()
        print(f"Comparing:\nOLD: {yesterday_key}\nNEW: {today_key}")

        yesterday_data = load_snapshot(yesterday_key)
        today_data = load_snapshot(today_key)

        results = []

        for role_name, today_role in today_data.items():
            if role_name not in yesterday_data:
                continue

            yesterday_role = yesterday_data[role_name]

            risk_score = 0
            reasons = []

            # 🔥 POLICY DIFF (MANAGED)
            today_policies = extract_policy_names(today_role.get('attached_policies', []))
            yesterday_policies = extract_policy_names(yesterday_role.get('attached_policies', []))

            added = today_policies - yesterday_policies
            removed = yesterday_policies - today_policies

            if added:
                risk_score += 5 * len(added)
                reasons.append(f"Added policies: {list(added)}")

                # 🔥 HIGH-RISK CHECK
                if "AdministratorAccess" in added:
                    risk_score += 10
                    reasons.append("CRITICAL: Admin policy added")

            if removed:
                risk_score += 3 * len(removed)
                reasons.append(f"Removed policies: {list(removed)}")

            # 🔥 INLINE POLICY DIFF
            today_inline = set(today_role.get('inline_policies', {}).keys())
            yesterday_inline = set(yesterday_role.get('inline_policies', {}).keys())

            inline_added = today_inline - yesterday_inline
            if inline_added:
                risk_score += 6 * len(inline_added)
                reasons.append(f"Added inline policies: {list(inline_added)}")

            # 🔥 TRUST POLICY CHANGE
            if today_role.get('trust_policy') != yesterday_role.get('trust_policy'):
                risk_score += 8
                reasons.append("Trust policy changed")

            # 🔥 STORE RESULT
            if risk_score > 0:
                item = {
                    'RoleName': role_name,
                    'Timestamp': int(time.time()),
                    'RiskScore': risk_score,
                    'Reasons': reasons
                }

                table.put_item(Item=item)

                print(f"DRIFT DETECTED: {item}")

                # 🔥 ALERT (LOWER THRESHOLD FOR DEMO)
                if risk_score >= 5:
                    sns.publish(
                        TopicArn=TOPIC_ARN,
                        Subject=f"IAM Drift Alert [{risk_score}]",
                        Message=json.dumps(item)
                    )

                results.append(item)

        return {
            'statusCode': 200,
            'body': json.dumps(results)
        }

    except Exception as e:
        print("ERROR:", str(e))
        raise e