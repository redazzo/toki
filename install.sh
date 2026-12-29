#!/bin/sh
# Installs toki as a uv tool with only the packages this machine needs.
#
#   curl -LsSf https://raw.githubusercontent.com/redazzo/toki/main/install.sh | sh
#   sh install.sh [--local | --remote] [--gpu | --cpu] [--ref REF] [--dry-run]
#
# It settles two things, then runs one `uv tool install`:
#
#   Where the embedding model runs. --local: on this machine, so no code leaves it; this
#   installs torch and transformers. --remote: at a hosted service a repository's config
#   names; this installs neither (about 130 MB in all). Without either option it asks, and
#   where it cannot ask (no terminal, as in CI or a coding session) it keeps what a toki
#   already installed was installed for, else takes --local.
#
#   Which torch, for --local on Linux. --gpu: torch's default build, which bundles the
#   CUDA libraries (about 5.5 GB in all). --cpu: the CPU-only build (about 1.1 GB). Without
#   either option it looks for an NVIDIA card (a working `nvidia-smi`, or the driver under
#   /proc) and says what it found; over a toki that already has a torch it keeps that
#   build. Off Linux, torch has one build and the option is ignored.
#
# --ref REF installs a tag, branch or commit in place of the main branch (not v0.11.0 or an
# older tag, whose package had another name: the install guide has their command); without
# it, a toki pinned by an earlier --ref stays on that pin. --dry-run prints
# the command and runs nothing. TOKI_MODELS (local or remote) and TOKI_TORCH (gpu or cpu)
# give the same answers as the options, which win over them.
#
# Run it again to upgrade toki, or to change either answer.

set -eu

REPO=https://github.com/redazzo/toki

models=${TOKI_MODELS:-}
torch=${TOKI_TORCH:-}
ref=
dry_run=

fail() {
    echo "install.sh: $1" >&2
    exit 2
}

while [ $# -gt 0 ]; do
    case "$1" in
        --local) models=local ;;
        --remote) models=remote ;;
        --gpu) torch=gpu ;;
        --cpu) torch=cpu ;;
        --ref)
            [ $# -ge 2 ] || fail "--ref needs a tag, branch or commit: give one, as in --ref main"
            ref=$2
            shift
            ;;
        --dry-run) dry_run=1 ;;
        -h | --help)
            # Piped from curl there is no file to read the header from.
            if [ -f "$0" ]; then
                sed -n '2,/^$/s/^# \{0,1\}//p' "$0"
            else
                echo "The options are at the top of $REPO/blob/main/install.sh"
            fi
            exit 0
            ;;
        *) fail "unknown option $1: run it with --help to see the options" ;;
    esac
    shift
done

case "$models" in
    local | remote | "") ;;
    *) fail "TOKI_MODELS is '$models': set it to local or remote" ;;
esac
case "$torch" in
    gpu | cpu | "") ;;
    *) fail "TOKI_TORCH is '$torch': set it to gpu or cpu" ;;
esac

if [ -z "$dry_run" ] && ! command -v uv >/dev/null 2>&1; then
    fail "uv is not installed: install it (https://docs.astral.sh/uv/), then run this again"
fi

# Whether a person can answer. The script's own input may be the pipe from curl, so it asks
# on the terminal, and only when its output goes to one: a coding session's shell can have a
# terminal that nobody reads.
can_ask() {
    [ -t 1 ] && (: </dev/tty) 2>/dev/null
}

# The answers an earlier run of this script gave, which an upgrade keeps where nobody gives
# one: `local gpu`, `local cpu` or `remote`, by the extra in the receipt uv wrote when the
# install finished. Nothing when there is no finished toki, or one installed with no extra
# (the plain command of older guides): nobody chose a hosted model there.
receipt_of_toki() {
    receipt=$(uv tool dir 2>/dev/null) || return 1
    receipt=$receipt/toki-check/uv-receipt.toml
    [ -f "$receipt" ]
}
installed_for() {
    receipt_of_toki || return 0
    case "$(grep extras "$receipt")" in
        *'"local-cpu"'*) echo "local cpu" ;;
        *'"local"'*) echo "local gpu" ;;
        *'"hosted"'*) echo remote ;;
    esac
}
# The tag, branch or commit the toki here is pinned to, from the same receipt (`?rev=` on
# its git address, a `/` written `%2F`), or nothing.
installed_ref() {
    receipt_of_toki || return 0
    sed -n 's/.*git = "[^"]*?rev=\([^"&]*\).*/\1/p' "$receipt" | sed 's|%2F|/|g'
}
# A toki from v0.11.0 or older is another package, `toki`, with the same command: uv would
# stop at "Executable already exists".
if old=$(uv tool dir 2>/dev/null) && [ -f "$old/toki/uv-receipt.toml" ]; then
    fail "a toki from v0.11.0 or older is installed under its old package name: remove it with \`uv tool uninstall toki\`, then run this again (its indexes and saved runs stay)"
