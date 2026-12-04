// Runs the Khronos glTF-Validator on one file and prints a compact JSON summary.
//   NODE_PATH=/opt/zek/node/node_modules node tools/validation/gltf_validate.js <file.glb>
const fs = require("fs");
const validator = require("gltf-validator");

const file = process.argv[2];
validator
  .validateBytes(new Uint8Array(fs.readFileSync(file)), { maxIssues: 200 })
  .then((report) => {
    const messages = report.issues.messages.map((m) => ({
      code: m.code, severity: m.severity, pointer: m.pointer, message: m.message,
    }));
    console.log(JSON.stringify({
      validator: report.validatorVersion,
      errors: report.issues.numErrors,
      warnings: report.issues.numWarnings,
      infos: report.issues.numInfos,
      hints: report.issues.numHints,
      messages,
      info: report.info,
    }));
  })
  .catch((error) => {
    console.log(JSON.stringify({ errors: 1, fatal: String(error) }));
    process.exit(1);
  });
