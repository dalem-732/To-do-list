const fs = require("fs");
const path = require("path");

const file = path.join(__dirname, "..", "node_modules", "tar", "dist", "commonjs", "index.min.js");
if (fs.existsSync(file)) {
  const source = fs.readFileSync(file, "utf8");
  if (!source.includes("module.exports.default = module.exports")) {
    fs.appendFileSync(file, "\nmodule.exports.default = module.exports;\n");
  }
}
