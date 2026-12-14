#!/bin/bash
# Package gear images with Pants and upload them to Flywheel with `flyw gear upload`.
#
# Run inside the dev container (./bin/terminal.sh) after `flyw login` to the site
# you want to deploy to. The script cannot tell which site you are logged in to,
# so it asks for confirmation before the first upload.
#
# Usage: bin/upload-gears.sh [--dry-run] [--yes] [--keep-going] [gear_dir_name ...]
#
#   gear_dir_name  directory name under gear/ (for example form_scheduler).
#                  With no names, every directory under gear/ with a manifest.
#   --dry-run      run the checks and print the plan; package and upload nothing
#   --yes          do not ask for confirmation
#   --keep-going   continue with the next gear after a failed package or upload
#
# Checks before anything is packaged (a failed check stops the whole run):
#   - no uncommitted changes to tracked files
#   - manifest `version`, manifest `custom.gear-builder.image` tag and BUILD
#     `image_tags` (other than "latest") are the same version
#   - the tag gear/<name>/v<version> exists, and nothing that goes into the image
#     has changed since that tag
# A gear with no tag for its current version is skipped as "not released".
set -uo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
LOG_DIR="${ROOT}/scratch/upload-gears-$(date +%Y%m%d-%H%M%S)"
# paths whose content ends up in a gear image, besides the gear directory
SHARED_PATHS=(common nacc-common ssm_parameter_store requirements.txt python-default.lock pants.toml)

dry_run=false
assume_yes=false
keep_going=false
gears=()

usage() {
    sed -n '2,/^set -uo/p' "${BASH_SOURCE[0]}" | sed '$d' | sed 's/^# \{0,1\}//'
}

die() {
    echo "Error: $*" >&2
    exit 1
}

# Sets GEAR_VERSION to the version of a gear whose manifest `version`, manifest
# image tag and BUILD image_tags agree. Returns 1 and sets GEAR_ERROR when they
# do not.
read_gear_version() {
    local name="$1"
    local dir="${ROOT}/gear/${name}/src/docker"
    local manifest="${dir}/manifest.json"
    local build="${dir}/BUILD"
    local image_version build_tags

    GEAR_VERSION=""
    GEAR_ERROR=""

    if [[ ! -f "$manifest" || ! -f "$build" ]]; then
        GEAR_ERROR="no src/docker/manifest.json and BUILD"
        return 1
    fi

    GEAR_VERSION="$(jq -r '.version' "$manifest")"
    image_version="$(jq -r '.custom."gear-builder".image' "$manifest")"
    image_version="${image_version##*:}"
    build_tags="$(grep -o 'image_tags=\[[^]]*\]' "$build" | grep -o '"[^"]*"' | tr -d '"' | grep -v '^latest$')"

    if [[ "$GEAR_VERSION" != "$image_version" || "$GEAR_VERSION" != "$build_tags" ]]; then
        GEAR_ERROR="versions differ: manifest version=${GEAR_VERSION}, manifest image tag=${image_version}, BUILD image_tags=${build_tags:-none}"
        return 1
    fi
}

# Checks one gear. Prints one line "<name> <version> <status>" and returns
# 0 (ready), 10 (skipped, not released) or 1 (failed).
check_gear() {
    local name="$1"
    local version tag

    if ! read_gear_version "$name"; then
        printf '%-32s %-10s FAIL: %s\n' "$name" "-" "$GEAR_ERROR"
        return 1
    fi
    version="$GEAR_VERSION"

    tag="gear/${name}/v${version}"
    if ! git -C "$ROOT" rev-parse -q --verify "refs/tags/${tag}" > /dev/null; then
        printf '%-32s %-10s skipped: no tag %s\n' "$name" "$version" "$tag"
        return 10
    fi

    if ! git -C "$ROOT" diff --quiet "$tag" HEAD -- "gear/${name}" "${SHARED_PATHS[@]}"; then
        printf '%-32s %-10s FAIL: files in the image changed since %s\n' "$name" "$version" "$tag"
        return 1
    fi

    printf '%-32s %-10s ready (%s)\n' "$name" "$version" "$tag"
    return 0
}

# Packages the image and uploads the gear for one gear directory name.
upload_gear() {
    local name="$1"
    local log="${LOG_DIR}/${name}.log"
    local rc

    echo "==> ${name}: pants package, then flyw gear upload (log: ${log})"
    {
        cd "${ROOT}/gear/${name}" &&
            pants package src/docker:: &&
            flyw gear upload src/docker
    } 2>&1 | tee "$log"
    rc="${PIPESTATUS[0]}"
    return "$rc"
}

while [[ $# -gt 0 ]]; do
    case "$1" in
        --dry-run) dry_run=true ;;
        --yes) assume_yes=true ;;
        --keep-going) keep_going=true ;;
        -h | --help) usage; exit 0 ;;
        -*) die "unknown option: $1" ;;
        *) gears+=("${1%/}") ;;
    esac
    shift
done

for cmd in git jq; do
    command -v "$cmd" > /dev/null || die "$cmd not found"
done
if [[ "$dry_run" == false ]]; then
    for cmd in pants flyw; do
        command -v "$cmd" > /dev/null || die "$cmd not found; run this inside the dev container (./bin/terminal.sh)"
    done
fi

cd "$ROOT" || die "cannot cd to $ROOT"
git diff --quiet && git diff --cached --quiet || die "tracked files have uncommitted changes"

if [[ ${#gears[@]} -eq 0 ]]; then
    for manifest in gear/*/src/docker/manifest.json; do
        gear_dir="${manifest#gear/}"
        gears+=("${gear_dir%%/*}")
    done
fi

echo "Checking ${#gears[@]} gear(s) at $(git rev-parse --short HEAD)"
ready=()
skipped=0
failed=0
for name in "${gears[@]}"; do
    check_gear "$name"
    case $? in
        0) ready+=("$name") ;;
        10) skipped=$((skipped + 1)) ;;
        *) failed=$((failed + 1)) ;;
    esac
done
echo
echo "${#ready[@]} ready, ${skipped} skipped, ${failed} failed checks"

[[ "$failed" -eq 0 ]] || die "fix the failed checks above (or leave those gears out) and run again"
[[ ${#ready[@]} -gt 0 ]] || die "nothing to upload"

if [[ "$dry_run" == true ]]; then
    echo "Dry run: nothing packaged or uploaded."
    exit 0
fi

mkdir -p "$LOG_DIR"

if [[ "$assume_yes" == false ]]; then
    read -r -p "Upload ${#ready[@]} gear(s) to the Flywheel site you are logged in to with flyw? [y/N] " answer
    [[ "$answer" == [yY] || "$answer" == [yY][eE][sS] ]] || die "cancelled"
fi

uploaded=()
upload_failed=()
for name in "${ready[@]}"; do
    if upload_gear "$name"; then
        uploaded+=("$name")
    else
        upload_failed+=("$name")
        echo "!! ${name} failed; see ${LOG_DIR}/${name}.log" >&2
        [[ "$keep_going" == true ]] || break
    fi
done

echo
echo "Uploaded (${#uploaded[@]}): ${uploaded[*]:-none}"
echo "Failed (${#upload_failed[@]}): ${upload_failed[*]:-none}"
not_attempted=$((${#ready[@]} - ${#uploaded[@]} - ${#upload_failed[@]}))
echo "Not attempted: ${not_attempted}"
echo "Logs: ${LOG_DIR}"
[[ ${#upload_failed[@]} -eq 0 ]]
