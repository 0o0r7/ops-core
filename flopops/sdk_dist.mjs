import { basename, dirname } from "node:path";

export function sdkDistDirectory(resolveModule) {
  const entryDirectory = dirname(resolveModule("@flop-labs/sdk"));
  // The CommonJS export points into dist/bundle, while internal modules live in dist.
  return basename(entryDirectory) === "bundle" ? dirname(entryDirectory) : entryDirectory;
}
