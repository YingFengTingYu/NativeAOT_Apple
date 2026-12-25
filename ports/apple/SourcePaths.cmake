# Keep local checkout paths out of debug information and __FILE__ strings.
get_filename_component(apple_runtime_root "${CMAKE_CURRENT_LIST_DIR}/../.." ABSOLUTE)
add_compile_options("-ffile-prefix-map=${apple_runtime_root}=/_/NativeAOT_Apple")
# Swift objects compiled by custom commands do not inherit Clang options.
set(APPLE_RUNTIME_SWIFT_PREFIX_MAP -debug-prefix-map "${apple_runtime_root}=/_/NativeAOT_Apple")
