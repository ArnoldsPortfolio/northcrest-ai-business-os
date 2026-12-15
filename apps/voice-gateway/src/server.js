import { createServer } from "node:http";

import { speechPorts } from "./speech.js";

const port = Number(process.env.PORT || 8090);
const brain = process.env.BRAIN_URL || "http://api:8000";
const speech = speechPorts(process.env.ELEVENLABS_API_KEY);

const server = createServer(async (request, response) => {
  if (request.url === "/health") {
    response.writeHead(200, { "content-type": "application/json" });
    response.end(JSON.stringify({ ok: true, database: false, mode: "mock-telephony" }));
    return;
  }
  if (request.method === "POST" && request.url === "/delegate") {
    const chunks = [];
    for await (const chunk of request) chunks.push(chunk);
    const upstream = await fetch(`${brain}/health`);
    const health = await upstream.json();
    response.writeHead(200, { "content-type": "application/json" });
    const line = speech.tts.speak("Mock receptionist is ready.");
    response.end(JSON.stringify({ spoken: line.audio.toString(), mocked: line.mocked, brain: health.ok, bytes: Buffer.concat(chunks).length }));
    return;
  }
  response.writeHead(404);
  response.end();
});

server.listen(port, "0.0.0.0");
