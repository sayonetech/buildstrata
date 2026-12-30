#!/usr/bin/env bash
# Runs the migration once, in the new backend image, as a one-off ECS task, before the deploy moves traffic
# (deploy.yml, N6). It copies the service's task definition with the new image, runs it with the migration as its
# command in the service's subnets, waits, and fails unless the container exits 0.
#
# Needs CLUSTER (the ECS_CLUSTER variable), IMAGE (the new image, by digest: scripts/deploy/images.sh), TAG (the
# commit SHA, to name the task) and AWS credentials.
set -euo pipefail

: "${CLUSTER:?set the ECS_CLUSTER variable (docs/deploy.md)}" "${IMAGE:?}" "${TAG:?}"
service=slotwise-backend
container=backend
image="$IMAGE"
spec="${RUNNER_TEMP:-/tmp}/migrate-task-definition.json"

current=$(aws ecs describe-services --cluster "$CLUSTER" --services "$service" --query 'services[0].taskDefinition' --output text)
network=$(aws ecs describe-services --cluster "$CLUSTER" --services "$service" --query 'services[0].networkConfiguration' --output json)
aws ecs describe-task-definition --task-definition "$current" --query taskDefinition |
  jq --arg c "$container" --arg i "$image" \
    '(.containerDefinitions[] | select(.name == $c) | .image) = $i
     | del(.taskDefinitionArn, .revision, .status, .requiresAttributes, .compatibilities, .registeredAt, .registeredBy, .deregisteredAt)' \
    > "$spec"
arn=$(aws ecs register-task-definition --cli-input-json "file://$spec" --query taskDefinition.taskDefinitionArn --output text)

overrides=$(jq -n --arg c "$container" --argjson command '["/app/.venv/bin/alembic", "upgrade", "head"]' '{containerOverrides: [{name: $c, command: $command}]}')
task=$(aws ecs run-task --cluster "$CLUSTER" --task-definition "$arn" --launch-type FARGATE \
  --network-configuration "$network" --overrides "$overrides" --started-by "migrate-${TAG:0:12}" \
  --query 'tasks[0].taskArn' --output text)
echo "Migration task: $task"
# The waiter gives up after 10 minutes; a longer migration needs its own loop here.
aws ecs wait tasks-stopped --cluster "$CLUSTER" --tasks "$task"
code=$(aws ecs describe-tasks --cluster "$CLUSTER" --tasks "$task" \
  --query "tasks[0].containers[?name=='$container'].exitCode | [0]" --output text)
if [ "$code" != 0 ]; then
  echo "::error::The migration exited with $code. Its logs are in the task's log group; nothing was deployed."
  exit 1
fi
echo "- Migration: \`/app/.venv/bin/alembic upgrade head\` in \`$image\`" >> "${GITHUB_STEP_SUMMARY:-/dev/null}"
