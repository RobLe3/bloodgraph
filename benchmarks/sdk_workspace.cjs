"use strict";

// Benchmark only. Record the optional companion that the SDK actually
// loaded, not an environment variable or an unused file on disk.
const fs = require("node:fs");
const path = require("node:path");
const { createHash } = require("node:crypto");

module.exports = function workspace(root) {
  const dir = path.join(root, "sdk/node");
  require(dir);
  const addon = path.join(dir, "dist/workspace.node");
  const loaded = require.cache[addon];
  if (!loaded) return {};
  if (typeof loaded.exports.same !== "function") throw Error("inactive workspace helper");
  return { workspace: createHash("sha256").update(fs.readFileSync(addon)).digest("hex") };
};
