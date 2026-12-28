package libre.selecta;

import android.Manifest;
import android.app.Activity;
import android.content.ContentUris;
import android.content.ContentValues;
import android.content.Intent;
import android.content.pm.PackageManager;
import android.database.Cursor;
import android.graphics.Bitmap;
import android.net.Uri;
import android.os.Build;
import android.os.Bundle;
import android.os.Environment;
import android.provider.MediaStore;
import android.util.Base64;
import android.util.Size;
import android.webkit.*;
import java.io.BufferedInputStream;
import java.io.BufferedOutputStream;
import java.io.ByteArrayInputStream;
import java.io.ByteArrayOutputStream;
import java.io.DataInputStream;
import java.io.IOException;
import java.io.InputStream;
import java.io.OutputStream;
import java.nio.charset.StandardCharsets;
import org.json.JSONArray;

/** Muestra Selecta, que viaja adentro de la app. Solo abre sus propios archivos; los demás links van al navegador. */
public class Principal extends Activity {
    static final String HOST = "selecta.invalid", INICIO = "https://" + HOST + "/index.html", LIGHTROOM = "com.adobe.lrmobile";
    static final Uri FOTOS = MediaStore.Images.Media.EXTERNAL_CONTENT_URI;
    static final String LEER = Build.VERSION.SDK_INT >= 33 ? Manifest.permission.READ_MEDIA_IMAGES : Manifest.permission.READ_EXTERNAL_STORAGE;
    WebView web;
    ValueCallback<Uri[]> espera;

    @Override protected void onCreate(Bundle b) {
        super.onCreate(b);
        web = new WebView(this);
        web.setBackgroundColor(0xFF161616);
        setContentView(web);
        WebSettings s = web.getSettings();
        s.setJavaScriptEnabled(true);
        s.setDomStorageEnabled(true);
        s.setAllowFileAccess(false);
        web.addJavascriptInterface(new Telefono(), "Telefono");
        web.setWebViewClient(new WebViewClient() {
            @Override public WebResourceResponse shouldInterceptRequest(WebView v, WebResourceRequest r) {
                Uri u = r.getUrl();
                if ("blob".equals(u.getScheme()) || "data".equals(u.getScheme())) return null;
                if (HOST.equals(u.getHost()) && u.getPath() != null) try {
                    String p = u.getPath().substring(1);
                    if (p.startsWith("mini/")) return miniatura(id(p));
                    if (p.startsWith("original/")) return new WebResourceResponse("application/octet-stream", null, getContentResolver().openInputStream(id(p)));
                    String tipo = p.endsWith(".js") ? "text/javascript" : p.endsWith(".png") ? "image/png" : p.endsWith(".webmanifest") ? "application/manifest+json" : p.endsWith(".html") ? "text/html" : "application/octet-stream";
                    return new WebResourceResponse(tipo, "utf-8", getAssets().open(p));
                } catch (Exception e) { }
                return new WebResourceResponse("text/plain", "utf-8", 404, "No existe", null, new ByteArrayInputStream(new byte[0]));
            }
            @Override public boolean shouldOverrideUrlLoading(WebView v, WebResourceRequest r) {
                Uri u = r.getUrl();
                if ("blob".equals(u.getScheme()) || HOST.equals(u.getHost())) return false;
                if ("https".equals(u.getScheme()) && r.hasGesture()) afuera(u);
                return true;
            }
            @Override public boolean onRenderProcessGone(WebView v, RenderProcessGoneDetail d) { v.destroy(); web = null; recreate(); return true; }
        });
        web.setWebChromeClient(new WebChromeClient() {
            @Override public boolean onShowFileChooser(WebView v, ValueCallback<Uri[]> cb, FileChooserParams p) {
                if (espera != null) espera.onReceiveValue(null);
                espera = cb;
                Intent i = new Intent(Intent.ACTION_GET_CONTENT).setType("image/*").addCategory(Intent.CATEGORY_OPENABLE).putExtra(Intent.EXTRA_ALLOW_MULTIPLE, true);
                try { startActivityForResult(i, 1); } catch (Exception e) { espera = null; return false; }
                return true;
            }
        });
        web.loadUrl(INICIO);
    }

    static Uri id(String p) { return ContentUris.withAppendedId(FOTOS, Long.parseLong(p.substring(p.indexOf('/') + 1))); }

    WebResourceResponse miniatura(Uri u) throws Exception {
        Bitmap b = getContentResolver().loadThumbnail(u, new Size(320, 320), null);
        ByteArrayOutputStream o = new ByteArrayOutputStream();
        b.compress(Bitmap.CompressFormat.JPEG, 82, o);
        b.recycle();
        return new WebResourceResponse("image/jpeg", null, new ByteArrayInputStream(o.toByteArray()));
    }

    boolean puede() { return checkSelfPermission(LEER) == PackageManager.PERMISSION_GRANTED; }

