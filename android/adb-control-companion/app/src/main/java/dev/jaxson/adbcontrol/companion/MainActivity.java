package dev.jaxson.adbcontrol.companion;

import android.app.Activity;
import android.content.Intent;
import android.graphics.Color;
import android.graphics.Typeface;
import android.net.Uri;
import android.os.Bundle;
import android.provider.Settings;
import android.view.View;
import android.widget.Button;
import android.widget.LinearLayout;
import android.widget.ScrollView;
import android.widget.TextView;

public final class MainActivity extends Activity {
    private TextView status;

    @Override
    protected void onCreate(Bundle savedInstanceState) {
        super.onCreate(savedInstanceState);
        CompanionServer.start(this);
        setContentView(buildContent());
    }

    @Override
    protected void onResume() {
        super.onResume();
        refreshStatus();
    }

    private View buildContent() {
        int padding = dp(24);
        LinearLayout content = new LinearLayout(this);
        content.setOrientation(LinearLayout.VERTICAL);
        content.setPadding(padding, dp(32), padding, padding);
        content.setBackgroundColor(Color.rgb(244, 246, 250));

        TextView title = new TextView(this);
        title.setText(R.string.app_name);
        title.setTextColor(Color.rgb(24, 31, 46));
        title.setTextSize(28);
        title.setTypeface(Typeface.DEFAULT_BOLD);
        content.addView(title, matchWrap());

        TextView description = new TextView(this);
        description.setText(R.string.screen_description);
        description.setTextColor(Color.rgb(74, 83, 104));
        description.setTextSize(16);
        LinearLayout.LayoutParams descriptionParams = matchWrap();
        descriptionParams.setMargins(0, dp(12), 0, dp(24));
        content.addView(description, descriptionParams);

        status = new TextView(this);
        status.setTextColor(Color.rgb(24, 31, 46));
        status.setTextSize(16);
        status.setPadding(dp(16), dp(16), dp(16), dp(16));
        status.setBackgroundColor(Color.WHITE);
        LinearLayout.LayoutParams statusParams = matchWrap();
        statusParams.setMargins(0, 0, 0, dp(18));
        content.addView(status, statusParams);

        content.addView(
                button(
                        R.string.open_accessibility_settings,
                        () -> startActivity(new Intent(Settings.ACTION_ACCESSIBILITY_SETTINGS))));
        content.addView(
                button(
                        R.string.open_app_settings,
                        () ->
                                startActivity(
                                        new Intent(
                                                        Settings.ACTION_APPLICATION_DETAILS_SETTINGS,
                                                        Uri.parse("package:" + getPackageName()))
                                                .addFlags(Intent.FLAG_ACTIVITY_NEW_TASK))));
        content.addView(
                button(
                        R.string.reset_paired_host,
                        () -> {
                            AuthStore.reset(this);
                            refreshStatus();
                        }));

        ScrollView scroll = new ScrollView(this);
        scroll.addView(content);
        return scroll;
    }

    private Button button(int label, Runnable action) {
        Button button = new Button(this);
        button.setText(label);
        button.setAllCaps(false);
        button.setOnClickListener(view -> action.run());
        LinearLayout.LayoutParams params = matchWrap();
        params.setMargins(0, 0, 0, dp(10));
        button.setLayoutParams(params);
        return button;
    }

    private void refreshStatus() {
        status.setText(
                getString(
                        R.string.status_format,
                        getString(
                                AuthStore.hasPairedHost(this)
                                        ? R.string.status_yes
                                        : R.string.status_no),
                        getString(
                                ControlAccessibilityService.current() != null
                                        ? R.string.status_active
                                        : R.string.status_inactive)));
    }

    private LinearLayout.LayoutParams matchWrap() {
        return new LinearLayout.LayoutParams(
                LinearLayout.LayoutParams.MATCH_PARENT,
                LinearLayout.LayoutParams.WRAP_CONTENT);
    }

    private int dp(int value) {
        return Math.round(value * getResources().getDisplayMetrics().density);
    }
}
