#!/bin/bash
#
# Copyright (C) 2016 The CyanogenMod Project
# Copyright (C) 2017-2020 The LineageOS Project
#
# SPDX-License-Identifier: Apache-2.0
#

function blob_fixup() {
    case "${1}" in
        # Correct mods gid
        system/etc/permissions/com.motorola.mod.xml)
            [ "$2" = "" ] && return 0
            sed -i "s|mot_mod|oem_5020|g" "${2}"
            ;;
        system/priv-app/ModFmwkProxyService/ModFmwkProxyService.apk)
            [ "$2" = "" ] && return 0
            local device_dir="${BASH_SOURCE[0]%/*}"
            python3 "${device_dir}/fixup-mod-framework-proxy.py" \
                "${device_dir}/../../.." "$2" || return 1
            ;;
        system/priv-app/ModService/ModService.apk)
            [ "$2" = "" ] && return 0
            local device_dir="${BASH_SOURCE[0]%/*}"
            python3 "${device_dir}/fixup-mod-consent-notify.py" \
                "${device_dir}/../../.." "$2" || return 1
            ;;
        system/priv-app/ProjectorApp/ProjectorApp.apk)
            [ "$2" = "" ] && return 0
            local device_dir="${BASH_SOURCE[0]%/*}"
            python3 "${device_dir}/fixup-projector-services.py" \
                "${device_dir}/../../.." "$2" || return 1
            ;;
        vendor/lib/hw/audio.primary.foles.so)
            [ -z "$2" ] && return 0
            "${PATCHELF}" --replace-needed libtinyalsa.so libtinyalsa_foles.so "$2" &&
                "${PATCHELF}" --set-soname audio.primary.foles.so "$2" || return 1
            ;;
        vendor/lib/libtinyalsa_foles.so)
            [ -z "$2" ] && return 0
            "${PATCHELF}" --set-soname libtinyalsa_foles.so "$2" || return 1
            ;;
        vendor/lib/libmotaudioutils.so)
            [ -z "$2" ] && return 0
            # The stock library imports no symbols from this Android 10 graphics library.
            "${PATCHELF}" --remove-needed libgui_vendor.so "$2" || return 1
            ;;
        *)
            return 1
            ;;
    esac

    return 0
}

function blob_fixup_dry() {
    blob_fixup "$1" ""
}

# If we're being sourced by the common script that we called,
# stop right here. No need to go down the rabbit hole.
if [ "${BASH_SOURCE[0]}" != "${0}" ]; then
    return
fi

set -e

export DEVICE=foles
export DEVICE_COMMON=sm6150-common
export VENDOR=motorola

"./../../${VENDOR}/${DEVICE_COMMON}/extract-files.sh" "$@"

MY_DIR="${BASH_SOURCE%/*}"
if [[ ! -d "$MY_DIR" ]]; then MY_DIR="$PWD"; fi

ANDROID_ROOT="$MY_DIR"/../../..
BLOB_ROOT="$ANDROID_ROOT"/vendor/"$VENDOR"/"$DEVICE"/proprietary

# An existing checkout can still have the original pinned APK. The common
# extractor skips fixups when it reuses a pinned file.
MOD_FRAMEWORK_PROXY=system/priv-app/ModFmwkProxyService/ModFmwkProxyService.apk
if [[ -f "$BLOB_ROOT/$MOD_FRAMEWORK_PROXY" ]]; then
    blob_fixup "$MOD_FRAMEWORK_PROXY" "$BLOB_ROOT/$MOD_FRAMEWORK_PROXY"
fi

# The extractor may reuse the original pinned APK without running its fixup.
MOD_SERVICE=system/priv-app/ModService/ModService.apk
if [[ -f "$BLOB_ROOT/$MOD_SERVICE" ]]; then
    blob_fixup "$MOD_SERVICE" "$BLOB_ROOT/$MOD_SERVICE"
fi

# The extractor may reuse the original pinned APK without running its fixup.
PROJECTOR_APP=system/priv-app/ProjectorApp/ProjectorApp.apk
if [[ -f "$BLOB_ROOT/$PROJECTOR_APP" ]]; then
    blob_fixup "$PROJECTOR_APP" "$BLOB_ROOT/$PROJECTOR_APP"
fi

CAMERA_HAL="$BLOB_ROOT"/vendor/lib64/hw/com.qti.chi.override.so
sed -i "s/libhidltransport.so/qtimutex.so\x00\x00\x00\x00\x00\x00\x00\x00/" "$CAMERA_HAL"

# motorola.hardware.vibrator@1.0.so links against libhidlbase-v32.so, which was
# merged into libhidlbase.so in Android 10. Without this, fmwkwrapper's
# IntentReceiver dies with UnsatisfiedLinkError on every mod intent
# ("com.motorola.modservice.fmwkwrapper keeps stopping"). Same length, so the
# name is padded with NULs rather than shifting the string table.
MOT_VIBRATOR="$BLOB_ROOT"/system/lib64/motorola.hardware.vibrator@1.0.so
sed -i "s/libhidlbase-v32.so/libhidlbase.so\x00\x00\x00\x00/" "$MOT_VIBRATOR"
