import { handleGeminiRequest } from "./geminiController.mjs";

async function readStdin() {
  const chunks = [];
  for await (const chunk of process.stdin) {
    chunks.push(chunk);
  }
  return Buffer.concat(chunks).toString("utf8");
}

try {
  const raw = await readStdin();
  const payload = JSON.parse(raw || "{}");
  const result = await handleGeminiRequest(payload);
  process.stdout.write(JSON.stringify(result));
} catch (err) {
  process.stdout.write(
    JSON.stringify({
      ok: false,
      error_code: "BRIDGE_RUNTIME_ERROR",
      error: String(err?.message || err || "Unknown bridge failure"),
    })
  );
  process.exitCode = 0;
}