fi
installed=$(installed_for)
before=${installed%% *}

if [ -z "$models" ]; then
    if can_ask; then
        default=1
        [ "$before" = remote ] && default=2
        echo "Where should toki's embedding model run?"
        echo "  1) On this machine: no code leaves it. Installs torch and transformers."
        echo "  2) At a hosted service your config names: code goes there. A small install."
        printf "Choose 1 or 2 [%s]: " "$default"
        read -r answer </dev/tty || answer=
        case "${answer:-$default}" in
            1) models=local ;;
            2) models=remote ;;
            *) fail "'$answer' is neither 1 nor 2: run it again, or give --local or --remote" ;;
        esac
    elif [ -n "$before" ]; then
        models=$before
        case "$models" in
            local) other=remote ;;
            *) other=local ;;
        esac
        echo "No terminal to ask on: keeping the $models models the toki here was installed for (--$other changes that)."
    else
        models=local
        echo "No terminal to ask on: installing for local models (--remote installs without them)."
    fi
fi

has_nvidia() {
    nvidia-smi -L >/dev/null 2>&1 || [ -e /proc/driver/nvidia/version ]
}

extra=local
if [ "$models" = local ] && [ "$(uname -s)" = Linux ]; then
    if [ -z "$torch" ] && [ "$installed" != "${installed#local }" ]; then
        torch=${installed#local }
        echo "Keeping the torch build the toki here has: $torch (--gpu or --cpu changes it)."
    elif [ -z "$torch" ]; then
        if has_nvidia; then
            torch=gpu
            echo "Found an NVIDIA card: installing torch with CUDA (--cpu installs without it)."
        else
            torch=cpu
            echo "Found no NVIDIA card: installing the CPU-only torch (--gpu installs CUDA's)."
        fi
    fi
    # The `local-cpu` extra takes torch alone from PyTorch's CPU index (pyproject.toml).
    [ "$torch" = cpu ] && extra=local-cpu
fi

if [ -z "$ref" ]; then
    ref=$(installed_ref)
    [ -n "$ref" ] && echo "Keeping the toki here on $ref, which it is pinned to (--ref main leaves the pin)."
fi
source="git+$REPO${ref:+@$ref}"
if [ "$models" = local ]; then
    requirement="toki-check[$extra] @ $source"
else
    # An extra that adds no package: it records the choice in uv's receipt.
    requirement="toki-check[hosted] @ $source"
fi

# --reinstall-package: fetches the branch and builds toki again, so the same command
# upgrades, and the other packages come from uv's cache.
set -- uv tool install --reinstall-package toki-check
# And torch again, so that a change between --gpu and --cpu swaps the build in place.
[ "$models" = local ] && set -- "$@" --reinstall-package torch
set -- "$@" "$requirement"

echo "Running: $*"
[ -n "$dry_run" ] && exit 0
"$@"

echo
if [ "$models" = remote ]; then
    echo "Installed without local models. In each repository, run \`toki setup\`, then name"
    echo "the hosted model in its .toki/config.toml: a version of its own, embedding_url,"
    echo "embedding_model, embedding_key_env, and embedding_instruction = \"\". The example"
    echo "to copy: https://redazzo.github.io/toki/configuration/#hosted-embeddings"
else
    echo "Installed. In each repository, run \`toki setup\`, then \`toki check\`."
    # ADR-0048: with this torch build, toki's default config is the smaller model's. A toki
    # pinned to an earlier tag or commit may not have it, so only an install of the main
    # branch (no ref, or --ref main) is told.
    if [ "$extra" = local-cpu ] && { [ -z "$ref" ] || [ "$ref" = main ]; }; then
        echo "With the CPU-only torch, toki uses the config v6-cpu by default: a smaller model"
        echo "that indexes faster without a GPU. \`toki setup\` writes it into a repository's"
        echo "config, for everyone who uses that repository (--config v6 chooses the larger one)."
    fi
fi
