package kz.qadamx.bccshield;

import android.content.Intent;
import android.graphics.Bitmap;
import android.graphics.BitmapFactory;
import android.net.Uri;
import android.util.Base64;
import com.getcapacitor.JSObject;
import com.getcapacitor.Plugin;
import com.getcapacitor.PluginCall;
import com.getcapacitor.PluginMethod;
import com.getcapacitor.annotation.CapacitorPlugin;
import java.io.ByteArrayOutputStream;
import java.io.IOException;
import java.io.InputStream;

/**
 * Receives text, links and screenshots shared from WhatsApp, Telegram or any other app
 * (ACTION_SEND) and hands them to the message check. Nothing is uploaded here: the web layer
 * reads the shared text, or recognises the screenshot on the device, and runs the same check
 * as the manual "Check a message" screen.
 */
@CapacitorPlugin(name = "ShareInbox")
public class ShareInbox extends Plugin {
    static final int MAX_TEXT = 2000;
    static final int MAX_IMAGE_BYTES = 8 * 1024 * 1024;
    static final int MAX_SIDE = 1800;
    private JSObject pending;

    @Override public void load() {
        pending = read(getActivity().getIntent());
        if (pending != null) getActivity().setIntent(new Intent(Intent.ACTION_MAIN));
    }

    @Override protected void handleOnNewIntent(Intent intent) {
        super.handleOnNewIntent(intent);
        JSObject shared = read(intent);
        if (shared == null) return;
        pending = shared;
        notifyListeners("shared", new JSObject(), true);
    }

    /** Returns the latest shared item once, then forgets it. */
    @PluginMethod public void take(PluginCall call) {
        JSObject result = new JSObject();
        if (pending != null) result.put("item", pending);
        pending = null;
        call.resolve(result);
    }

    private JSObject read(Intent intent) {
        if (intent == null || !Intent.ACTION_SEND.equals(intent.getAction())) return null;
        String type = intent.getType() == null ? "" : intent.getType();
        try {
            if (type.startsWith("image/")) {
                Uri uri = intent.getParcelableExtra(Intent.EXTRA_STREAM);
                String image = uri == null ? null : jpeg(uri);
                if (image == null) return null;
                JSObject item = new JSObject();
                item.put("kind", "image");
                item.put("mime", "image/jpeg");
                item.put("data", image);
                return item;
            }
            CharSequence text = intent.getCharSequenceExtra(Intent.EXTRA_TEXT);
            CharSequence subject = intent.getCharSequenceExtra(Intent.EXTRA_SUBJECT);
            String body = (subject != null && text != null && !text.toString().contains(subject))
                ? subject + "\n" + text : text == null ? "" : text.toString();
            body = body.trim();
            if (body.isEmpty()) return null;
            JSObject item = new JSObject();
            item.put("kind", "text");
            item.put("text", body.length() > MAX_TEXT ? body.substring(0, MAX_TEXT) : body);
            return item;
        } catch (SecurityException | IOException | OutOfMemoryError ignored) {
            return null;
        }
    }

    /** Decodes the shared picture with bounded memory and re-encodes it as a JPEG for the on-device OCR. */
    private String jpeg(Uri uri) throws IOException {
        BitmapFactory.Options bounds = new BitmapFactory.Options();
        bounds.inJustDecodeBounds = true;
        try (InputStream in = getContext().getContentResolver().openInputStream(uri)) {
            if (in == null) return null;
            BitmapFactory.decodeStream(in, null, bounds);
        }
        if (bounds.outWidth <= 0 || bounds.outHeight <= 0) return null;
        if ((long) bounds.outWidth * bounds.outHeight > 40_000_000L) return null;
        BitmapFactory.Options options = new BitmapFactory.Options();
        options.inSampleSize = 1;
        while (Math.max(bounds.outWidth, bounds.outHeight) / options.inSampleSize > MAX_SIDE * 2) {
            options.inSampleSize *= 2;
        }
        Bitmap bitmap;
        try (InputStream in = getContext().getContentResolver().openInputStream(uri)) {
            if (in == null) return null;
            bitmap = BitmapFactory.decodeStream(in, null, options);
        }
        if (bitmap == null) return null;
        float scale = Math.min(1f, (float) MAX_SIDE / Math.max(bitmap.getWidth(), bitmap.getHeight()));
        if (scale < 1f) {
            Bitmap scaled = Bitmap.createScaledBitmap(bitmap,
                Math.max(1, Math.round(bitmap.getWidth() * scale)),
                Math.max(1, Math.round(bitmap.getHeight() * scale)), true);
            if (scaled != bitmap) bitmap.recycle();
            bitmap = scaled;
        }
        ByteArrayOutputStream out = new ByteArrayOutputStream();
        bitmap.compress(Bitmap.CompressFormat.JPEG, 90, out);
        bitmap.recycle();
        if (out.size() > MAX_IMAGE_BYTES) return null;
        return Base64.encodeToString(out.toByteArray(), Base64.NO_WRAP);
    }
}
