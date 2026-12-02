This module provides access to Godot Engine for your environment. It generally uses more recent versions than what is provided in stable nixpkgs. In addition to providing access to both the standard version and the Mono version of the engine, it also provides the [Voxel Tools](https://voxel-tools.readthedocs.io/en/latest/getting_the_module/) custom build as well as an optional interface for remote debugging.

## Neovim IDE

If you also have the vi submodule enabled, you can you use it as your main IDE for GDScript. It works automatically whenever a file within a Godot project is opened. If you are also running Hyprland and using Alacritty as your terminal emulator, then you can configure vi to open through the Godot editor by going to **Editor -> Editor Settings -> Text Editor -> External** and setting these options:

**Exec Path:** `~/.local/bin/godot-nvim` <br>
**Exec Flags:** `{file} {line}` <br>
**Use External Editor:** `true`

There's no reason you couldn't get this running on a setup that doesn't use Hyprland or Alacritty, but that's what I built the godot-nvim script for.

## Remote Debug

Enabling any of the engine versions also gives you access to the `godot-rdb` command for remote debugging. For arguments, the command takes in an SSH remote followed by a Godot project path. For example, if you wanted to edit on `machine-a` and run/debug on `machine-b`, you would run the following on `machine-b`:

```bash
godot-rdb user@machine-b ~/some-godot-project/
```

In order for this to work, both machines need to have the same version of Godot installed. Additionally, the editor machine needs to have firewall ports opened for the remote debug (by default this should be 6007 or 6008, check Godot's editor settings if unsure). There are two reasons why this is not set automatically, the first being that users may wish to change the remote debug port. The second reason is that doing so would require moving this module from Home Manager to NixOS, which would prevent it from being used on non-NixOS devices that may be desirable for game testing, such as a Steam Deck or a Mac.
