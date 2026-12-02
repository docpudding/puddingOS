{
    pkgs,
    lib,
    config,
    ...
}: let
    python = pkgs.python3.withPackages (ps: [ps.click]);
    pos-cmd = pkgs.stdenv.mkDerivation {
        name = "pos";
        src = ./.;
        buildInputs = [python];
        installPhase = ''
            mkdir -p $out/lib/pos $out/bin
            cp pos.py $out/lib/pos/
            cp static.py $out/lib/pos/
            cat > $out/bin/pos <<EOF
            #!${python}/bin/python3
            import sys
            sys.path.insert(0, "$out/lib/pos")
            from pos import cmd
            cmd()
            EOF
            chmod +x $out/bin/pos
        '';
    };
in {
    config = lib.mkMerge [
        (lib.mkIf config.pos.enable {
            environment.systemPackages = [
                pos-cmd
            ];
        })
    ];
}
