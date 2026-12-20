#!/bin/bash
# Answers "is this iOS change done?". Exits non-zero if anything fails.
#
#   ./scripts/check.sh          lint, generate the project, then a clean build and every test
#                               on the iPhone 17 Simulator; warnings in our code fail too
#   ./scripts/check.sh --fast   lint, then build and test the packages on the Mac (no Simulator)
set -euo pipefail

cd "$(dirname "$0")/.."

# Only our source folders: build/ also holds Apple's checked-out packages.
sources=(App AppTests AppUITests Extensions Packages Tools)
destination='platform=iOS Simulator,name=iPhone 17'
log=build/check.log

step() { printf '\n==> %s\n' "$1"; }
fail() { printf '\nFAILED: %s\n' "$1" >&2; exit 1; }

# Prints the Package.swift of each local package, skipping SwiftPM's .build folders.
manifests() { find Packages -name .build -prune -o -name Package.swift -print | sort; }

lint() {
    step "Lint"
    find "${sources[@]}" -name .build -prune -o -name '*.swift' -print0 \
        | xargs -0 swift format lint --strict || fail "lint (fix with: swift format --in-place <file>)"
}

# Tests are optional for a package (CLAUDE.md "Tests").
has_tests() { [[ -d "$1/Tests" ]]; }

# Xcode only builds and tests the packages project.yml lists, so a forgotten one would go unchecked.
check_every_package_is_in_the_project() {
    local manifest package name
    while IFS= read -r manifest; do
        package="$(dirname "$manifest")"
        name="$(basename "$package")"
        grep -qE "^ *- package: $name *(#.*)?$" project.yml \
            || fail "$name isn't in project.yml (add \"- package: $name\" to the BookApp target's dependencies)"
        has_tests "$package" || continue
        grep -qF "package: $name/${name}Tests" project.yml \
            || fail "$name's tests aren't in project.yml (add \"- package: $name/${name}Tests\" to the scheme)"
    done < <(manifests)
}

# Only packages that declare a macOS platform can be checked without a Simulator.
check_packages_on_mac() {
    local manifest package
    while IFS= read -r manifest; do
        package="$(dirname "$manifest")"
        if ! grep -q '\.macOS(' "$manifest"; then
            step "Skip $package (iOS only; the full check covers it)"
        elif has_tests "$package"; then
            step "Test $package on the Mac"
            swift test --package-path "$package" </dev/null || fail "tests in $package"
        else
            step "Build $package on the Mac (it has no tests)"
            swift build --package-path "$package" </dev/null || fail "build of $package"
        fi
    done < <(manifests)
}

build_and_test_on_simulator() {
    step "Generate the Xcode project"
    xcodegen generate --quiet || fail "xcodegen generate"

    # Clean, because an incremental build doesn't repeat the warnings of files it skips.
    # Our own derived data folder, so this never cleans what Xcode has open.
    step "Build and test on the iPhone 17 Simulator (log: ios/$log)"
    mkdir -p build
    if ! xcodebuild -scheme BookApp -destination "$destination" -derivedDataPath build/DerivedData \
        clean build test >"$log" 2>&1; then
        grep -E 'error:|✘|\*\* .* FAILED \*\*' "$log" | sort -u >&2 || tail -n 30 "$log" >&2
        fail "build or tests (full log: ios/$log)"
    fi

    # Every warning that names a file, except in build products and checked-out packages.
    local warnings
    warnings="$(grep -E '^/.*: warning: ' "$log" | grep -vF -e '/DerivedData/' -e '/.build/' | sort -u || true)"
    if [[ -n "$warnings" ]]; then
        printf '%s\n' "$warnings" >&2
        fail "warnings in our code"
    fi
    grep -E 'Test run with .* passed' "$log" || fail "no tests ran (full log: ios/$log)"
}

case "${1:-}" in
    "") lint; check_every_package_is_in_the_project; build_and_test_on_simulator ;;
    --fast) lint; check_every_package_is_in_the_project; check_packages_on_mac ;;
    *) echo "usage: $0 [--fast]" >&2; exit 2 ;;
esac

printf '\nAll checks passed.\n'
