package com.controlefinanceiro.avisos;

import android.app.AlarmManager;
import android.app.Notification;
import android.app.NotificationChannel;
import android.app.NotificationManager;
import android.app.PendingIntent;
import android.content.BroadcastReceiver;
import android.content.Context;
import android.content.Intent;
import android.content.pm.PackageManager;
import android.os.Build;

import org.json.JSONArray;
import org.json.JSONObject;

import java.io.File;
import java.io.FileInputStream;
import java.io.FileOutputStream;
import java.nio.charset.StandardCharsets;
import java.util.ArrayList;
import java.util.LinkedHashSet;
import java.util.List;
import java.util.Set;

/**
 * Lembretes de vencimento do Controle Financeiro.
 *
 * O app (notificacoes.py) grava files/lembretes.json com a lista:
 *   {"lembretes": [{"id": "...", "quando": 1765364400000, "titulo": "...", "texto": "..."}]}
 * Este receiver, chamado pelo app, pelo AlarmManager ou quando o celular liga:
 *   1. mostra os lembretes cuja hora já chegou e que ainda não foram mostrados (files/lembretes_mostrados.txt);
 *   2. agenda o AlarmManager para o próximo.
 * Funciona com o app fechado.
 */
public class AvisoReceiver extends BroadcastReceiver {

    public static final String ACAO = "com.controlefinanceiro.avisos.VERIFICAR";
    private static final String CANAL = "vencimentos";
    private static final long TOLERANCIA = 36L * 60 * 60 * 1000; // não mostra lembrete com mais de 36 h de atraso

    /** Celular ligou ou o app foi atualizado: o Android apaga os alarmes, então agenda de novo. */
    public static class Ligou extends BroadcastReceiver {
        @Override
        public void onReceive(Context ctx, Intent intent) {
            try {
                verificar(ctx.getApplicationContext());
            } catch (Exception ignorado) {
            }
        }
    }

    @Override
    public void onReceive(Context ctx, Intent intent) {
        try {
            verificar(ctx.getApplicationContext());
        } catch (Exception ignorado) {
            // nunca derruba o app por causa de um lembrete
        }
    }

    private static void verificar(Context ctx) throws Exception {
        File arquivo = new File(ctx.getFilesDir(), "lembretes.json");
        if (!arquivo.exists()) return;
        JSONArray lista = new JSONObject(ler(arquivo)).optJSONArray("lembretes");
        if (lista == null) return;

        File arqMostrados = new File(ctx.getFilesDir(), "lembretes_mostrados.txt");
        Set<String> mostrados = new LinkedHashSet<>();
        if (arqMostrados.exists()) {
            for (String linha : ler(arqMostrados).split("\n")) {
                if (!linha.trim().isEmpty()) mostrados.add(linha.trim());
            }
        }

        long agora = System.currentTimeMillis();
        long proximo = Long.MAX_VALUE;
        boolean mudou = false;
        for (int i = 0; i < lista.length(); i++) {
            JSONObject l = lista.getJSONObject(i);
            String id = l.optString("id");
            long quando = l.optLong("quando");
            if (id.isEmpty() || mostrados.contains(id)) continue;
            if (quando <= agora) {
                if (agora - quando < TOLERANCIA) {
                    mostrar(ctx, id, l.optString("titulo"), l.optString("texto"));
                }
                mostrados.add(id);
                mudou = true;
            } else if (quando < proximo) {
                proximo = quando;
            }
        }

        if (mudou) {
            // guarda só os 300 mais recentes
            List<String> todos = new ArrayList<>(mostrados);
            int inicio = Math.max(0, todos.size() - 300);
            StringBuilder sb = new StringBuilder();
            for (int i = inicio; i < todos.size(); i++) sb.append(todos.get(i)).append('\n');
            gravar(arqMostrados, sb.toString());
        }

        agendar(ctx, proximo);
    }

    private static void agendar(Context ctx, long quando) {
        AlarmManager am = (AlarmManager) ctx.getSystemService(Context.ALARM_SERVICE);
        if (am == null) return;
        Intent i = new Intent(ctx, AvisoReceiver.class);
        i.setAction(ACAO);
        int flags = PendingIntent.FLAG_UPDATE_CURRENT;
        if (Build.VERSION.SDK_INT >= 23) flags |= PendingIntent.FLAG_IMMUTABLE;
        PendingIntent pi = PendingIntent.getBroadcast(ctx, 0, i, flags);
        am.cancel(pi);
        if (quando == Long.MAX_VALUE) return;
        if (Build.VERSION.SDK_INT >= 23) {
            am.setAndAllowWhileIdle(AlarmManager.RTC_WAKEUP, quando, pi);
        } else {
            am.set(AlarmManager.RTC_WAKEUP, quando, pi);
        }
    }

    private static void mostrar(Context ctx, String id, String titulo, String texto) {
        if (Build.VERSION.SDK_INT >= 33
                && ctx.checkSelfPermission("android.permission.POST_NOTIFICATIONS") != PackageManager.PERMISSION_GRANTED) {
            return;
        }
        NotificationManager nm = (NotificationManager) ctx.getSystemService(Context.NOTIFICATION_SERVICE);
        if (nm == null) return;

        Notification.Builder b;
        if (Build.VERSION.SDK_INT >= 26) {
            NotificationChannel canal = new NotificationChannel(CANAL, "Vencimentos", NotificationManager.IMPORTANCE_DEFAULT);
            canal.setDescription("Contas e faturas que vencem amanhã ou hoje");
            nm.createNotificationChannel(canal);
            b = new Notification.Builder(ctx, CANAL);
        } else {
            b = new Notification.Builder(ctx);
        }

        Intent abrir = ctx.getPackageManager().getLaunchIntentForPackage(ctx.getPackageName());
        if (abrir != null) {
            int flags = PendingIntent.FLAG_UPDATE_CURRENT;
            if (Build.VERSION.SDK_INT >= 23) flags |= PendingIntent.FLAG_IMMUTABLE;
            b.setContentIntent(PendingIntent.getActivity(ctx, 1, abrir, flags));
        }

        b.setSmallIcon(ctx.getApplicationInfo().icon)
         .setContentTitle(titulo)
         .setContentText(texto)
         .setStyle(new Notification.BigTextStyle().bigText(texto))
         .setAutoCancel(true);
        nm.notify(id.hashCode(), b.build());
    }

    private static String ler(File f) throws Exception {
        try (FileInputStream in = new FileInputStream(f)) {
            byte[] dados = new byte[(int) f.length()];
            int lido = 0;
            while (lido < dados.length) {
                int n = in.read(dados, lido, dados.length - lido);
                if (n < 0) break;
                lido += n;
            }
            return new String(dados, 0, lido, StandardCharsets.UTF_8);
        }
    }

    private static void gravar(File f, String texto) throws Exception {
        try (FileOutputStream out = new FileOutputStream(f)) {
            out.write(texto.getBytes(StandardCharsets.UTF_8));
        }
    }
}
