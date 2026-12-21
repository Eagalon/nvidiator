// Nvidiator Android: renders add-on Markdown or HTML documentation in an accessible WebView
// with headings, lists, links, code blocks, and a clear Close button.
// Part of Nvidiator Android, an unofficial port of NVDA to Android.
// Not affiliated with NV Access. Covered by the GNU GPL version 2.
package com.irondonkey.nvidiator;

import android.app.Activity;
import android.content.Context;
import android.content.Intent;
import android.net.Uri;
import android.os.Bundle;
import android.view.ViewGroup;
import android.webkit.WebResourceRequest;
import android.webkit.WebSettings;
import android.webkit.WebView;
import android.webkit.WebViewClient;
import android.widget.Button;
import android.widget.LinearLayout;

import java.util.regex.Matcher;
import java.util.regex.Pattern;

public class MarkdownHelpActivity extends Activity {

    public static void open(Context c, String title, String content, boolean isHtml) {
        Intent i = new Intent(c, MarkdownHelpActivity.class);
        i.addFlags(Intent.FLAG_ACTIVITY_NEW_TASK);
        i.putExtra("title", title == null ? "Help" : title);
        i.putExtra("content", content == null ? "" : content);
        i.putExtra("isHtml", isHtml);
        c.startActivity(i);
    }

    @Override
    protected void onCreate(Bundle b) {
        super.onCreate(b);
        String title = getIntent().getStringExtra("title");
        if (title == null || title.isEmpty()) title = "Help";
        String raw = getIntent().getStringExtra("content");
        if (raw == null) raw = "";
        boolean isHtml = getIntent().getBooleanExtra("isHtml", false);
        setTitle(title);

        LinearLayout root = new LinearLayout(this);
        root.setOrientation(LinearLayout.VERTICAL);
        root.setBackgroundColor(Ui.BG);
        int pad = Ui.dp(this, 12);
        root.setPadding(pad, pad, pad, pad);

        Ui.heading(this, root, title, 20);

        WebView web = new WebView(this);
        WebSettings ws = web.getSettings();
        ws.setJavaScriptEnabled(false);
        ws.setAllowFileAccess(false);
        ws.setAllowContentAccess(false);
        ws.setDefaultTextEncodingName("utf-8");
        web.setBackgroundColor(Ui.BG);
        web.setWebViewClient(new WebViewClient() {
            @Override
            public boolean shouldOverrideUrlLoading(WebView view, WebResourceRequest request) {
                try {
                    Uri u = request.getUrl();
                    if (u != null && ("http".equalsIgnoreCase(u.getScheme()) || "https".equalsIgnoreCase(u.getScheme()))) {
                        Intent ext = new Intent(Intent.ACTION_VIEW, u);
                        ext.addFlags(Intent.FLAG_ACTIVITY_NEW_TASK);
                        startActivity(ext);
                        return true;
                    }
                } catch (Throwable ignored) {}
                return true;
            }
        });

        String bodyHtml = isHtml ? raw : markdownToHtml(raw);
        String fullHtml = "<!DOCTYPE html><html><head><meta charset=\"utf-8\">"
                + "<meta name=\"viewport\" content=\"width=device-width, initial-scale=1.0\">"
                + "<style>"
                + "body{background:#121212;color:#F5F5F5;font-family:sans-serif;font-size:17px;line-height:1.55;padding:8px;margin:0;word-wrap:break-word;}"
                + "h1,h2,h3,h4,h5,h6{color:#FFFFFF;margin-top:18px;margin-bottom:8px;line-height:1.3;}"
                + "h1{font-size:24px;}h2{font-size:21px;}h3{font-size:19px;}"
                + "a{color:#8AB4F8;text-decoration:underline;}"
                + "code{background:#222;color:#E8EAED;padding:2px 5px;border-radius:4px;font-family:monospace;font-size:15px;}"
                + "pre{background:#1E1E1E;color:#E8EAED;padding:10px;border-radius:6px;overflow-x:auto;font-family:monospace;font-size:14px;}"
                + "blockquote{border-left:4px solid #8AB4F8;margin:10px 0;padding:4px 12px;color:#DADCE0;}"
                + "ul,ol{padding-left:22px;margin:8px 0;}li{margin:4px 0;}"
                + "hr{border:none;border-top:1px solid #444;margin:16px 0;}"
                + "</style></head><body>" + bodyHtml + "</body></html>";

        web.loadDataWithBaseURL(null, fullHtml, "text/html", "utf-8", null);
        LinearLayout.LayoutParams wlp = new LinearLayout.LayoutParams(
                ViewGroup.LayoutParams.MATCH_PARENT, 0, 1f);
        wlp.setMargins(0, Ui.dp(this, 8), 0, Ui.dp(this, 8));
        root.addView(web, wlp);

        Button closeBtn = new Button(this);
        closeBtn.setText(getString(R.string.wx_close));
        closeBtn.setAllCaps(false);
        closeBtn.setMinHeight(Ui.dp(this, 48));
        closeBtn.setOnClickListener(v -> finish());
        root.addView(closeBtn, new LinearLayout.LayoutParams(
                ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.WRAP_CONTENT));

        setContentView(root);
    }

