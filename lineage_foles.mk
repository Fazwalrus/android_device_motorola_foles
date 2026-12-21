#
# Copyright (C) 2017-2020 The LineageOS Project
#
# Licensed under the Apache License, Version 2.0 (the "License");
# you may not use this file except in compliance with the License.
# You may obtain a copy of the License at
#
#      http://www.apache.org/licenses/LICENSE-2.0
#
# Unless required by applicable law or agreed to in writing, software
# distributed under the License is distributed on an "AS IS" BASIS,
# WITHOUT WARRANTIES OR CONDITIONS OF ANY KIND, either express or implied.
# See the License for the specific language governing permissions and
# limitations under the License.
#

# Inherit from those products. Most specific first.
$(call inherit-product, $(SRC_TARGET_DIR)/product/core_64_bit.mk)
$(call inherit-product, $(SRC_TARGET_DIR)/product/full_base_telephony.mk)

# Inherit from foles device
$(call inherit-product, device/motorola/foles/device.mk)

# Inherit some common Lineage stuff.
$(call inherit-product, vendor/lineage/config/common_full_phone.mk)

# Device identifier. This must come after all inclusions.
PRODUCT_NAME := lineage_foles
PRODUCT_DEVICE := foles
PRODUCT_BRAND := motorola
PRODUCT_MODEL := Moto Z4
PRODUCT_MANUFACTURER := motorola

PRODUCT_AAPT_CONFIG := xxxhdpi
PRODUCT_AAPT_PREF_CONFIG := xxxhdpi

# Boot animation
TARGET_SCREEN_HEIGHT := 2340
TARGET_SCREEN_WIDTH := 1080

# Build info
#
# Must match the firmware the blobs were extracted from: QPFS30.130-15-11-15,
# build 6c4ce. This was previously -5/dfd59, left over from an older bringup.
# That is not cosmetic - -5 ships baseband M6150_07.11.04.16R while -15 ships
# M6150_19.24.04.61R, a different modem generation, so the old value advertised
# a firmware requirement that would have left users mismatched.
ifneq ($(TARGET_BUILD_VARIANT),userdebug)
BUILD_FINGERPRINT := "motorola/foles/foles:10/QPFS30.130-15-11-15/6c4ce:user/release-keys"
PRODUCT_BUILD_PROP_OVERRIDES += \
    PRODUCT_NAME=foles_retail \
    PRIVATE_BUILD_DESC="foles-user 10 QPFS30.130-15-11-15 6c4ce release-keys"
endif

PRODUCT_GMS_CLIENTID_BASE := android-motorola
