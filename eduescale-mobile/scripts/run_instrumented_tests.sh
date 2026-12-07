#!/bin/sh
set -eu

for edition in completa lite; do
    if [ "$edition" = completa ]; then
        package=pe.eduescale.mobile
    else
        package=pe.eduescale.mobile.lite
    fi
    adb install -r "eduescale-mobile/dist/EduEscale-${edition}-debug.apk"
    adb install -r "eduescale-mobile/dist/EduEscale-${edition}-debug-androidTest.apk"
    # Deliver pending broadcasts with the production Hilt application before instrumentation.
    adb shell am start -W -n "$package/pe.eduescale.mobile.MainActivity"
    adb shell am wait-for-broadcast-idle
    output=$(adb shell am instrument -w "$package.test/pe.eduescale.mobile.HiltTestRunner")
    echo "$output"
    echo "$output" | grep -Eq '^OK \([1-9][0-9]* tests?\)'
done
