package kz.qadamx.bccshield;

import android.os.Bundle;
import com.getcapacitor.BridgeActivity;

public class MainActivity extends BridgeActivity {
    @Override public void onCreate(Bundle state) {
        registerPlugin(DeviceSignals.class);
        registerPlugin(DeviceVault.class);
        registerPlugin(PacketPrinter.class);
        registerPlugin(ShareInbox.class);
        super.onCreate(state);
    }
}
