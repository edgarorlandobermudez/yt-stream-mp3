#!/usr/bin/env bash
# state-machine.sh — State machine helpers for platform-core super-orchestrator
# Source this file: source agents/orchestration/super-orchestrator/state-machine.sh
#
# Requires: jq, python3, flock
# Writes to: memory/state.json (repo-root relative)

# Resolve repo root relative to this script (agents/orchestration/super-orchestrator/)
_SM_SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
REPO_ROOT="${REPO_ROOT:-$(cd "${_SM_SCRIPT_DIR}/../../.." && pwd)}"

STATE_FILE="${REPO_ROOT}/memory/state.json"
LOCK_FILE="${REPO_ROOT}/memory/.state.lock"

# ── Internal helpers ──────────────────────────────────────────────────────────

_sm_ensure_state_file() {
  mkdir -p "$(dirname "$STATE_FILE")"
  if [[ ! -f "$STATE_FILE" ]]; then
    echo '{"tasks":{},"dlq":[]}' > "$STATE_FILE"
  fi
}

_sm_lock() {
  exec 200>"$LOCK_FILE"
  flock -w 10 200 || {
    echo "[state-machine] ERROR: failed to acquire lock on ${LOCK_FILE}" >&2
    return 1
  }
}

_sm_unlock() {
  flock -u 200
  exec 200>&-
}

_sm_now() {
  date -u '+%Y-%m-%dT%H:%M:%SZ'
}

# ── Public API ────────────────────────────────────────────────────────────────

# sm_init_state task_id task_desc pattern
# Initializes a new task entry or resets status to 'running' for resume.
sm_init_state() {
  local task_id="$1"
  local task_desc="$2"
  local pattern="${3:-sequential}"

  _sm_ensure_state_file
  _sm_lock

  local now
  now=$(_sm_now)

  python3 - <<PYEOF
import json

state_file = '${STATE_FILE}'
with open(state_file) as f:
    state = json.load(f)

tasks = state.setdefault('tasks', {})

if '${task_id}' not in tasks:
    tasks['${task_id}'] = {
        'task_id': '${task_id}',
        'description': '${task_desc}',
        'pattern': '${pattern}',
        'status': 'running',
        'phase': 'init',
        'created_at': '${now}',
        'updated_at': '${now}',
        'completed_at': None,
        'steps': [],
        'next_steps': [],
        'chain_min_confidence': 100,
        'chain_avg_confidence': 0,
        'confidence_samples': [],
        'artifacts': [],
        'dlq_entries': []
    }
else:
    tasks['${task_id}']['status'] = 'running'
    tasks['${task_id}']['updated_at'] = '${now}'
    tasks['${task_id}']['pattern'] = '${pattern}'

with open(state_file, 'w') as f:
    json.dump(state, f, indent=2)

print('ok')
PYEOF

  _sm_unlock
}

# sm_update_step task_id agent status confidence artifacts_json
# Appends an execution step to the task trace and updates confidence metrics.
# artifacts_json example: '[{"type":"file","path":"domains/cloud/arch.md"}]'
sm_update_step() {
  local task_id="$1"
  local agent="$2"
  local status="$3"
  local confidence="${4:-75}"
  local artifacts_json="${5:-[]}"

  _sm_ensure_state_file
  _sm_lock

  local now
  now=$(_sm_now)

  python3 - <<PYEOF
import json, sys

state_file = '${STATE_FILE}'
with open(state_file) as f:
    state = json.load(f)

tasks = state.get('tasks', {})
task = tasks.get('${task_id}')

if not task:
    print('[state-machine] ERROR: task not found: ${task_id}', file=sys.stderr)
    sys.exit(1)

try:
    artifacts = json.loads('''${artifacts_json}''')
except Exception:
    artifacts = []

step = {
    'agent': '${agent}',
    'status': '${status}',
    'confidence': int('${confidence}'),
    'artifacts': artifacts,
    'timestamp': '${now}'
}

task['steps'].append(step)
task['updated_at'] = '${now}'

# Update confidence chain tracking
samples = task.setdefault('confidence_samples', [])
samples.append(int('${confidence}'))
task['chain_min_confidence'] = min(samples)
task['chain_avg_confidence'] = round(sum(samples) / len(samples), 1)

# Collect artifacts at task level
for a in artifacts:
    if a not in task.get('artifacts', []):
        task.setdefault('artifacts', []).append(a)

with open(state_file, 'w') as f:
    json.dump(state, f, indent=2)

print('ok')
PYEOF

  _sm_unlock
}

