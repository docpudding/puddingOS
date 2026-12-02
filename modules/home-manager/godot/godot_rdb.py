import click
from sys import argv
from os import path, system
from subprocess import run, CompletedProcess
from time import sleep
from typing import Any
from zlib import crc32
from vdf import binary_loads, binary_dumps

data_subdirectory: str = ".local/state/godot-rdb"
shortcut_name: str = "Godot RDB"
binary_flags: tuple[str, ...] = ("--voxel", "--mono", "--steam")


@click.command(context_settings=dict(ignore_unknown_options=True))
@click.pass_context
@click.option("--voxel", is_flag=True, help="Run with the Voxel Tools build of Godot.")
@click.option("--mono", is_flag=True, help="Run with the Mono (C#) build of Godot.")
@click.option("--steam", is_flag=True, help="Launch through Steam as a non-Steam game.")
@click.argument("remote", default="", required=False)
@click.argument("project_path", default="", required=False)
@click.argument("extra_args", nargs=-1, required=False)
def cmd(
    ctx: click.Context,
    voxel: bool,
    mono: bool,
    steam: bool,
    remote: str,
    project_path: str,
    extra_args: tuple[str, ...],
) -> None:
    """Run and debug a Godot project on a remote machine."""
    if len(project_path) == 0 or len(remote) == 0:
        click.echo(ctx.get_help())
        return

    if voxel and mono:
        raise click.UsageError("--voxel and --mono cannot be used together.")

    # Reconstruct the "--" separator used for Godot user arguments (click removes it).
    raw: list[str] = argv[1:]
    if "--" in raw:
        separator_index: int = raw.index("--")
        flag_count: int = sum(
            1 for flag in binary_flags if flag in raw[:separator_index]
        )
        sep: int = separator_index - 2 - flag_count
        godot_args: str = (
            " ".join(extra_args[:sep]) + " -- " + " ".join(extra_args[sep:])
        )
    else:
        godot_args = " ".join(extra_args)

    # Ensure the project path is valid.
    project_directory: str = path.abspath(project_path)
    if not path.exists(f"{project_directory}/project.godot"):
        raise click.UsageError("Not a Godot project.")

    # Select the Godot binary to run on the remote.
    godot_binary: str = "godot-voxel" if voxel else "godot-mono" if mono else "godot"

    # Set up an SSH environment.
    control_path: str = "/tmp/godot-rdb-remote"
    ssh_opts: str = (
        f"-o ControlMaster=auto -o ControlPath={control_path} -o ControlPersist=60"
    )

    # Resolve the remote user's home directory, which also opens the shared connection.
    home_query: CompletedProcess[bytes] = remote_run(ssh_opts, remote, "echo $HOME")
    if home_query.returncode != 0:
        raise click.ClickException(
            f"Could not resolve the home directory on {remote}: {home_query.stderr.decode().strip()}"
        )
    home: str = home_query.stdout.decode().strip()
    state_directory: str = f"{home}/{data_subdirectory}"
    data_directory: str = f"{state_directory}/project"
    godot_command_args: str = (
        f"--path {data_directory}{' ' + godot_args if godot_args else ''}"
    )

    # Ensure data directory exists on remote.
    run_cmd(f'ssh {ssh_opts} {remote} "mkdir -p {data_directory}"')

    # Synchronize project data to the remote destination.
    run_cmd(f"rsync -av --delete {project_directory}/ {remote}:{data_directory}")

    # Close any existing instances on the remote destination.
    run_cmd(f'ssh {ssh_opts} {remote} "pkill godot"')

    # Run the project directly as a user service when Steam is not requested.
    if not steam:
        run_cmd(
            f'ssh {ssh_opts} {remote} "systemd-run --user {godot_binary} {godot_command_args}"'
        )
        return

    # Resolve the absolute binary path so the launcher does not depend on Steam's PATH.
    binary_query: CompletedProcess[bytes] = remote_run(
        ssh_opts, remote, f"command -v {godot_binary}"
    )
    binary_path: str = binary_query.stdout.decode().strip()
    if binary_query.returncode != 0 or len(binary_path) == 0:
        raise click.ClickException(f"{godot_binary} is not installed on {remote}.")

    # Write the launcher script, deferring Steam's preload until the Godot wrapper sets the library path.
    launch_script: str = f"{state_directory}/launch.sh"
    launch_contents: str = (
        "#!/bin/sh\n"
        'export GODOT_RDB_PRELOAD="$LD_PRELOAD"\n'
        "unset LD_PRELOAD\n"
        f"exec {binary_path} {godot_command_args}\n"
    )
    script_upload: CompletedProcess[bytes] = remote_run(
        ssh_opts,
        remote,
        f"cat > {launch_script} && chmod +x {launch_script}",
        launch_contents.encode(),
    )
    if script_upload.returncode != 0:
        raise click.ClickException(
            f"Could not write the launcher script: {script_upload.stderr.decode().strip()}"
        )

    # Derive a stable shortcut ID from the launcher path and shortcut name.
    exe: str = f'"{launch_script}"'
    appid_unsigned: int = crc32(f"{exe}{shortcut_name}".encode()) | 0x80000000
    appid_signed: int = appid_unsigned - (1 << 32)
    game_id: int = (appid_unsigned << 32) | 0x02000000

    # Find every Steam account on the remote.
    userdata_directory: str = f"{home}/.local/share/Steam/userdata"
    users_query: CompletedProcess[bytes] = remote_run(
        ssh_opts, remote, f"ls -1 {userdata_directory}"
    )
    user_ids: list[str] = [
        user_id for user_id in users_query.stdout.decode().split() if user_id.isdigit()
    ]
    if len(user_ids) == 0:
        raise click.ClickException(
            f"No Steam accounts found on {remote}. Log in to Steam there first."
        )

    # Build updated shortcut files for every account that lacks the shortcut.
    pending: dict[str, bytes] = {}
    for user_id in user_ids:
        shortcuts_path: str = f"{userdata_directory}/{user_id}/config/shortcuts.vdf"
        shortcuts_query: CompletedProcess[bytes] = remote_run(
            ssh_opts, remote, f"cat {shortcuts_path}"
        )
        shortcuts: dict[str, Any] = (
            binary_loads(shortcuts_query.stdout)
            if shortcuts_query.returncode == 0 and len(shortcuts_query.stdout) > 0
            else {"shortcuts": {}}
        )
        entries: dict[str, Any] = shortcuts.setdefault("shortcuts", {})
        if any(
            entry.get("appid") in (appid_signed, appid_unsigned)
            for entry in entries.values()
        ):
            continue

        next_key: str = str(
            max((int(key) for key in entries if key.isdigit()), default=-1) + 1
        )
        entries[next_key] = {
            "appid": appid_signed,
            "AppName": shortcut_name,
            "Exe": exe,
            "StartDir": f'"{state_directory}"',
            "icon": "",
            "ShortcutPath": "",
            "LaunchOptions": "",
            "IsHidden": 0,
            "AllowDesktopConfig": 1,
            "AllowOverlay": 1,
            "OpenVR": 0,
            "Devkit": 0,
            "DevkitGameID": "",
            "DevkitOverrideAppID": 0,
            "LastPlayTime": 0,
            "FlatpakAppID": "",
            "tags": {},
        }
        pending[shortcuts_path] = binary_dumps(shortcuts)

    # Install the shortcut, stopping Steam first since it ignores file changes while running.
    if len(pending) > 0:
        click.echo(f"Installing the {shortcut_name} shortcut on {remote}.")
        steam_was_running: bool = (
            remote_run(ssh_opts, remote, "pgrep -x steam").returncode == 0
        )

        if steam_was_running:
            run_cmd(f'ssh {ssh_opts} {remote} "systemd-run --user steam -shutdown"')
            for _ in range(60):
                if remote_run(ssh_opts, remote, "pgrep -x steam").returncode != 0:
                    break
                sleep(0.5)
            else:
                raise click.ClickException(f"Steam did not shut down on {remote}.")

        for shortcuts_path, contents in pending.items():
            write_query: CompletedProcess[bytes] = remote_run(
                ssh_opts,
                remote,
                f"mkdir -p {path.dirname(shortcuts_path)} && cat > {shortcuts_path}",
                contents,
            )
            if write_query.returncode != 0:
                raise click.ClickException(
                    f"Could not write {shortcuts_path}: {write_query.stderr.decode().strip()}"
                )

        # Give Game Mode's session a chance to restart Steam itself before launching.
        if steam_was_running:
            for _ in range(40):
                if remote_run(ssh_opts, remote, "pgrep -x steam").returncode == 0:
                    break
                sleep(0.5)

    # Launch the shortcut through Steam, which also starts Steam if it is not running.
    run_cmd(
        f'ssh {ssh_opts} {remote} "systemd-run --user steam steam://rungameid/{game_id}"'
    )


def remote_run(
    ssh_opts: str, remote: str, command: str, data: bytes = b""
) -> CompletedProcess[bytes]:
    """Run a command on the remote machine and capture its output."""
    return run(
        ["ssh", *ssh_opts.split(), remote, command], input=data, capture_output=True
    )


def run_cmd(cmd: str, silent: bool = False) -> int:
    """Run a command on the Linux terminal."""
    if not silent:
        click.echo(f"> {cmd}")
    return system(cmd)


if __name__ == "__main__":
    cmd()
