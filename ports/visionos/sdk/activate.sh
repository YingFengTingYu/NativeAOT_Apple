# Source from bash or zsh. Keep the system SDK and other workloads untouched.
if [ -n "${ZSH_VERSION:-}" ]; then
    _vision_source="${(%):-%x}"
elif [ -n "${BASH_VERSION:-}" ]; then
    _vision_source="${BASH_SOURCE[0]}"
else
    echo 'Activate the visionOS SDK from bash or zsh.' >&2
    return 1
fi
_vision_root="$(CDPATH= cd -- "$(dirname -- "$_vision_source")" && pwd)" || return 1
case ":${DOTNETSDK_WORKLOAD_MANIFEST_ROOTS:-}:" in
    *":$_vision_root/manifests:"*) ;;
    *) export DOTNETSDK_WORKLOAD_MANIFEST_ROOTS="$_vision_root/manifests${DOTNETSDK_WORKLOAD_MANIFEST_ROOTS:+:$DOTNETSDK_WORKLOAD_MANIFEST_ROOTS}" ;;
esac
case ":${DOTNETSDK_WORKLOAD_PACK_ROOTS:-}:" in
    *":$_vision_root:"*) ;;
    *) export DOTNETSDK_WORKLOAD_PACK_ROOTS="$_vision_root${DOTNETSDK_WORKLOAD_PACK_ROOTS:+:$DOTNETSDK_WORKLOAD_PACK_ROOTS}" ;;
esac
unset _vision_root _vision_source
