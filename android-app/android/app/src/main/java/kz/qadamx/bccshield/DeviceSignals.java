package kz.qadamx.bccshield;

import android.content.Context;
import android.content.pm.PackageManager;
import android.hardware.display.DisplayManager;
import com.getcapacitor.JSArray;
import com.getcapacitor.JSObject;
import com.getcapacitor.Plugin;
import com.getcapacitor.PluginCall;
import com.getcapacitor.PluginMethod;
import com.getcapacitor.annotation.CapacitorPlugin;

/**
 * Reports which known remote-control apps are installed and whether the screen is mirrored to
 * another display. Only these named packages are visible (see queries in the manifest); no other
 * app list is read. A recorder that uses a private virtual display is not detected.
 */
@CapacitorPlugin(name = "DeviceSignals")
public class DeviceSignals extends Plugin {
    private static final String[][] REMOTE = {
        {"anydesk", "com.anydesk.anydeskandroid"},
        {"rustdesk", "com.carriez.flutter_hbb"},
        {"teamviewer", "com.teamviewer.teamviewer.market.mobile"},
        {"quicksupport", "com.teamviewer.quicksupport.market"},
    };

    @PluginMethod public void read(PluginCall call) {
        PackageManager packages = getContext().getPackageManager();
        JSArray apps = new JSArray();
        for (String[] app : REMOTE) {
            try {
                packages.getPackageInfo(app[1], 0);
                apps.put(app[0]);
            } catch (PackageManager.NameNotFoundException absent) {
                // Not installed.
            }
        }
        DisplayManager displays = (DisplayManager) getContext().getSystemService(Context.DISPLAY_SERVICE);
        JSObject result = new JSObject();
        result.put("remote_access_apps", apps);
        result.put("screen_share_active",
            displays.getDisplays(DisplayManager.DISPLAY_CATEGORY_PRESENTATION).length > 0);
        call.resolve(result);
    }
}
