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
    echo "-r/--rm-archive <archive path>:      Path or version of an archive folder or ISO to remove"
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
      # A version is no path: keep it as it is
      if [[ -e $2 || $2 == */* ]]; then
        ARCHIVES_RM+=("$(readlink -f "$2")")
      else
        ARCHIVES_RM+=("$2")
      fi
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

# Check every archive before changing anything, not to leave some added or
# removed when another is invalid or refused
_check_archives() {
    local archive archives missing
    for archive in "${ARCHIVES_ADD[@]}"; do
        $SALT_CALL metalk8s.archive_info_from_product_txt "$archive" || return
    done
    for archive in "${ARCHIVES_RM[@]}"; do
        $SALT_CALL metalk8s.check_archive_removable "$archive" || return
    done
    # `--rm-archive` refuses the version the cluster runs, but its archive can
    # still go, e.g. with its SolutionArchive deleted by hand: stop before the
    # next steps remove its packages and saltenv, unless it is added back
    archives="salt.metalk8s.get_archives().values() | list"
    if (( ${#ARCHIVES_ADD[@]} )); then
        archives="($archives) + (salt.metalk8s.get_archives($(_list "${ARCHIVES_ADD[@]}")).values() | list)"
    fi
    missing=$($SALT_CALL --out txt slsutil.renderer default_renderer=jinja \
        string="{{ salt.metalk8s.get_running_versions() | reject('in', ($archives) | map(attribute='version') | list) | join(' ') }}" \
        | cut -d' ' -f2-) || return
    [[ -z $missing ]] || die "MetalK8s $missing, which the cluster or one of" \
        "its nodes runs, has no archive left: add it back with" \
        "--add-archive" || return
}

# A dry-run leaves the bootstrap configuration alone, as
# `metalk8s.configure_archive` has no test mode
_add_archives() {
    for archive; do
        if [[ $DRY_RUN == True ]]; then
            echo "Would add archive '$archive'"
        else
            $SALT_CALL metalk8s.configure_archive "$archive" || return
        fi
    done
}

_remove_archives() {
    for archive; do
        if [[ $DRY_RUN == True ]]; then
            echo "Would remove archive '$archive'"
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

# The arguments as a list of strings, for Jinja or the pillar
_list() {
    local item items=()
    for item; do
        items+=("'$item'")
    done
    local IFS=,
    echo "[${items[*]}]"
}

# Versions of the ISOs the OCI registry serves among the archives given, for
# the pillar of an orchestrate: the master cannot read the ISOs.
_registry_versions() {
    if ! (( $# )); then
        echo "[]"
        return
    fi
    $SALT_CALL --out txt slsutil.renderer default_renderer=jinja \
        string="{{ salt.metalk8s.get_archives($(_list "$@")).values() | selectattr('iso') | selectattr('oci') | map(attribute='version') | list | tojson }}" \
        | cut -d' ' -f2-
}

# Versions of the archives to remove, for the pillar of an orchestrate. An
# archive given by version, or that cannot be read, gives its value as it is:
# a SolutionArchive may be left for a version whose ISO was never copied.
_removed_versions() {
    $SALT_CALL --out txt slsutil.renderer default_renderer=jinja \
        string="[{% for archive in $(_list "$@") %}{{ (salt.metalk8s.find_archive(archive) or {'version': archive}).version | tojson }}{{ ',' if not loop.last }}{% endfor %}]" \
        | cut -d' ' -f2-
}

# `run` calls a step with errexit off: return at the first failed command, as
# the next one must not run, e.g. copy an ISO no registry node agent claims.
_configure_archives() {
    local versions
    # Claim the ISOs to import first: a registry node agent deletes any
    # archive copied to its archives directory that no NodeSolutionArchive
    # claims
    echo "Claiming archives..."
    versions=$(_registry_versions "${ARCHIVES_ADD[@]}") || return
    _salt_master_exec salt-run state.orchestrate \
        metalk8s.orchestrate.archives.claimed \
        saltenv="$SALTENV" \
        pillar="{'orchestrate': {'versions': $versions}}" \
        test="$DRY_RUN" || return
    # Mount archives, and copy the ISOs to import
    echo "Mounting archives..."
    $SALT_CALL state.sls metalk8s.archives.mounted \
        saltenv="$SALTENV" test=$DRY_RUN \
        pillar="{'metalk8s': {'import': $(_list "${ARCHIVES_ADD[@]}")}}" \
        --retcode-passthrough || return
    echo "Waiting for the registry to serve archives..."
    _salt_master_exec salt-run state.orchestrate \
        metalk8s.orchestrate.archives.served \
        saltenv="$SALTENV" \
        pillar="{'orchestrate': {'versions': $versions}}" \
        test="$DRY_RUN" || return
    # Release the removed archives the OCI registry serves from the registry
    # node agents, which unmount them and delete their copy, before the next
    # steps drop them from the configuration
    echo "Releasing archives..."
    versions=$(_removed_versions "${ARCHIVES_RM[@]}") || return
    _salt_master_exec salt-run state.orchestrate \
        metalk8s.orchestrate.archives.unclaimed \
        saltenv="$SALTENV" \
        pillar="{'orchestrate': {'versions': $versions}}" \
        test="$DRY_RUN" || return
    # Configure repos
    # The minion's local mode lists the saltenvs of the archives the mount
    # step found: list them again, now that the imported ISOs have their copy
    # and the released ones have none
    $SALT_CALL state.sls metalk8s.salt.minion.local saltenv="$SALTENV" \
        test="$DRY_RUN" --retcode-passthrough || return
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
    # Unmount the legacy archives removed
    $SALT_CALL state.sls metalk8s.archives.unmounted test="$DRY_RUN" \
        --retcode-passthrough || return
}

_check_config() {
    # This call will fail if there is any invalid archive
    # configured in the bootstrap configuration file.
    $SALT_CALL metalk8s.get_archives || return
}

# Main

_set_env
[ -z "$SALTENV" ] && die "saltenv not set"

run "Check bootstrap configuration file" _check_config
run "Check archives" _check_archives
if (( ${#ARCHIVES_ADD[@]} )); then
    run "Add archives" _add_archives "${ARCHIVES_ADD[@]}"
fi
if (( ${#ARCHIVES_RM[@]} )); then
    run "Remove archives" _remove_archives "${ARCHIVES_RM[@]}"
fi
run "Configure archives" _configure_archives
