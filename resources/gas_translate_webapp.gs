/**
 * DD TranslateHelper compatible GAS Web App.
 *
 * Expected params:
 *   text   : text to translate
 *   source : source language code (e.g. "en")
 *   target : target language code (e.g. "ja")
 *
 * Response JSON:
 *   { "ok": true, "translation": "...", "source": "...", "target": "..." }
 *
 * Optional auth:
 *   Set Script Property "API_TOKEN".
 *   If set, request must include query param "token".
 */

function doGet(e) {
  return handleRequest_(e);
}

function doPost(e) {
  return handleRequest_(e);
}

function handleRequest_(e) {
  var p = (e && e.parameter) ? e.parameter : {};
  var text = String(p.text || "");
  var source = String(p.source || "");
  var target = String(p.target || "");

  // Optional token check (enabled only when API_TOKEN is set).
  var apiToken = String(PropertiesService.getScriptProperties().getProperty("API_TOKEN") || "").trim();
  var reqToken = String(p.token || "");
  if (apiToken && reqToken !== apiToken) {
    return json_({ ok: false, error: "unauthorized" });
  }

  if (!text || !source || !target) {
    return json_({
      ok: false,
      error: "missing required params: text, source, target"
    });
  }

  // LanguageApp has request-size limits; fail early with a clear message.
  if (text.length > 5000) {
    return json_({
      ok: false,
      error: "text too long (max 5000 chars per request)"
    });
  }

  try {
    var translated = LanguageApp.translate(text, source, target);
    return json_({
      ok: true,
      translation: translated,
      source: source,
      target: target
    });
  } catch (err) {
    return json_({
      ok: false,
      error: String(err)
    });
  }
}

function json_(obj) {
  return ContentService
    .createTextOutput(JSON.stringify(obj))
    .setMimeType(ContentService.MimeType.JSON);
}
