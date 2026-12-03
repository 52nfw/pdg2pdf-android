package com.pdg2pdf.android;

import android.app.Notification;
import android.app.NotificationChannel;
import android.app.NotificationManager;
import android.app.PendingIntent;
import android.app.Service;
import android.content.Context;
import android.content.Intent;
import android.graphics.Color;
import android.os.Build;
import android.os.IBinder;

/** 转换期间的前台服务：切到后台/锁屏时进程不被冻结，Python 线程继续全速跑。 */
public class ConvertService extends Service {

    static final int NOTIF_ID = 1001;
    private static final String CHANNEL_ID = "pdg2pdf_convert";

    @Override
    public IBinder onBind(Intent intent) {
        return null;
    }

    @Override
    public int onStartCommand(Intent intent, int flags, int startId) {
        ensureChannel(this);
        startForeground(NOTIF_ID, build(this, "正在转换…"));
        return START_NOT_STICKY;
    }

    private static void ensureChannel(Context context) {
        if (Build.VERSION.SDK_INT < Build.VERSION_CODES.O) {
            return;
        }
        NotificationManager manager = (NotificationManager) context.getSystemService(Context.NOTIFICATION_SERVICE);
        if (manager == null || manager.getNotificationChannel(CHANNEL_ID) != null) {
            return;
        }
        NotificationChannel channel = new NotificationChannel(CHANNEL_ID, "转换进度",
                NotificationManager.IMPORTANCE_LOW);
        channel.setDescription("PDG 转 PDF 的后台转换进度");
        channel.setShowBadge(false);
        manager.createNotificationChannel(channel);
    }

    private static Notification build(Context context, String text) {
        PendingIntent pending = null;
        try {
            Intent open = new Intent(context, MainActivity.class);
            open.setFlags(Intent.FLAG_ACTIVITY_SINGLE_TOP);
            int flags = PendingIntent.FLAG_UPDATE_CURRENT;
            if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.M) {
                flags |= PendingIntent.FLAG_IMMUTABLE;
            }
            pending = PendingIntent.getActivity(context, 0, open, flags);
        } catch (Exception ignored) {
        }
        Notification.Builder builder = Build.VERSION.SDK_INT >= Build.VERSION_CODES.O
                ? new Notification.Builder(context, CHANNEL_ID)
                : new Notification.Builder(context);
        builder.setContentTitle("PDG 转 PDF")
                .setContentText(text)
                .setSmallIcon(android.R.drawable.stat_sys_download)
                .setColor(Color.rgb(37, 99, 235))
                .setOngoing(true)
                .setOnlyAlertOnce(true);
        if (pending != null) {
            builder.setContentIntent(pending);
        }
        return builder.build();
    }

    /** Activity 侧更新进度文案（同一通知 id，只改文字不重复弹）。 */
    static void update(Context context, String text) {
        try {
            NotificationManager manager = (NotificationManager) context.getSystemService(Context.NOTIFICATION_SERVICE);
            if (manager != null) {
                manager.notify(NOTIF_ID, build(context, text));
            }
        } catch (Exception ignored) {
        }
    }
}