    /** Lightweight Markdown to semantic HTML converter for add-on readme.md documentation. */
    public static String markdownToHtml(String md) {
        if (md == null || md.isEmpty()) return "<p>No help is available.</p>";
        String[] lines = md.replace("\r\n", "\n").replace("\r", "\n").split("\n", -1);
        StringBuilder out = new StringBuilder();
        boolean inCode = false;
        boolean inUl = false;
        boolean inOl = false;
        StringBuilder para = new StringBuilder();

        for (String line : lines) {
            String trimmed = line.trim();
            if (trimmed.startsWith("```")) {
                flushPara(out, para);
                if (inUl) { out.append("</ul>"); inUl = false; }
                if (inOl) { out.append("</ol>"); inOl = false; }
                if (!inCode) {
                    out.append("<pre><code>");
                    inCode = true;
                } else {
                    out.append("</code></pre>");
                    inCode = false;
                }
                continue;
            }
            if (inCode) {
                out.append(escapeHtml(line)).append("\n");
                continue;
            }
            if (trimmed.isEmpty()) {
                flushPara(out, para);
                if (inUl) { out.append("</ul>"); inUl = false; }
                if (inOl) { out.append("</ol>"); inOl = false; }
                continue;
            }
            // Headings
            if (trimmed.startsWith("#")) {
                int level = 0;
                while (level < trimmed.length() && level < 6 && trimmed.charAt(level) == '#') level++;
                if (level > 0 && (level == trimmed.length() || trimmed.charAt(level) == ' ')) {
                    flushPara(out, para);
                    if (inUl) { out.append("</ul>"); inUl = false; }
                    if (inOl) { out.append("</ol>"); inOl = false; }
                    String hText = trimmed.substring(level).trim();
                    out.append("<h").append(level).append(">")
                       .append(inlineMarkdown(hText))
                       .append("</h").append(level).append(">");
                    continue;
                }
            }
            // Horizontal rule
            if (trimmed.matches("^(-{3,}|\\*{3,}|_{3,})$")) {
                flushPara(out, para);
                if (inUl) { out.append("</ul>"); inUl = false; }
                if (inOl) { out.append("</ol>"); inOl = false; }
                out.append("<hr>");
                continue;
            }
            // Blockquote
            if (trimmed.startsWith(">")) {
                flushPara(out, para);
                if (inUl) { out.append("</ul>"); inUl = false; }
                if (inOl) { out.append("</ol>"); inOl = false; }
                out.append("<blockquote>").append(inlineMarkdown(trimmed.substring(1).trim())).append("</blockquote>");
                continue;
            }
            // Unordered list
            if (trimmed.matches("^[-*+]\\s+.*")) {
                flushPara(out, para);
                if (inOl) { out.append("</ol>"); inOl = false; }
                if (!inUl) { out.append("<ul>"); inUl = true; }
                out.append("<li>").append(inlineMarkdown(trimmed.substring(2).trim())).append("</li>");
                continue;
            }
            // Ordered list
            Matcher om = Pattern.compile("^\\d+\\.\\s+(.*)$").matcher(trimmed);
            if (om.matches()) {
                flushPara(out, para);
                if (inUl) { out.append("</ul>"); inUl = false; }
                if (!inOl) { out.append("<ol>"); inOl = true; }
                out.append("<li>").append(inlineMarkdown(om.group(1))).append("</li>");
                continue;
            }
            if (para.length() > 0) para.append(" ");
            para.append(trimmed);
        }
        flushPara(out, para);
        if (inCode) out.append("</code></pre>");
        if (inUl) out.append("</ul>");
        if (inOl) out.append("</ol>");
        return out.toString();
    }

    private static void flushPara(StringBuilder out, StringBuilder para) {
        if (para.length() > 0) {
            out.append("<p>").append(inlineMarkdown(para.toString())).append("</p>");
            para.setLength(0);
        }
    }

    private static String escapeHtml(String s) {
        return s.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;");
    }

    private static String inlineMarkdown(String s) {
        String h = escapeHtml(s);
        // Inline code
        h = h.replaceAll("`([^`]+)`", "<code>$1</code>");
        // Links [label](url)
        h = h.replaceAll("\\[([^\\]]+)\\]\\((https?://[^\\s)]+)\\)", "<a href=\"$2\">$1</a>");
        // Bold **text** or __text__
        h = h.replaceAll("\\*\\*([^*]+)\\*\\*", "<strong>$1</strong>");
        h = h.replaceAll("__([^_]+)__", "<strong>$1</strong>");
        // Italic *text*
        h = h.replaceAll("\\*([^*]+)\\*", "<em>$1</em>");
        return h;
    }
}
