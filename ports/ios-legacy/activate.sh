# Source from zsh or bash. Only this shell sees the private workload and templates.
if [ -n "${ZSH_VERSION:-}" ]; then
    _legacy_source="${(%):-%x}"
elif [ -n "${BASH_VERSION:-}" ]; then
    _legacy_source="${BASH_SOURCE[0]}"
else
    echo "Use bash or zsh to activate iOS Legacy." >&2
    return 1
fi
_legacy_root="$(CDPATH= cd -- "$(dirname -- "$_legacy_source")" && pwd)" || return 1
if [ -f "$_legacy_root/.ioslegacy-cli" ]; then
    export DOTNET_ROOT="$_legacy_root" DOTNET_ROOT_ARM64="$_legacy_root"
    unset IOSLEGACY_LINK_ROOT IOSLEGACY_SDK_PATH
    if [ -f "$_legacy_root/link-only/imports.json" ]; then
        export IOSLEGACY_LINK_ROOT="$_legacy_root/link-only"
    elif [ -d "$_legacy_root/iPhoneOS9.3.sdk" ]; then
        export IOSLEGACY_SDK_PATH="$_legacy_root/iPhoneOS9.3.sdk"
    else
        export IOSLEGACY_SDK_PATH="$_legacy_root/../obj/iPhoneOS9.3.sdk"
    fi
    export PATH="$_legacy_root:$PATH"
    unset DOTNETSDK_WORKLOAD_PACK_ROOTS DOTNETSDK_WORKLOAD_MANIFEST_ROOTS
else
case ":${DOTNETSDK_WORKLOAD_MANIFEST_ROOTS:-}:" in
    *":$_legacy_root/manifests:"*) ;;
    *) export DOTNETSDK_WORKLOAD_MANIFEST_ROOTS="$_legacy_root/manifests${DOTNETSDK_WORKLOAD_MANIFEST_ROOTS:+:$DOTNETSDK_WORKLOAD_MANIFEST_ROOTS}" ;;
esac
case ":${DOTNETSDK_WORKLOAD_PACK_ROOTS:-}:" in
    *":$_legacy_root:"*) ;;
    *) export DOTNETSDK_WORKLOAD_PACK_ROOTS="$_legacy_root${DOTNETSDK_WORKLOAD_PACK_ROOTS:+:$DOTNETSDK_WORKLOAD_PACK_ROOTS}" ;;
esac
fi
# Repacking in-place can leave an MSBuild server serving the previous SDK targets.
export DOTNET_CLI_USE_MSBUILD_SERVER=0
export DOTNET_CLI_HOME="$_legacy_root/cli-home" DOTNET_GENERATE_ASPNET_CERTIFICATE=false DOTNET_ADD_GLOBAL_TOOLS_TO_PATH=false
export NUGET_PACKAGES="${NUGET_PACKAGES:-$HOME/.nuget/packages}"
unset _legacy_source _legacy_root
