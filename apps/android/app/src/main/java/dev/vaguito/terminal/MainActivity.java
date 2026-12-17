package dev.vaguito.terminal;

import android.app.Activity;
import android.os.Bundle;
import android.os.Build;
import android.widget.TextView;

public final class MainActivity extends Activity {
    private final LinkPanel panel = new LinkPanel();

    @Override protected void onPause() {
        panel.pause();
        super.onPause();
    }

    @Override public void onRequestPermissionsResult(int request, String[] permissions, int[] grants) {
        super.onRequestPermissionsResult(request, permissions, grants);
        panel.permissionResult(request, grants);
    }

    @Override protected void onDestroy() {
        panel.close();
        super.onDestroy();
    }
    @Override
    protected void onCreate(Bundle savedInstanceState) {
        super.onCreate(savedInstanceState);
        setContentView(R.layout.home);
        TextView device = findViewById(R.id.device);
        device.setText(getString(R.string.device_info, Build.MODEL, Build.VERSION.RELEASE,
                Build.VERSION.SDK_INT));
        TextView result = findViewById(R.id.result);
        findViewById(R.id.check).setOnClickListener(view ->
                result.setText(Probe.selfTest() ? R.string.success : R.string.failure));
        panel.install(this);
    }
}
