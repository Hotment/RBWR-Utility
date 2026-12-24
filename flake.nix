{
  description = "RBWR Desktop Overlay";

  inputs = {
    nixpkgs.url = "github:NixOS/nixpkgs/nixos-unstable";
    flake-utils.url = "github:numtide/flake-utils";
  };

  outputs =
    {
      self,
      nixpkgs,
      flake-utils,
    }:
    let
      systems = [ "x86_64-linux" ];
    in
    flake-utils.lib.eachSystem systems (
      system:
      let
        pkgs = import nixpkgs { inherit system; };

        runtimeDeps = with pkgs; [
          icu
          fontconfig
          freetype
          zlib
          expat
          libGL
          libICE
          libSM
          libxkbcommon
          wayland
          libx11
          libxext
          libxrender
          libxrandr
          libxinerama
          libxi
          libxcursor
        ];

        rbwrOverlay =
          (pkgs.buildDotnetModule.override {
            addNuGetDeps = pkgs.dotnetCorePackages.addNuGetDeps.override {
              fetchNupkg = pkgs.dotnetCorePackages.fetchNupkg.override {
                allowSdkPackages = true;
              };
            };
          })
            (finalAttrs: {
              pname = "RbwrOverlay";
              name = finalAttrs.pname;

              src = ./RbwrOverlay;

              projectFile = "./RbwrOverlay.UI/RbwrOverlay.UI.csproj";

              nugetDeps = ./RbwrOverlay/deps.json;

              dotnet-sdk = pkgs.dotnetCorePackages.sdk_10_0;
              dotnet-runtime = pkgs.dotnetCorePackages.runtime_8_0;

              selfContainedBuild = true;

              dotnetBuildFlags = [
                "-p:DefineConstants=NIX"
              ];

              inherit runtimeDeps;

              executables = [ finalAttrs.pname ];

              nativeBuildInputs = with pkgs; [
                copyDesktopItems
              ];

              desktopItems = [
                (pkgs.makeDesktopItem {
                  name = "rbwr-overlay";
                  desktopName = "RBWR APRM Calculator";
                  comment = "RBWR APRM Calculator";
                  exec = finalAttrs.pname;
                  terminal = false;
                  categories = [ "Utility" ];
                })
              ];

              meta = {
                description = "RBWR APRM Calculator";
                mainProgram = finalAttrs.pname;
                license = pkgs.lib.licenses.mit;
              };
            });

      in
      {
        packages = {
          default = rbwrOverlay;
          inherit (rbwrOverlay) fetch-deps;
        };

        devShells.default = pkgs.mkShell {
          packages =
            with pkgs;
            [
              (
                with pkgs.dotnetCorePackages;
                combinePackages [
                  sdk_10_0
                  runtime_8_0
                ]
              )
            ]
            ++ runtimeDeps;

          shellHook = ''
            export LD_LIBRARY_PATH="${pkgs.lib.makeLibraryPath runtimeDeps}:$LD_LIBRARY_PATH"
          '';
        };
      }
    );
}
