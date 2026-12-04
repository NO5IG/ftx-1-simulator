{
  description = "FTX-1 simulator: the radio's real firmware on emulated CPUs";

  # The one Nix interface of this repository:
  #   nix build / nix run / nix run .#cosim   the simulator, built in the store
  #   nix develop                             everything needed to work in the tree
  #   nix flake check                         a short boot to the VFO screen
  inputs.nixpkgs.url = "github:NixOS/nixpkgs/nixpkgs-unstable";

  outputs = { self, nixpkgs }:
    let
      lib = nixpkgs.lib;
      systems = [ "x86_64-linux" "aarch64-linux" ];
      forAllSystems = f: lib.genAttrs systems (system: f system nixpkgs.legacyPackages.${system});

      # Source for the package: the checkout minus anything built, generated,
      # or not needed to build and run.
      src = lib.cleanSourceWith {
        name = "ftx1-sim-source";
        src = ./.;
        filter = path: type:
          let
            rel = lib.removePrefix (toString ./. + "/") (toString path);
            base = baseNameOf path;
          in
          !(
            base == "__pycache__"
            || base == "result" || lib.hasPrefix "result-" base
            || base == ".git" || base == ".jj"
            || lib.hasSuffix ".so" base || lib.hasSuffix ".o" base
            || lib.hasSuffix ".zip" base || lib.hasSuffix ".pyc" base
            || lib.hasSuffix ".flat" base
            || builtins.elem rel [
              "firmware"
              "sdcard"
              "work"
              "main/rx/gen"
              "flake.nix"
              "nix"
              "flake.lock"
            ]
          );
      };

      # Cross binutils for reading the firmware: rx-elf-objdump for MAIN.
      # (The display is ARM and the DSP unit Cortex-M33: capstone in the dev
      # shell disassembles those.)  Nothing here is needed to build or run.
      binutils = pkgs: {
        rx-binutils = pkgs.callPackage ./nix/cross-binutils.nix { target = "rx-elf"; };
        # for the DSP unit's HiFi4 program: the generic Xtensa core only, so the
        # base instructions disassemble and the HiFi ones show as unknown
        xtensa-binutils = pkgs.callPackage ./nix/cross-binutils.nix { target = "xtensa-elf"; };
      };

      # The radio's own scalable font is not in the update package; the display
      # model draws those texts with this one (sim/ftx1sim/fontsub.py).
      font = pkgs: "${pkgs.dejavu_fonts}/share/fonts/truetype/DejaVuSansCondensed-Bold.ttf";

      runtimePython = pkgs: pkgs.python3.withPackages (p: [ p.unicorn p.numpy p.pillow ]);

      mkSim = pkgs:
        let
          python = runtimePython pkgs;
          runtimePath = lib.makeBinPath [ pkgs.dosfstools pkgs.mtools ];
        in
        pkgs.stdenv.mkDerivation {
          pname = "ftx1-sim";
          version = "0.1";
          inherit src;

          nativeBuildInputs = [ python pkgs.makeWrapper ];
          enableParallelBuilding = true;

          # The Python finds the library next to its modules and the firmware
          # relative to the tree's root, so install the tree as it is.
          installPhase = ''
            runHook preInstall
            share=$out/share/ftx1-sim
            mkdir -p $share $out/bin
            cp -r . $share/
            ${python}/bin/python3 -m compileall -q --invalidation-mode unchecked-hash $share

            wrap() {
              makeWrapper ${python}/bin/python3 $out/bin/$1 \
                --add-flags "$share/$2" \
                --prefix PATH : ${runtimePath} \
                --set-default FTX1_FONT ${font pkgs}
            }
            wrap ftx1-cosim system/cosim.py
            wrap ftx1-web system/web/server.py
            wrap ftx1-fw tools/ftx1_fw.py
            wrap ftx1-backup tools/ftx1_backup.py
            runHook postInstall
          '';

          meta.mainProgram = "ftx1-web";
        };
    in
    {
      packages = forAllSystems (system: pkgs: binutils pkgs // rec {
        ftx1-sim = mkSim pkgs;
        default = ftx1-sim;
      });

      apps = forAllSystems (system: pkgs:
        let
          app = name: description: {
            type = "app";
            program = "${self.packages.${system}.default}/bin/${name}";
            meta = { inherit description; };
          };
        in
        rec {
          web = app "ftx1-web" "Web front panel for the simulated radio";
          cosim = app "ftx1-cosim" "Command-line run of the simulated radio";
          default = web;
        });

      # Everything needed to build, run and disassemble in the tree:
      # `nix develop -c make` builds the RX core.
      devShells = forAllSystems (system: pkgs: {
        default = pkgs.mkShell {
          FTX1_FONT = font pkgs;
          packages = [
            pkgs.gcc
            pkgs.gnumake
            pkgs.dosfstools
            pkgs.mtools
            pkgs.file
            pkgs.poppler-utils
            (pkgs.python3.withPackages (p: [ p.unicorn p.numpy p.pillow p.capstone ]))
          ] ++ builtins.attrValues (binutils pkgs);
        };
      });

      # A four-second boot: the display and MAIN firmware start, exchange their
      # power-on frames, and MAIN answers CAT.
      checks = forAllSystems (system: pkgs: {
        smoke = pkgs.runCommand "ftx1-sim-smoke" { } ''
          export HOME=$TMPDIR
          cd $TMPDIR
          ${self.packages.${system}.default}/bin/ftx1-cosim \
            --seconds 4 --cat 3.5:ID --screenshot lcd.png 2>&1 | tee log
          test -s lcd.png
          grep -q 'ID0840;' log
          mkdir $out
          cp log lcd.png $out/
        '';
      });
    };
}