    @Override public void onRequestPermissionsResult(int n, String[] p, int[] r) { if (n == 2 && web != null) web.evaluateJavascript("conPermiso(" + puede() + ")", null); }

    void afuera(Uri u) { try { startActivity(new Intent(Intent.ACTION_VIEW, u)); } catch (Exception e) { } }

    @Override protected void onActivityResult(int n, int r, Intent d) {
        if (n != 1 || espera == null) return;
        Uri[] l = null;
        if (r == RESULT_OK && d != null) {
            if (d.getClipData() != null) {
                l = new Uri[d.getClipData().getItemCount()];
                for (int i = 0; i < l.length; i++) l[i] = d.getClipData().getItemAt(i).getUri();
            } else if (d.getData() != null) l = new Uri[] { d.getData() };
        }
        espera.onReceiveValue(l);
        espera = null;
    }

    /** Lo único que la página le puede pedir al teléfono: leer fotos, guardar en Descargas y abrir Lightroom. No borra ni cambia fotos. */
    class Telefono {
        Uri destino;
        OutputStream sale;

        @JavascriptInterface public boolean permiso() { return puede(); }

        @JavascriptInterface public void pedirPermiso() { runOnUiThread(() -> requestPermissions(new String[] { LEER }, 2)); }

        /** Todas las fotos: número, nombre, carpeta, fecha y tamaño. */
        @JavascriptInterface public String fotos() {
            JSONArray l = new JSONArray();
            String[] c = { "_id", MediaStore.MediaColumns.DISPLAY_NAME, MediaStore.MediaColumns.RELATIVE_PATH, MediaStore.MediaColumns.DATE_MODIFIED, MediaStore.MediaColumns.SIZE };
            try (Cursor q = getContentResolver().query(FOTOS, c, null, null, null)) {
                while (q != null && q.moveToNext()) {
                    if (q.isNull(1)) continue;
                    l.put(new JSONArray().put(q.getString(0)).put(q.getString(1)).put(q.isNull(2) ? "" : q.getString(2)).put(q.getLong(3)).put(q.getLong(4)));
                }
            } catch (Exception e) { }
            return l.toString();
        }

        @JavascriptInterface public boolean tieneLightroom() { return getPackageManager().getLaunchIntentForPackage(LIGHTROOM) != null; }

        @JavascriptInterface public boolean guardarEstilo(String nombre, String x) {
            String dir = Environment.DIRECTORY_DOWNLOADS + "/Selecta/";
            Uri bajadas = MediaStore.Downloads.EXTERNAL_CONTENT_URI, d = null;
            try {
                getContentResolver().delete(bajadas, "_display_name=? AND relative_path=?", new String[] { nombre, dir });
                ContentValues v = new ContentValues();
                v.put(MediaStore.MediaColumns.DISPLAY_NAME, nombre);
                v.put(MediaStore.MediaColumns.MIME_TYPE, "application/octet-stream");
                v.put(MediaStore.MediaColumns.RELATIVE_PATH, dir);
                d = getContentResolver().insert(bajadas, v);
                try (OutputStream o = getContentResolver().openOutputStream(d)) { o.write(x.getBytes(StandardCharsets.UTF_8)); }
                return true;
            } catch (Exception e) { return false; }
        }

        /** Le pasa la foto original a Lightroom; sin foto, solo lo abre. */
        @JavascriptInterface public boolean abrirLightroom(String foto) {
            try {
                if (!foto.isEmpty()) try {
                    Uri u = id("/" + foto);
                    String tipo = getContentResolver().getType(u);
                    startActivity(new Intent(Intent.ACTION_SEND).setType(tipo == null ? "image/*" : tipo).putExtra(Intent.EXTRA_STREAM, u).addFlags(Intent.FLAG_GRANT_READ_URI_PERMISSION).setPackage(LIGHTROOM));
                    return true;
                } catch (Exception e) { }
                startActivity(getPackageManager().getLaunchIntentForPackage(LIGHTROOM));
                return true;
            } catch (Exception e) { return false; }
        }

        /** Guarda en Imágenes/Selecta una copia del JPG con el estilo adentro y se la pasa a Lightroom. El original no se toca. "si", "no" o "tipo" (no es JPG). */
        @JavascriptInterface public String mandarConEstilo(String foto, String nombre, String x) {
            Uri d = null;
            try {
                try (InputStream e = new BufferedInputStream(getContentResolver().openInputStream(id("/" + foto)), 65536)) {
                    if (e.read() != 0xFF || e.read() != 0xD8) return "tipo";
                    ContentValues v = new ContentValues();
                    v.put(MediaStore.MediaColumns.DISPLAY_NAME, nombre);
                    v.put(MediaStore.MediaColumns.MIME_TYPE, "image/jpeg");
                    v.put(MediaStore.MediaColumns.RELATIVE_PATH, Environment.DIRECTORY_PICTURES + "/Selecta/");
                    v.put(MediaStore.MediaColumns.IS_PENDING, 1);
                    d = getContentResolver().insert(MediaStore.Images.Media.getContentUri(MediaStore.VOLUME_EXTERNAL_PRIMARY), v);
                    try (OutputStream o = new BufferedOutputStream(getContentResolver().openOutputStream(d), 65536)) { ponerEstilo(new DataInputStream(e), o, x); }
                }
                ContentValues v = new ContentValues();
                v.put(MediaStore.MediaColumns.IS_PENDING, 0);
                getContentResolver().update(d, v, null, null);
                startActivity(new Intent(Intent.ACTION_SEND).setType("image/jpeg").putExtra(Intent.EXTRA_STREAM, d).addFlags(Intent.FLAG_GRANT_READ_URI_PERMISSION).setPackage(LIGHTROOM));
                return "si";
            } catch (Exception e) {
                try { if (d != null) getContentResolver().delete(d, null, null); } catch (Exception f) { }
                return "no";
            }
        }

