import { GoogleGenAI } from "@google/genai";

const DEFAULT_MODEL = process.env.GEMINI_MODEL || "gemini-3.5-flash-lite";
const MAX_RETRIES = Number(process.env.GEMINI_MAX_RETRIES || 2);

const GLOBAL_SYSTEM_INSTRUCTION = `
You are PREVENTIQ AI's centralized industrial predictive maintenance intelligence engine.
STRICT RELIABILITY & EVIDENCE RULES:
1. Ground every statement ONLY in the provided JSON context (measured sensor readings, calculations, failure history, approved SOP documents).
2. NEVER fabricate sensor readings, timestamps, OEM specifications, maintenance dates, or confirmed repair outcomes.
3. NEVER present an AI hypothesis as a confirmed equipment failure. Clearly label suspected causes vs. verified outcomes.
4. Clearly distinguish simulated/estimated metrics (What-If scenarios, carbon estimates) from measured real-world telemetry.
5. If supporting evidence is missing or insufficient, explicitly state what evidence is missing.
6. Output valid JSON strictly matching the requested schema fields.
`.trim();

function sleep(ms) {
  return new Promise((resolve) => setTimeout(resolve, ms));
}

function classifyGeminiError(err) {
  const raw = String(err?.message || err || "Unknown Gemini API error");
  const status = err?.status || err?.code || null;
  const lower = raw.toLowerCase();
  if (status === 429 || lower.includes("429") || lower.includes("quota") || lower.includes("rate limit") || lower.includes("resource_exhausted")) {
    return { code: "RATE_LIMIT_OR_QUOTA", message: raw, retryable: true };
  }
  if (status === 401 || status === 403 || lower.includes("api key") || lower.includes("unauthorized") || lower.includes("permission")) {
    return { code: "AUTH_ERROR", message: raw, retryable: false };
  }
  if (status === 503 || status === 500 || lower.includes("unavailable") || lower.includes("timeout")) {
    return { code: "SERVICE_UNAVAILABLE", message: raw, retryable: true };
  }
  return { code: "GEMINI_API_ERROR", message: raw, retryable: false };
}

function parseJsonSafely(text) {
  if (!text || typeof text !== "string") {
    throw new Error("Empty response returned by Gemini.");
  }
  const trimmed = text.trim();
  try {
    return JSON.parse(trimmed);
  } catch {
    const fenced = trimmed.match(/```(?:json)?\s*([\s\S]*?)```/i);
    if (fenced && fenced[1]) {
      return JSON.parse(fenced[1].trim());
    }
    const firstBrace = trimmed.indexOf("{");
    const lastBrace = trimmed.lastIndexOf("}");
    if (firstBrace !== -1 && lastBrace > firstBrace) {
      return JSON.parse(trimmed.slice(firstBrace, lastBrace + 1));
    }
    throw new Error("Gemini response was not valid JSON.");
  }
}

export async function generateStructuredAnalysis({ prompt, model = DEFAULT_MODEL }) {
  const apiKey = (process.env.GEMINI_API_KEY || "").trim();
  if (!apiKey) {
    return {
      ok: false,
      error_code: "MISSING_API_KEY",
      error: "GEMINI_API_KEY is not configured in backend environment variables.",
      model,
    };
  }

  const ai = new GoogleGenAI({ apiKey });

  let lastErr = null;
  for (let attempt = 0; attempt <= MAX_RETRIES; attempt++) {
    try {
      const response = await ai.models.generateContent({
        model,
        contents: prompt,
        config: {
          systemInstruction: GLOBAL_SYSTEM_INSTRUCTION,
          responseMimeType: "application/json",
          temperature: 0.2,
        },
      });
      const text = typeof response?.text === "string" ? response.text : "";
      const parsed = parseJsonSafely(text);
      return {
        ok: true,
        model,
        provider: "google-gemini-genai",
        data: parsed,
      };
    } catch (err) {
      const classified = classifyGeminiError(err);
      lastErr = classified;
      if (classified.retryable && attempt < MAX_RETRIES) {
        await sleep(500 * Math.pow(2, attempt));
        continue;
      }
      break;
    }
  }

  return {
    ok: false,
    model,
    provider: "google-gemini-genai",
    error_code: lastErr?.code || "GEMINI_API_ERROR",
    error: lastErr?.message || "Gemini invocation failed.",
  };
}
