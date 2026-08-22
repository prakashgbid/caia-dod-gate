package dod_gate

# Canonical Rego mirror of app/rules.py required_tests_local.
# CI test asserts parity — do NOT diverge without updating both.

default required_tests := ["playwright"]

base_required := {
    "ui": ["playwright", "a11y", "cwv"],
    "api": ["contract", "integration"],
    "event": ["event"],
    "db": ["db_migration"],
    "observability": ["observability"],
    "cross_cutting": ["sast", "dast"],
    "spike": [],
    "control_plane": ["unit", "integration"],
    "other": ["playwright"],
}

path_type_hints := [
    ["apps/web/", "ui"],
    ["apps/hub/", "ui"],
    ["apps/caia-web/", "ui"],
    ["packages/ui/", "ui"],
    ["apps/api/", "api"],
    ["packages/api-", "api"],
    ["packages/contracts/", "api"],
    ["packages/events/", "event"],
    ["apps/kafka-", "event"],
    ["db/migrations/", "db"],
    ["packages/db/", "db"],
    ["infrastructure/observability/", "observability"],
    ["packages/otel/", "observability"],
    ["infrastructure/", "cross_cutting"],
    [".github/", "cross_cutting"],
]

label_synonyms := {
    "infra": "cross_cutting",
    "infrastructure": "cross_cutting",
    "platform": "cross_cutting",
    "devops": "cross_cutting",
    "backend": "cross_cutting",
}

# SF-99a / STOL-9901: infra file patterns that add sast+dast to ANY ticket
# type's requirement (including control_plane, whose base is unit+integration).
infra_file_touched {
    some p in input.changed_paths
    regex.match(`(^|/)(Dockerfile[\w.\-]*|docker-compose[\w.\-]*\.ya?ml|deploy[\w.\-]*\.sh|.*\.tf|k8s/.*\.ya?ml|infra(structure)?/.*)$`, p)
}

inferred_type := input.ticket_type {
    input.ticket_type != "other"
} else := t {
    some lab in input.labels
    lower(lab) == t
    t == v.value
    some v in ["ui","api","event","db","observability","cross_cutting","spike","other"]
} else := t {
    some lab in input.labels
    t := label_synonyms[lower(lab)]
} else := t {
    some path in input.changed_paths
    some hint in path_type_hints
    startswith(path, hint[0])
    t := hint[1]
} else := "other"

ui_touched {
    some p in input.changed_paths
    startswith(p, "apps/web/")
} {
    some p in input.changed_paths
    startswith(p, "apps/hub/")
} {
    some p in input.changed_paths
    startswith(p, "apps/caia-web/")
}

security_labeled {
    some lab in input.labels
    lower(lab) == "security"
}

observability_labeled {
    some lab in input.labels
    lower(lab) == "observability"
}

required_tests := out {
    base := base_required[inferred_type]
    ui_addition := ["playwright","a11y","cwv"] {ui_touched} else := []
    sec_addition := ["sast","dast"] {security_labeled} else := []
    obs_addition := ["observability"] {observability_labeled} else := []
    infra_addition := ["sast","dast"] {infra_file_touched} else := []
    combined := array.concat(array.concat(array.concat(array.concat(base, ui_addition), sec_addition), obs_addition), infra_addition)
    out := unique(combined)
}

unique(arr) := [x | x := arr[i]; not seen_before(arr, i, x)]
seen_before(arr, i, x) {
    j := numbers.range(0, i - 1)[_]
    arr[j] == x
}
