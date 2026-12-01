package id.cekrir.app;

import android.security.keystore.KeyGenParameterSpec;
import android.security.keystore.KeyProperties;
import android.util.AtomicFile;
import com.getcapacitor.JSObject;
import com.getcapacitor.Plugin;
import com.getcapacitor.PluginCall;
import com.getcapacitor.PluginMethod;
import com.getcapacitor.annotation.CapacitorPlugin;
import java.io.File;
import java.io.FileOutputStream;
import java.nio.charset.StandardCharsets;
import java.security.GeneralSecurityException;
import java.security.KeyStore;
import javax.crypto.Cipher;
import javax.crypto.KeyGenerator;
import javax.crypto.SecretKey;
import javax.crypto.spec.GCMParameterSpec;

@CapacitorPlugin(name = "SecureSession")
public class SecureSessionPlugin extends Plugin {
    private static final String KEY_ALIAS = "cekrir.session.v1";
    private static final int IV_BYTES = 12;

    private AtomicFile sessionFile() {
        return new AtomicFile(new File(getContext().getNoBackupFilesDir(), "session.v1"));
    }

    private SecretKey key(boolean create) throws Exception {
        KeyStore keyStore = KeyStore.getInstance("AndroidKeyStore");
        keyStore.load(null);
        SecretKey existing = (SecretKey) keyStore.getKey(KEY_ALIAS, null);
        if (existing != null) return existing;
        if (!create) throw new GeneralSecurityException("Session key missing");

        KeyGenerator generator = KeyGenerator.getInstance(KeyProperties.KEY_ALGORITHM_AES, "AndroidKeyStore");
        generator.init(new KeyGenParameterSpec.Builder(
            KEY_ALIAS, KeyProperties.PURPOSE_ENCRYPT | KeyProperties.PURPOSE_DECRYPT
        ).setBlockModes(KeyProperties.BLOCK_MODE_GCM)
            .setEncryptionPaddings(KeyProperties.ENCRYPTION_PADDING_NONE)
            .build());
        return generator.generateKey();
    }

    @PluginMethod
    public void read(PluginCall call) {
        AtomicFile file = sessionFile();
        JSObject result = new JSObject();
        try {
            byte[] stored = file.readFully();
            if (stored.length < IV_BYTES + 16) throw new GeneralSecurityException("Invalid session data");
            Cipher cipher = Cipher.getInstance("AES/GCM/NoPadding");
            cipher.init(Cipher.DECRYPT_MODE, key(false), new GCMParameterSpec(128, stored, 0, IV_BYTES));
            byte[] plaintext = cipher.doFinal(stored, IV_BYTES, stored.length - IV_BYTES);
            result.put("value", new String(plaintext, StandardCharsets.UTF_8));
        } catch (java.io.FileNotFoundException e) {
            // No session has been saved.
        } catch (GeneralSecurityException e) {
            file.delete();
        } catch (Exception e) {
            call.reject("Could not read the saved session");
            return;
        }
        call.resolve(result);
    }

    @PluginMethod
    public void write(PluginCall call) {
        String value = call.getString("value");
        if (value == null) {
            call.reject("Session value required");
            return;
        }

        AtomicFile file = sessionFile();
        FileOutputStream stream = null;
        try {
            Cipher cipher = Cipher.getInstance("AES/GCM/NoPadding");
            cipher.init(Cipher.ENCRYPT_MODE, key(true));
            byte[] encrypted = cipher.doFinal(value.getBytes(StandardCharsets.UTF_8));
            stream = file.startWrite();
            stream.write(cipher.getIV());
            stream.write(encrypted);
            file.finishWrite(stream);
            call.resolve();
        } catch (Exception e) {
            if (stream != null) file.failWrite(stream);
            call.reject("Could not save the session");
        }
    }

    @PluginMethod
    public void clear(PluginCall call) {
        AtomicFile file = sessionFile();
        file.delete();
        if (file.getBaseFile().exists()) {
            call.reject("Could not remove the saved session");
            return;
        }
        call.resolve();
    }
}
