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
if [ -f "$_vision_root/.nativeaot-visionos-cli" ]; then
    if [ -n "${DOTNETSDK_WORKLOAD_MANIFEST_ROOTS:-}${DOTNETSDK_WORKLOAD_PACK_ROOTS:-}" ]; then
        echo 'Use a fresh shell without workload root overrides for this private CLI.' >&2
        unset _vision_root _vision_source
        return 1
    fi
    export DOTNET_ROOT="$_vision_root" DOTNET_ROOT_ARM64="$_vision_root"
    # A new CLI home should not perform unrelated first-run machine setup.
    export DOTNET_GENERATE_ASPNET_CERTIFICATE=false DOTNET_ADD_GLOBAL_TOOLS_TO_PATH=false
    export DOTNET_CLI_HOME="$_vision_root/cli-home"
    export VISIONOS_WORKLOAD_FEED="$_vision_root/feed"
    case ":$PATH:" in
        *":$_vision_root:"*) ;;
        *) export PATH="$_vision_root:$PATH" ;;
    esac
    unset _vision_root _vision_source
    return 0
fi
case ":${DOTNETSDK_WORKLOAD_MANIFEST_ROOTS:-}:" in
    *":$_vision_root/manifests:"*) ;;
    *) export DOTNETSDK_WORKLOAD_MANIFEST_ROOTS="$_vision_root/manifests${DOTNETSDK_WORKLOAD_MANIFEST_ROOTS:+:$DOTNETSDK_WORKLOAD_MANIFEST_ROOTS}" ;;
esac
case ":${DOTNETSDK_WORKLOAD_PACK_ROOTS:-}:" in
    *":$_vision_root:"*) ;;
    *) export DOTNETSDK_WORKLOAD_PACK_ROOTS="$_vision_root${DOTNETSDK_WORKLOAD_PACK_ROOTS:+:$DOTNETSDK_WORKLOAD_PACK_ROOTS}" ;;
esac
unset _vision_root _vision_source
