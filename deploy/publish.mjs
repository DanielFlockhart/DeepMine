// Publish through the Hosting REST API with only firebasehosting.sites.update.
// https://firebase.google.com/docs/hosting/api-deploy
import { createHash } from "node:crypto";
import { readFileSync, readdirSync } from "node:fs";
import { gzipSync } from "node:zlib";

const site = "sites/" + JSON.parse(readFileSync(".firebaserc")).projects.default;
const base = "https://firebasehosting.googleapis.com/v1beta1/";
const config = JSON.parse(readFileSync("firebase.json")).hosting;
const files = {};
const blobs = new Map();
for (const name of readdirSync(config.public)) {
  if (!/^(index\.html|standalone\.(js|css)|state\.json|(preview|replay)-\d+\.json)$/.test(name))
    throw Error("Unexpected file in public directory: " + name);
  const bytes = gzipSync(readFileSync(config.public + "/" + name), { level: 9 });
  const hash = createHash("sha256").update(bytes).digest("hex");
  blobs.set(hash, bytes);
  files["/" + name] = hash;
}
for (const path of ["/index.html", "/standalone.js", "/standalone.css", "/state.json", "/replay-0.json"])
  if (!files[path]) throw Error("Missing " + path);

async function request(url, data, method = "POST") {
  const binary = Buffer.isBuffer(data);
  const response = await fetch(url, {
    method,
    redirect: "error",
    headers: {
      Authorization: "Bearer " + process.env.HOSTING_TOKEN,
      "Content-Type": binary ? "application/octet-stream" : "application/json",
    },
    body: binary ? data : JSON.stringify(data),
  });
  if (!response.ok) throw Error(response.status + " " + await response.text());
  if (!binary) return response.json();
}

const headers = config.headers.map(({ source, headers }) => ({
  glob: source,
  headers: Object.fromEntries(headers.map(({ key, value }) => [key, value])),
}));
const version = await request(base + site + "/versions", { config: { headers } });
const upload = await request(base + version.name + ":populateFiles", { files });
for (const hash of upload.uploadRequiredHashes || []) {
  if (!upload.uploadUrl.startsWith("https://upload-firebasehosting.googleapis.com/") || !blobs.has(hash))
    throw Error("Unexpected Firebase upload target");
  await request(upload.uploadUrl + "/" + hash, blobs.get(hash));
}
await request(base + version.name + "?updateMask=status", { status: "FINALIZED" }, "PATCH");
const release = await request(base + site + "/releases?versionName=" + version.name, {
  message: "Dashboard " + process.env.GITHUB_SHA,
});
console.log("Published", release.name);
