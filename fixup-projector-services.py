#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0

import re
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
app_path = "com/motorola/projectormod"

# The app starts and promotes both services together on Android 8 and 9.
# Keep the lower API guard and use the same foreground path on later releases.
methods = {
    "app/Utils.smali": (
        "startService(Landroid/content/Context;Landroid/content/Intent;)V",
        "v0", "v1", "startForegroundService(",
    ),
    "checkin/CheckinService.smali": ("onCreate()V", "v0", "v1", "startForeground("),
    "service/ModuleService.smali": (
        "onStartCommand(Landroid/content/Intent;II)I", "v5", "v6", "startForeground(",
    ),
}
notification_method = "getNotification(Landroid/content/Context;)Landroid/app/Notification;"
build_notification = (
    "    invoke-virtual {v4}, Landroid/app/Notification$Builder;"
    "->build()Landroid/app/Notification;\n"
)
configure_notification = (
    "    const v5, 0x7f02005b\n\n"  # Existing projector notification drawable.
    "    invoke-virtual {v4, v5}, Landroid/app/Notification$Builder;"
    "->setSmallIcon(I)Landroid/app/Notification$Builder;\n\n"
    "    const v5, 0x7f07001b\n\n"  # Existing Projector app label.
    "    invoke-virtual {p0, v5}, Landroid/content/Context;->getText(I)Ljava/lang/CharSequence;\n\n"
    "    move-result-object v5\n\n"
    "    invoke-virtual {v4, v5}, Landroid/app/Notification$Builder;"
    "->setContentTitle(Ljava/lang/CharSequence;)Landroid/app/Notification$Builder;\n\n"
)


def method_range(code, signature):
    match = re.search(r"^\.method .* " + re.escape(signature) + r"$", code, re.MULTILINE)
    if match is None:
        raise ValueError(f"Missing {signature}")
    return match.end(), code.index(".end method", match.end())


with TemporaryDirectory() as directory:
    temp = Path(directory)
    smali = temp / "smali"
    subprocess.run(
        [java, "-jar", smali_tools / "baksmali.jar", "disassemble", "-j", "1", apk, "-o", smali],
        check=True,
    )
    changed = False
    for filename, (signature, sdk, limit, foreground_call) in methods.items():
        source = smali / app_path / filename
        code = source.read_text()
        start, end = method_range(code, signature)
        body = code[start:end]
        lower_bound = (
            f"    sget {limit}, L{app_path}/app/Utils;->ANDROID_O:I\n\n"
            f"    if-lt {sdk}, {limit}, :"
        )
        if lower_bound not in body or body.count("->" + foreground_call) != 1:
            raise ValueError(f"Unexpected foreground service path in {signature}")
        upper_bound = (
            f"    sget {sdk}, Landroid/os/Build$VERSION;->SDK_INT:I\n\n"
            f"    sget {limit}, L{app_path}/app/Utils;->ANDROID_P:I\n\n"
        )
        if "->ANDROID_P:I" not in body:
            continue
        gate = re.compile(re.escape(upper_bound) + rf"    if-gt {sdk}, {limit}, :cond_[0-9a-f]+\n\n")
        updated_body, count = gate.subn("", body)
        if count != 1:
            raise ValueError(f"Unexpected upper API guard in {signature}")
        source.write_text(code[:start] + updated_body + code[end:])
        changed = True

    utils = smali / app_path / "app/Utils.smali"
    code = utils.read_text()
    start, end = method_range(code, notification_method)
    body = code[start:end]
    if configure_notification not in body:
        if body.count(build_notification) != 1 or "->setSmallIcon(" in body:
            raise ValueError("Unexpected projector foreground notification")
        utils.write_text(code[:start] + body.replace(
            build_notification, configure_notification + build_notification
        ) + code[end:])
        changed = True
    if not changed:
        sys.exit(0)

    dex = temp / "classes.dex"
    subprocess.run(
        [java, "-jar", smali_tools / "smali.jar", "assemble", "-j", "1", "-o", dex, smali],
        check=True,
    )
    fixed_apk = temp / apk.name
    with ZipFile(apk) as original, ZipFile(fixed_apk, "w") as fixed:
        for entry in original.infolist():
            data = dex.read_bytes() if entry.filename == "classes.dex" else original.read(entry)
            fixed.writestr(entry, data)
    shutil.copyfile(fixed_apk, apk)
