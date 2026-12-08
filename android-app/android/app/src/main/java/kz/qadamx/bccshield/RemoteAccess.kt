package kz.qadamx.bccshield

import android.content.pm.PackageManager
import android.os.Build
import android.view.WindowManager
import com.getcapacitor.JSArray
import com.getcapacitor.JSObject
import com.getcapacitor.Plugin
import com.getcapacitor.PluginCall
import com.getcapacitor.PluginMethod
import com.getcapacitor.annotation.CapacitorPlugin
import java.util.function.Consumer

/**
 * Tells the transfer screen whether a remote-control app is installed and, where Android
 * exposes it (Android 15+), whether this app's window is being recorded or shared now.
 * Uses package visibility <queries>, never QUERY_ALL_PACKAGES. Nothing leaves the phone here:
 * the codes go only into the transfer request the client is already sending.
 */
@CapacitorPlugin(name = "RemoteAccess")
class RemoteAccess : Plugin() {
    @Volatile private var recording: Boolean? = null
    private var callback: Consumer<Int>? = null

    override fun load() {
        if (Build.VERSION.SDK_INT >= 35) {
            try {
                val listener = Consumer<Int> { state ->
                    recording = state == WindowManager.SCREEN_RECORDING_STATE_VISIBLE
                }
                val initial = activity.windowManager.addScreenRecordingCallback(activity.mainExecutor, listener)
                recording = initial == WindowManager.SCREEN_RECORDING_STATE_VISIBLE
                callback = listener
            } catch (_: SecurityException) {
                recording = null
            } catch (_: RuntimeException) {
                recording = null
            }
        }
    }

    override fun handleOnDestroy() {
        val listener = callback
        if (listener != null && Build.VERSION.SDK_INT >= 35) {
            runCatching { activity.windowManager.removeScreenRecordingCallback(listener) }
        }
        super.handleOnDestroy()
    }

    @PluginMethod
    fun check(call: PluginCall) {
        val manager = context.packageManager
        val apps = RemoteAccessApps.detect { pkg -> installed(manager, pkg) }
        val result = JSObject()
        result.put("apps", JSArray(apps))
        result.put("screenCapture", recording == true)
        result.put("captureKnown", recording != null)
        call.resolve(result)
    }

    private fun installed(manager: PackageManager, pkg: String): Boolean = try {
        if (Build.VERSION.SDK_INT >= 33) {
            manager.getPackageInfo(pkg, PackageManager.PackageInfoFlags.of(0))
        } else {
            @Suppress("DEPRECATION")
            manager.getPackageInfo(pkg, 0)
        }
        true
    } catch (_: PackageManager.NameNotFoundException) {
        false
    }
}