        @JavascriptInterface public void empezar(String nombre) {
            try {
                cancelar();
                ContentValues v = new ContentValues();
                v.put(MediaStore.MediaColumns.DISPLAY_NAME, "mi-pagina.zip");
                v.put(MediaStore.MediaColumns.MIME_TYPE, "application/zip");
                v.put(MediaStore.MediaColumns.IS_PENDING, 1);
                destino = getContentResolver().insert(MediaStore.Downloads.EXTERNAL_CONTENT_URI, v);
                sale = getContentResolver().openOutputStream(destino);
            } catch (Exception e) { cancelar(); }
        }

        @JavascriptInterface public boolean parte(String b) {
            try { sale.write(Base64.decode(b, Base64.DEFAULT)); return true; } catch (Exception e) { cancelar(); return false; }
        }

        @JavascriptInterface public String terminar() {
            try {
                sale.close();
                sale = null;
                ContentValues v = new ContentValues();
                v.put(MediaStore.MediaColumns.IS_PENDING, 0);
                getContentResolver().update(destino, v, null, null);
                try (Cursor c = getContentResolver().query(destino, new String[] { MediaStore.MediaColumns.DISPLAY_NAME }, null, null, null)) {
                    destino = null;
                    return c.moveToFirst() ? c.getString(0) : "mi-pagina.zip";
                }
            } catch (Exception e) { cancelar(); return ""; }
        }

        void cancelar() {
            try { if (sale != null) sale.close(); } catch (Exception e) { }
            try { if (destino != null) getContentResolver().delete(destino, null, null); } catch (Exception e) { }
            sale = null;
            destino = null;
        }
    }

    /** Copia un JPG (ya leído su comienzo) con otro bloque de ajustes. La imagen no se vuelve a comprimir. */
    static void ponerEstilo(DataInputStream e, OutputStream o, String x) throws IOException {
        byte[] ns = "http://ns.adobe.com/xap/1.0/\0".getBytes(StandardCharsets.ISO_8859_1);
        byte[] c = ("<?xpacket begin=\"\uFEFF\" id=\"W5M0MpCehiHzreSzNTczkc9d\"?>\n" + x + "\n<?xpacket end=\"w\"?>").getBytes(StandardCharsets.UTF_8);
        int largo = ns.length + c.length + 2;
        if (largo > 65535) throw new IOException("estilo muy largo");
        o.write(0xFF); o.write(0xD8);
        boolean puesto = false;
        while (true) {
            if (e.readUnsignedByte() != 0xFF) throw new IOException("JPG dañado");
            int m = e.readUnsignedByte();
            while (m == 0xFF) m = e.readUnsignedByte();
            byte[] s = null;
            if (m != 0xDA) { s = new byte[e.readUnsignedShort() - 2]; e.readFully(s); }
            boolean antes = m == 0xE0 || m == 0xE1 && empieza(s, "Exif");
            if (!puesto && !antes) {
                o.write(0xFF); o.write(0xE1); o.write(largo >> 8); o.write(largo & 255); o.write(ns); o.write(c);
                puesto = true;
            }
            if (m == 0xDA) break;
            if (m == 0xE1 && (empieza(s, "http://ns.adobe.com/xap/1.0/") || empieza(s, "http://ns.adobe.com/xmp/extension/"))) continue;
            o.write(0xFF); o.write(m); o.write((s.length + 2) >> 8); o.write((s.length + 2) & 255); o.write(s);
        }
        o.write(0xFF); o.write(0xDA);
        byte[] b = new byte[65536];
        for (int n; (n = e.read(b)) > 0; ) o.write(b, 0, n);
    }

    static boolean empieza(byte[] s, String p) {
        if (s.length < p.length()) return false;
        for (int i = 0; i < p.length(); i++) if (s[i] != p.charAt(i)) return false;
        return true;
    }

    @Override public void onBackPressed() { web.evaluateJavascript("window.atras?atras():0", r -> { if (!"1".equals(r)) moveTaskToBack(true); }); }
    @Override protected void onDestroy() { if (web != null) web.destroy(); super.onDestroy(); }
}
