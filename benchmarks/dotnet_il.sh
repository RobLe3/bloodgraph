#!/usr/bin/env bash
# Run only on the checked-in development fixtures, never on a workspace DLL.
set -euo pipefail
: "${DOTNET_ROOT:?Use an absolute .NET 8.0.416 SDK directory}"
sdk="$DOTNET_ROOT/sdk/8.0.416"
refs=("$DOTNET_ROOT"/packs/Microsoft.NETCore.App.Ref/*/ref/net8.0)
test "${#refs[@]}" = 1
ros="$sdk/Roslyn/bincore"
test -f "$ros/vbc.dll"
bench=$(cd "$(dirname "$0")" && pwd)
scratch=$(mktemp -d)
trap 'rm -rf "$scratch"' EXIT
cd "$scratch"
export DOTNET_CLI_HOME="$PWD" DOTNET_CLI_TELEMETRY_OPTOUT=1 DOTNET_NOLOGO=1
export DOTNET_GENERATE_ASPNET_CERTIFICATE=false DOTNET_ADD_GLOBAL_TOOLS_TO_PATH=false
args=(-nologo -noconfig -nostdlib -target:library -optimize- -out:Billing.dll "-r:${refs[0]}/System.Runtime.dll")
for caller in Cart Hidden; do
    sed -e 's/Billing.Fees/Billing.Rates/g' -e "s/Billing.Cart/Billing.$caller/g" \
        -e 's/BindingFlags.Static |||/BindingFlags.Static ||| BindingFlags.Instance |||/' \
        -e 's/if op = OpCodes.Call then/if op = OpCodes.Call || op = OpCodes.Callvirt then/' \
        "$bench/fsharp_inspect.fsx" > inspect.fsx
    for ext in cs vb; do
        echo "=== $caller.$ext"
        src=("$bench/../tests/fixtures/dotnet/$caller.$ext" "$bench/../tests/fixtures/dotnet/Rates.$ext")
        if [[ $ext == cs ]]; then
            "$DOTNET_ROOT/dotnet" "$ros/csc.dll" "${args[@]}" "${src[@]}"
        else
            "$DOTNET_ROOT/dotnet" "$ros/vbc.dll" "${args[@]}" "-vbruntime:${refs[0]}/Microsoft.VisualBasic.Core.dll" \
                '-define:_MYTYPE="Empty"' "${src[@]}"
        fi
        "$DOTNET_ROOT/dotnet" "$sdk/FSharp/fsi.dll" --exec inspect.fsx
    done
done
