package kz.qadamx.bccshield;

import android.accessibilityservice.AccessibilityServiceInfo;
import android.content.Context;
import android.content.pm.PackageManager;
import android.hardware.display.DisplayManager;
import android.os.Build;
import android.view.WindowManager;
import android.view.accessibility.AccessibilityManager;
import com.getcapacitor.JSArray;
import com.getcapacitor.JSObject;
import com.getcapacitor.Plugin;
import com.getcapacitor.PluginCall;
import com.getcapacitor.PluginMethod;
import com.getcapacitor.annotation.CapacitorPlugin;
import java.util.List;
import java.util.function.Consumer;

/**
 * Reports which known remote-control apps are installed and whether someone is watching or
 * controlling the screen right now. Only these named packages are visible (see queries in the
 * manifest); no other app list is read.
 *
 * "Active" means one of:
 *  - Android 15+: the system says this app's window is being recorded (RustDesk, AnyDesk and
 *    TeamViewer all capture the screen through MediaProjection, which counts as recording);
 *  - the screen is mirrored to a presentation display;
 *  - Android 14 and older (no recording signal): the accessibility service of a known
 *    remote-control app is enabled, which is what lets it press buttons for the user.
 * The app is told about changes through the "remoteSession" event.
 */
@CapacitorPlugin(name = "DeviceSignals")
public class DeviceSignals extends Plugin {
    private static final String[][] REMOTE = {
        {"anydesk", "com.anydesk.anydeskandroid"},
        {"rustdesk", "com.carriez.flutter_hbb"},
        {"teamviewer", "com.teamviewer.teamviewer.market.mobile"},
        {"quicksupport", "com.teamviewer.quicksupport.market"},
    };
    private static final int API_RECORDING = 35;

    private volatile boolean recorded = false;
    private Consumer<Integer> recordingCallback;
    private boolean lastActive = false;

    @Override
    public void load() {
        if (Build.VERSION.SDK_INT < API_RECORDING || getActivity() == null) return;
        try {
            WindowManager windows = getActivity().getWindowManager();
            recordingCallback = state -> {
                recorded = state == WindowManager.SCREEN_RECORDING_STATE_VISIBLE;
                announce();
            };
            int initial = windows.addScreenRecordingCallback(getContext().getMainExecutor(), recordingCallback);
            recorded = initial == WindowManager.SCREEN_RECORDING_STATE_VISIBLE;
        } catch (RuntimeException unavailable) {
            // Missing permission or an OEM build without the API: fall back to the other signals.
            recordingCallback = null;
        }
    }

    @Override
    protected void handleOnDestroy() {
        if (recordingCallback != null && Build.VERSION.SDK_INT >= API_RECORDING && getActivity() != null) {
            try {
                getActivity().getWindowManager().removeScreenRecordingCallback(recordingCallback);
            } catch (RuntimeException ignored) {
                // Already gone.
            }
        }
        super.handleOnDestroy();
    }

    @Override
    protected void handleOnResume() {
        super.handleOnResume();
        announce();
    }

    private boolean installed(PackageManager packages, String name) {
        try {
            packages.getPackageInfo(name, 0);
            return true;
        } catch (PackageManager.NameNotFoundException absent) {
            return false;
        }
    }

    private boolean mirrored() {
        DisplayManager displays = (DisplayManager) getContext().getSystemService(Context.DISPLAY_SERVICE);
        return displays != null && displays.getDisplays(DisplayManager.DISPLAY_CATEGORY_PRESENTATION).length > 0;
    }

    private boolean remoteInputEnabled() {
        AccessibilityManager manager =
            (AccessibilityManager) getContext().getSystemService(Context.ACCESSIBILITY_SERVICE);
        if (manager == null) return false;
        List<AccessibilityServiceInfo> enabled =
            manager.getEnabledAccessibilityServiceList(AccessibilityServiceInfo.FEEDBACK_ALL_MASK);
        for (AccessibilityServiceInfo info : enabled) {
            if (info.getResolveInfo() == null || info.getResolveInfo().serviceInfo == null) continue;
            String owner = info.getResolveInfo().serviceInfo.packageName;
            for (String[] app : REMOTE) {
                if (app[1].equals(owner)) return true;
            }
        }
        return false;
    }

    private boolean active() {
        if (recordingCallback != null) return recorded || mirrored();
        return mirrored() || remoteInputEnabled();
    }

    private void announce() {
        boolean now;
        try {
            now = active();
        } catch (RuntimeException unreadable) {
            return;
        }
        if (now == lastActive) return;
        lastActive = now;
        JSObject change = new JSObject();
        change.put("screen_share_active", now);
        notifyListeners("remoteSession", change);
    }

    @PluginMethod public void read(PluginCall call) {
        PackageManager packages = getContext().getPackageManager();
        JSArray apps = new JSArray();
        for (String[] app : REMOTE) {
            if (installed(packages, app[1])) apps.put(app[0]);
        }
        boolean now = active();
        lastActive = now;
        JSObject result = new JSObject();
        result.put("remote_access_apps", apps);
        result.put("screen_share_active", now);
        call.resolve(result);
    }
}