# sm_set_phase task_id phase
# Updates the current execution phase of a task.
sm_set_phase() {
  local task_id="$1"
  local phase="$2"

  _sm_ensure_state_file
  _sm_lock

  local now
  now=$(_sm_now)

  python3 - <<PYEOF
import json

state_file = '${STATE_FILE}'
with open(state_file) as f:
    state = json.load(f)

task = state.get('tasks', {}).get('${task_id}')
if task:
    task['phase'] = '${phase}'
    task['updated_at'] = '${now}'

with open(state_file, 'w') as f:
    json.dump(state, f, indent=2)

print('ok')
PYEOF

  _sm_unlock
}

# sm_get_status task_id
# Prints the current status string: running | done | failed | not_found
sm_get_status() {
  local task_id="$1"

  _sm_ensure_state_file

  python3 - <<PYEOF
import json, sys

state_file = '${STATE_FILE}'
try:
    with open(state_file) as f:
        state = json.load(f)
    task = state.get('tasks', {}).get('${task_id}')
    print(task['status'] if task else 'not_found')
except Exception as e:
    print(f'error: {e}', file=sys.stderr)
    sys.exit(1)
PYEOF
}

# sm_add_to_dlq task_id agent reason
# Records a failed or blocked agent in the dead-letter queue.
sm_add_to_dlq() {
  local task_id="$1"
  local agent="$2"
  local reason="$3"

  _sm_ensure_state_file
  _sm_lock

  local now
  now=$(_sm_now)

  python3 - <<PYEOF
import json

state_file = '${STATE_FILE}'
with open(state_file) as f:
    state = json.load(f)

dlq_entry = {
    'task_id': '${task_id}',
    'agent': '${agent}',
    'reason': '${reason}',
    'timestamp': '${now}'
}

# Global DLQ
state.setdefault('dlq', []).append(dlq_entry)

# Task-level DLQ reference
task = state.get('tasks', {}).get('${task_id}')
if task:
    task.setdefault('dlq_entries', []).append(dlq_entry)
    task['updated_at'] = '${now}'

with open(state_file, 'w') as f:
    json.dump(state, f, indent=2)

print('ok')
PYEOF

  _sm_unlock
}

# sm_mark_done task_id
# Marks task as done and sets completed_at timestamp.
sm_mark_done() {
  local task_id="$1"

  _sm_ensure_state_file
  _sm_lock

  local now
  now=$(_sm_now)

  python3 - <<PYEOF
import json

state_file = '${STATE_FILE}'
with open(state_file) as f:
    state = json.load(f)

task = state.get('tasks', {}).get('${task_id}')
if task:
    task['status'] = 'done'
    task['phase'] = 'complete'
    task['updated_at'] = '${now}'
    task['completed_at'] = '${now}'

with open(state_file, 'w') as f:
    json.dump(state, f, indent=2)

print('ok')
PYEOF

  _sm_unlock
}

# sm_resume_check task_id
# If task status=running, prints first pending next_step agent name, else prints empty.
sm_resume_check() {
  local task_id="$1"

  _sm_ensure_state_file

  python3 - <<PYEOF
import json, sys

state_file = '${STATE_FILE}'
try:
    with open(state_file) as f:
        state = json.load(f)
    task = state.get('tasks', {}).get('${task_id}')
    if task and task.get('status') == 'running':
        next_steps = task.get('next_steps', [])
        print(next_steps[0] if next_steps else '')
    else:
        print('')
except Exception:
    print('')
PYEOF
}
