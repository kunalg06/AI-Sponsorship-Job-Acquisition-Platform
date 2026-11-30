// A stand-in for the local Ollama server, for browser tests only (started by playwright.config.ts).
// It speaks just enough of Ollama's HTTP API for the app to read a CV and generate documents, and it
// answers from the JSON schema the app sends, so the app code under test is exactly what ships:
// nothing is mocked inside the app, and no real model is needed.
import http from "node:http";

const PORT = Number(process.env.FAKE_OLLAMA_PORT ?? 11500);
const MODEL = "fake-model:1";

/** The reply for each structured-output schema the app asks for. */
function answerFor(schema) {
  const props = Object.keys(schema?.properties ?? {});
  if (props.includes("cover_letter")) {
    return { cover_letter: "Dear hiring team,\n\nI would like to apply for this role.\n\nKind regards" };
  }
  if (props.includes("rewrites")) {
    // No paragraph is rewritten, so the Word template keeps its text exactly.
    return { rewrites: [], missing_skills: [] };
  }
  if (props.includes("core_skills")) {
    return {
      full_name: "Test Person",
      years_experience: 6,
      seniority: "senior",
      core_skills: ["python", "sql", "fastapi"],
      domains: ["data"],
      past_roles: ["Data Engineer"],
      summary: "Data engineer with six years of experience.",
    };
  }
  if (props.includes("score")) {
    return { score: 70, matched_skills: ["python"], missing_skills: [], reasoning: "Fake match." };
  }
  return {};
}

const server = http.createServer((req, res) => {
  const send = (status, body) => {
    res.writeHead(status, { "content-type": "application/json" });
    res.end(JSON.stringify(body));
  };
  if (req.method === "GET" && req.url === "/api/tags") return send(200, { models: [{ name: MODEL }] });
  if (req.method === "POST" && req.url === "/api/chat") {
    let raw = "";
    req.on("data", (chunk) => (raw += chunk));
    req.on("end", () => {
      let payload = {};
      try {
        payload = JSON.parse(raw);
      } catch {
        return send(400, { error: "bad json" });
      }
      send(200, { model: MODEL, message: { role: "assistant", content: JSON.stringify(answerFor(payload.format)) }, done: true });
    });
    return;
  }
  send(404, { error: "not found" });
});

server.listen(PORT, "127.0.0.1", () => console.log(`fake ollama on 127.0.0.1:${PORT}`));
