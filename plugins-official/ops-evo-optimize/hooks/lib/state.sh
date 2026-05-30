#!/usr/bin/env bash
# state.sh — Stop hook rule checks against state.json.
#
# Sourced by hooks/loop-stop.sh.
# Exposes:
#   check_stop_rules <evo_dir>
# which echoes a list of violation reasons (one per line) and returns 0 if no
# violations, or 1 if any.

if [[ -n "${LOOP_HOOK_STATE_SOURCED:-}" ]]; then
    return 0
fi
LOOP_HOOK_STATE_SOURCED=1

# Detect concrete violations of state.json invariants.
# Echoes reasons to stdout (caller assembles them); returns 1 if any.
check_stop_rules() {
    local evo_dir="$1"
    local state_file="${evo_dir}/state.json"

    if [[ ! -f "${state_file}" ]]; then
        # No state.json → no active evolution loop → noop
        return 0
    fi

    # Use the Python validator for the heavy lifting; it owns the schema.
    local issues_output
    issues_output="$(python3 "${STATE_OPS_PY}" validate \
        --evo-dir "${evo_dir}" \
        --check-stage-artifacts 2>&1 1>/dev/null)"
    local validate_rc=$?

    if [[ ${validate_rc} -ne 0 ]]; then
        # state_ops.py validate prints issues to stderr, one per line prefixed with "  - "
        echo "${issues_output}" | sed -n 's/^  - /R2: /p'
    fi

    # Additional rules that need stage-aware logic beyond schema validation

    local stage
    stage="$(read_state_field "${evo_dir}" "stage")"

    local drift
    drift="$(read_state_field "${evo_dir}" "drift_status")"

    local must_run_json
    must_run_json="$(read_state_field "${evo_dir}" "must_run_before_next_round")"

    local partial_json
    partial_json="$(read_state_field "${evo_dir}" "partial_status")"

    # R3: drift_status=replan_required and stage in {round_select, round_generate}
    if [[ "${drift}" == "replan_required" ]]; then
        case "${stage}" in
            round_select|round_generate)
                echo "R3: drift_status=replan_required but stage=${stage}"
                ;;
        esac
    fi

    # R4: must_run_before_next_round non-empty and stage=round_select
    if [[ "${stage}" == "round_select" && -n "${must_run_json}" && "${must_run_json}" != "[]" ]]; then
        echo "R4: must_run_before_next_round is non-empty but stage=round_select"
    fi

    # R5: state.evo_dir disagrees with hook-detected evo_dir
    local state_evo_dir
    state_evo_dir="$(read_state_field "${evo_dir}" "evo_dir")"
    if [[ -n "${state_evo_dir}" && "${state_evo_dir}" != "${evo_dir}" ]]; then
        echo "R5: state.evo_dir mismatch: state says '${state_evo_dir}' but hook detected '${evo_dir}'"
    fi

    return 0
}
