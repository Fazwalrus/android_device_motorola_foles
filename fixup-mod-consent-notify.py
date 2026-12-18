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
provider = "com/motorola/modservice/ModContentProvider.smali"
original = """    const/4 v2, 0x0

    invoke-virtual {v1, p1, v2}, Landroid/content/ContentResolver;->notifyChange(Landroid/net/Uri;Landroid/database/ContentObserver;)V
"""
# Preserve NOTIFY_SYNC_TO_NETWORK (0x1) from the two-argument overload.
# Request NOTIFY_NO_DELAY (0x8000) only for a successful Mod consent update.
patched = """    const/4 v3, 0x1

    sget-object v2, Lcom/motorola/mod/ModContract;->CONTENT_URI_MOD:Landroid/net/Uri;

    invoke-virtual {v2, p1}, Landroid/net/Uri;->equals(Ljava/lang/Object;)Z

    move-result v2

    if-eqz v2, :notify_mod_provider

    const-string v2, "has_user_consent"

    invoke-virtual {p2, v2}, Landroid/content/ContentValues;->containsKey(Ljava/lang/String;)Z

    move-result v2

    if-eqz v2, :notify_mod_provider

    const v3, 0x8001

    :notify_mod_provider
    const/4 v2, 0x0

    invoke-virtual {v1, p1, v2, v3}, Landroid/content/ContentResolver;->notifyChange(Landroid/net/Uri;Landroid/database/ContentObserver;I)V
"""

with TemporaryDirectory() as directory:
    temp = Path(directory)
    smali = temp / "smali"
    subprocess.run(
        [java, "-jar", smali_tools / "baksmali.jar", "disassemble", "-j", "1", apk, "-o", smali],
        check=True,
    )
    source = smali / provider
    code = source.read_text()
    start = code.index(".method public update(Landroid/net/Uri;")
    end = code.index(".end method", start)
    method = code[start:end]
    # Baksmali assigns address-based labels when disassembling a fixed APK.
    patched_pattern = re.escape(patched).replace(
        re.escape(":notify_mod_provider"), r":(?:notify_mod_provider|cond_[0-9a-f]+)"
    )
    consent_changed = not re.search(patched_pattern, method)
    if consent_changed:
        if method.count(original) != 1 or "    .registers 9\n" not in method:
            raise ValueError("Unexpected ModContentProvider.update implementation")
        source.write_text(code[:start] + method.replace(original, patched) + code[end:])

    service = smali / "com/motorola/modservice/ui/BatteryMonitorService.smali"
    listener = service.with_name("BatteryMonitorService$3.smali")
    service_code = service.read_text()
    listener_code = listener.read_text()
    read_preference = '''    const-string v5, "power_sharing"

    .line 337
    invoke-interface {v4, v5, v1}, Landroid/content/SharedPreferences;->getBoolean(Ljava/lang/String;Z)Z

    move-result v4
'''
    sync = ('    invoke-static {v4}, Lcom/motorola/modservice/ui/BatteryMonitorService;'
            '->updatePowerSharing(Z)V')
    setter = '''
.method static updatePowerSharing(Z)V
    .registers 1

    sput-boolean p0, Lcom/motorola/modservice/ui/BatteryMonitorService;->k:Z

    return-void
.end method
'''
    # The supplemental-battery path caches Power sharing on attach. Refresh
    # that cache in the existing listener before it re-evaluates charging.
    sharing_changed = service_code.count(setter) == 0 and sync not in listener_code
    if sharing_changed:
        if (listener_code.count(read_preference) != 1
                or ".field private static k:Z" not in service_code
                or "updatePowerSharing" in service_code):
            raise ValueError("Unexpected Moto Mods Power sharing implementation")
        service.write_text(service_code + setter)
        listener.write_text(listener_code.replace(
            read_preference, read_preference + "\n" + sync + "\n", 1
        ))
    elif service_code.count(setter) != 1 or listener_code.count(sync) != 1:
        raise ValueError("Incomplete Moto Mods Power sharing fixup")

    if not consent_changed and not sharing_changed:
        sys.exit(0)

    dex = temp / "classes.dex"
    subprocess.run(
        [java, "-jar", smali_tools / "smali.jar", "assemble", "-j", "1", "-o", dex, smali],
        check=True,
    )
    fixed_apk = temp / apk.name
    with ZipFile(apk) as before, ZipFile(fixed_apk, "w") as after:
        for entry in before.infolist():
            if entry.filename == "classes.dex":
                data = dex.read_bytes()
            else:
                data = before.read(entry)
            after.writestr(entry, data)
    shutil.copyfile(fixed_apk, apk)
