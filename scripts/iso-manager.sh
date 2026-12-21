#!/bin/bash
set -e
set -u
set -o pipefail

VERBOSE=${VERBOSE:-0}
LOGFILE="/var/log/metalk8s/iso-manager.log"
SALT_CALL=${SALT_CALL:-salt-call}
DRY_RUN="False"
SALTENV=""


_usage() {
    echo "iso-manager.sh [options]"
    echo "Options:"
    echo "-a/--add-archive <archive path>:     Path to an archive folder or ISO to add"
    echo "-r/--rm-archive <archive path>:      Path to an archive folder or ISO to remove"
    echo "-l/--log-file <logfile_path>:        Path to log file"
    echo "-v/--verbose:                        Run in verbose mode"
    echo "-d/--dry-run:                        Run actions in dry run mode"
}

ARCHIVES_ADD=()
ARCHIVES_RM=()

while (( "$#" )); do
  case "$1" in
    -a|--add-archive)
      ARCHIVES_ADD+=("$(readlink -f "$2")")
      shift 2
      ;;
    -r|--rm-archive)
      ARCHIVES_RM+=("$(readlink -f "$2")")
      shift 2
      ;;
    -d|--dry-run)
      DRY_RUN=True
      shift
      ;;
    -v|--verbose)
      VERBOSE=1
      shift
      ;;
    -l|--log-file)
      LOGFILE="$2"
      [ -z "$DEBUG" ] && DEBUG="on"
      shift 2
      ;;
    *) # unsupported flags
      echo "Error: Unsupported flag $1" >&2
      _usage
      exit 1
      ;;
  esac
done

TMPFILES=$(mktemp -d)

BASE_DIR=$(dirname "$(readlink -f "${BASH_SOURCE[0]}")")
# shellcheck disable=SC1090,SC1091
. "$BASE_DIR"/common.sh

mkdir -p "$(dirname "${LOGFILE}")"

rotate_logfile

cat << EOF >> "${LOGFILE}"
--- MetalK8s ISO manager started on $(date -u -R) ---
EOF

exec > >(tee -ia "${LOGFILE}") 2>&1

cleanup() {
    rm -rf "${TMPFILES}" || true
}

trap cleanup EXIT

# helper function to set the current saltenv
_set_env() {
    if [ -z "$SALTENV" ]; then
        SALTENV="metalk8s-$($SALT_CALL --out txt slsutil.renderer \
            string="{{ pillar.metalk8s.nodes[grains.id].version }}" \
            | cut -c 8-)"
    fi
}

# Check every archive before changing the bootstrap configuration, not to
# leave some added or removed when another is invalid or refused
_check_archives() {
    for archive in "${ARCHIVES_ADD[@]}"; do
        $SALT_CALL metalk8s.archive_info_from_product_txt "$archive" || return
    done
    for archive in "${ARCHIVES_RM[@]}"; do
        $SALT_CALL metalk8s.check_archive_removable "$archive" || return
    done
}

# A dry-run leaves the bootstrap configuration alone, as
# `metalk8s.configure_archive` has no test mode
_add_archives() {
    for archive; do
        if [[ $DRY_RUN == True ]]; then
            echo "Would add '$archive' to the bootstrap configuration"
        else
            $SALT_CALL metalk8s.configure_archive "$archive" || return
        fi
    done
}

_remove_archives() {
    for archive; do
        if [[ $DRY_RUN == True ]]; then
            echo "Would remove '$archive' from the bootstrap configuration"
        else
            $SALT_CALL metalk8s.configure_archive "$archive" remove=True || return
        fi
    done
}

# The steps that need the Kubernetes API run on the salt-master: the minions
# have no Kubernetes client.
_salt_master_exec() {
    "${EXEC_CONTAINER_COMMAND[@]}" "$(get_salt_container)" "$@"
}

# Versions of the ISOs the OCI registry serves, among the archives the Jinja
# expression "$1" lists, for the pillar of an orchestrate: the master cannot
# read the ISOs.
_registry_versions() {
    $SALT_CALL --out txt slsutil.renderer default_renderer=jinja \
        string="{{ $1 | selectattr('oci') | map(attribute='version') | list | tojson }}" \
        | cut -d' ' -f2-
}

