#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0

import shutil
import subprocess
import sys
from pathlib import Path
from tempfile import TemporaryDirectory
from zipfile import ZipFile


android_root = Path(sys.argv[1]).resolve()
apk = Path(sys.argv[2]).resolve()
java = android_root / "prebuilts/jdk/jdk11/linux-x86/bin/java"
smali_tools = android_root / "prebuilts/extract-tools/common/smali"
receiver = "com/motorola/modservice/fmwkwrapper/IntentReceiver.smali"

# These Motorola-only hooks require framework services that LineageOS lacks.
# Keep the rest of the attach, detach and display code in the original APK.
methods = {
    "invalidateMediaProfile()V": "->killMediaProfile()V",
    "acquireWakeLockThread(Landroid/content/Context;I)V": "->newWakeLock(",
}

with TemporaryDirectory() as directory:
    temp = Path(directory)
    smali = temp / "smali"
    subprocess.run(
        [java, "-jar", smali_tools / "baksmali.jar", "disassemble", "-j", "1", apk, "-o", smali],
        check=True,
    )
    source = smali / receiver
    code = source.read_text()
    changed = False
    for method, expected_call in methods.items():
        header = f".method private static {method}\n"
        start = code.index(header) + len(header)
        end = code.index(".end method", start)
        registers = 2 if method.startswith("acquire") else 0
        body = f"    .registers {registers}\n\n    return-void\n"
        if code[start:end] == body:
            continue
        if expected_call not in code[start:end]:
            raise ValueError(f"Unexpected implementation of {method}")
        code = code[:start] + body + code[end:]
        changed = True

    if changed:
        source.write_text(code)

    # A rejected battery-mode write must not kill the framework proxy.
    # Leave property permissions and the successful write path intact.
    battery_worker = source.with_name("IntentReceiver$1.smali")
    battery_code = battery_worker.read_text()
    write_mode = (
        '    const-string v1, "sys.mod.batterymode"\n\n'
        '    invoke-static {v1, v0}, Landroid/os/SystemProperties;'
        '->set(Ljava/lang/String;Ljava/lang/String;)V\n'
    )
    warning = "Could not set sys.mod.batterymode"
    if warning not in battery_code:
        if battery_code.count(write_mode) != 1:
            raise ValueError("Unexpected battery mode property write")
        guarded_write = f'''    :try_start_battery_mode
{write_mode}    :try_end_battery_mode
    .catch Ljava/lang/RuntimeException; {{:try_start_battery_mode .. :try_end_battery_mode}} :catch_battery_mode

    goto :battery_mode_written

    :catch_battery_mode
    move-exception v2

    const-string v0, "fwkintentreceiver"

    const-string v1, "{warning}"

    invoke-static {{v0, v1, v2}}, Landroid/util/Log;->w(Ljava/lang/String;Ljava/lang/String;Ljava/lang/Throwable;)I

    return-void

    :battery_mode_written
'''
        battery_worker.write_text(battery_code.replace(write_mode, guarded_write, 1))
        changed = True

    if changed:
        dex = temp / "classes.dex"
        subprocess.run(
            [java, "-jar", smali_tools / "smali.jar", "assemble", "-j", "1",
             "-o", dex, *sorted(smali.rglob("*.smali"))],
            check=True,
        )
        fixed_apk = temp / apk.name
        with ZipFile(apk) as original, ZipFile(fixed_apk, "w") as fixed:
            for entry in original.infolist():
                data = dex.read_bytes() if entry.filename == "classes.dex" else original.read(entry)
                fixed.writestr(entry, data)
        shutil.copyfile(fixed_apk, apk)
