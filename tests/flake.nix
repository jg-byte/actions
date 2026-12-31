# SPDX-License-Identifier: GPL-3.0-only
{
  outputs = { self }:
    let
      archive = system: derivation {
        inherit system;
        name = "test-archive";
        builder = "/bin/sh";
        args = [ "-c" ''printf '%s' "$system" > "$out"'' ];
      };
    in
    {
      packages.x86_64-linux.archive = archive "x86_64-linux";
      packages.aarch64-linux.archive = archive "aarch64-linux";
      checks = self.packages;
    };
}