# `run` calls a step with errexit off: return at the first failed command, as
# the next one must not run, e.g. copy an ISO no registry node agent claims.
_configure_archives() {
    local versions
    # Claim archives first: a registry node agent deletes any archive copied
    # to its archives directory that no NodeSolutionArchive claims
    echo "Claiming archives..."
    versions=$(_registry_versions \
        "salt.metalk8s.get_archives().values() | selectattr('iso')") || return
    _salt_master_exec salt-run state.orchestrate \
        metalk8s.orchestrate.archives.claimed \
        saltenv="$SALTENV" \
        pillar="{'orchestrate': {'versions': $versions}}" \
        test="$DRY_RUN" || return
    # Mount archives
    echo "Mounting archives..."
    $SALT_CALL state.sls metalk8s.archives.mounted \
        saltenv="$SALTENV" test=$DRY_RUN \
        --retcode-passthrough || return
    echo "Waiting for the registry to serve archives..."
    _salt_master_exec salt-run state.orchestrate \
        metalk8s.orchestrate.archives.served \
        saltenv="$SALTENV" \
        pillar="{'orchestrate': {'versions': $versions}}" \
        test="$DRY_RUN" || return
    # Configure repos
    salt_envs=$(salt-call --out txt slsutil.renderer \
        string="{{ salt.metalk8s.get_archives().keys() | join(' ') }}" \
        | cut -d' ' -f2-) || return
    [[ -n $salt_envs ]] || die "Cannot detect archives envs" || return
    for salt_env in $salt_envs; do
        echo "Configuring archive $salt_env..."
        $SALT_CALL --local state.sls metalk8s.archives.configured \
            saltenv="$salt_env" \
            pillar="{ \
                'metalk8s': { \
                    'endpoints': \
                        $(salt-call --out txt pillar.get metalk8s:endpoints | cut -c 8-), \
                    'api_server': { \
                        'kubeconfig': '/etc/kubernetes/admin.conf' \
                    } \
                } \
            }" \
            test="$DRY_RUN" \
            --retcode-passthrough || return
    done
    # Make the new version available
    echo "Making new versions available"
    $SALT_CALL state.sls metalk8s.archives saltenv="$SALTENV" test="$DRY_RUN" \
        --retcode-passthrough || return
    # Release the archives removed from the configuration from the registry
    # node agents, which unmount them, then unmount the legacy ones. Directory
    # archives count too: the bootstrap declares the SolutionArchive of its
    # version all the same.
    versions=$(_registry_versions "salt.metalk8s.get_archives().values()") \
        || return
    _salt_master_exec salt-run state.orchestrate \
        metalk8s.orchestrate.archives.unclaimed \
        saltenv="$SALTENV" \
        pillar="{'orchestrate': {'versions': $versions}}" \
        test="$DRY_RUN" || return
    $SALT_CALL state.sls metalk8s.archives.unmounted test="$DRY_RUN" \
        --retcode-passthrough || return
}

_check_config() {
    # This call will fail if there is any invalid archive
    # configured in the bootstrap configuration file.
    $SALT_CALL metalk8s.get_archives || return
    # `--rm-archive` refuses the version the cluster runs, but a hand edit can
    # drop it: stop before the next steps remove its packages and saltenv
    local configured missing
    configured="salt.metalk8s.get_archives().values() | map(attribute='version') | list"
    missing=$($SALT_CALL --out txt slsutil.renderer default_renderer=jinja \
        string="{{ salt.metalk8s.get_running_versions() | reject('in', $configured) | join(' ') }}" \
        | cut -d' ' -f2-) || return
    [[ -z $missing ]] || die "MetalK8s $missing, which the cluster or one of" \
        "its nodes runs, is no longer in the bootstrap configuration: add its" \
        "archive back to it" || return
}

# Main

_set_env
[ -z "$SALTENV" ] && die "saltenv not set"

run "Check bootstrap configuration file" _check_config
if (( ${#ARCHIVES_ADD[@]} + ${#ARCHIVES_RM[@]} )); then
    run "Check archives" _check_archives
fi
if (( ${#ARCHIVES_ADD[@]} )); then
    run "Add archives" _add_archives "${ARCHIVES_ADD[@]}"
fi
if (( ${#ARCHIVES_RM[@]} )); then
    run "Remove archives" _remove_archives "${ARCHIVES_RM[@]}"
fi
run "Configure archives" _configure_archives
