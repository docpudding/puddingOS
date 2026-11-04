This module provides access to Godot Engine for your environment. It generally uses more recent versions than what is provided in stable nixpkgs. In addition to providing access to both the standard version and the Mono version of the engine, it also provides the [Voxel Tools](https://voxel-tools.readthedocs.io/en/latest/getting_the_module/) custom build as well as an optional interface for remote debugging.

One thing to note: if you have the vi submodule for Home Manager enabled, you can you use it as your main IDE for GDScript. It works automatically whenever a file within a Godot project is opened. If you are also running Hyprland and using Alacritty as your terminal emulator, then you can configure vi to open through the Godot editor by going to **Editor -> Editor Settings -> Text Editor -> External** and setting these options:

**Exec Path:** `~/.local/bin/godot-nvim` <br>
**Exec Flags:** `{file} {line}` <br>
**Use External Editor:** `true`

There's no reason you couldn't get this running on a setup that doesn't use Hyprland or Alacritty, but that's what I built the godot-nvim script for.
