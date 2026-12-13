// SPDX-License-Identifier: Apache-2.0

package org.lineageos.foles.input;

import android.Manifest;
import android.content.Context;
import android.content.Intent;
import android.os.UserHandle;
import android.view.InputDevice;
import android.view.KeyEvent;

import com.android.internal.os.DeviceKeyHandler;

public final class FolesDeviceKeyHandler implements DeviceKeyHandler {
    private static final int MOTOROLA_VENDOR_ID = 0x22b8;
    private static final int RED_CARPET_PRODUCT_ID = 0xffff;
    private static final int RED_CARPET_LAUNCH_SCAN_CODE = 535;

    private final Context mContext;

    public FolesDeviceKeyHandler(Context context) {
        mContext = context;
    }

    @Override
    public KeyEvent handleKeyEvent(KeyEvent event) {
        if (event.getKeyCode() != KeyEvent.KEYCODE_CAMERA
                || event.getScanCode() != RED_CARPET_LAUNCH_SCAN_CODE
                || (event.getFlags() & KeyEvent.FLAG_FROM_SYSTEM) == 0) {
            return event;
        }

        InputDevice device = event.getDevice();
        if (device == null || device.isExternal() || device.getVendorId() != MOTOROLA_VENDOR_ID
                || device.getProductId() != RED_CARPET_PRODUCT_ID) {
            return event;
        }

        // Red Carpet sends separate pulses for the shutter and its launch action.
        if (event.getAction() == KeyEvent.ACTION_DOWN && event.getRepeatCount() == 0
                && !event.isCanceled()) {
            Intent intent = new Intent(lineageos.content.Intent.ACTION_SCREEN_CAMERA_GESTURE);
            mContext.sendBroadcastAsUser(intent, UserHandle.CURRENT,
                    Manifest.permission.STATUS_BAR_SERVICE);
        }
        return null;
    }
}
