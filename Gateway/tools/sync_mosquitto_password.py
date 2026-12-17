"""Create or update the Mosquitto account used by the local Gateway."""
import argparse
from pathlib import Path
import subprocess
import tempfile

from Gateway.config.runtime import ROOT, get_settings


PASSWORD_FILE = ROOT / "Infrastructure/mosquitto/private/passwd"


def sync_password(executable: Path) -> None:
    mqtt = get_settings()["mqtt"]
    username = mqtt["username"]
    password = mqtt["password"]
    if any(char in username for char in ":\r\n\0"):
        raise ValueError("mqtt.username cannot contain a colon, newline or NUL")
    if not password or any(char in password for char in "\r\n\0"):
        raise ValueError("mqtt.password must be nonempty and cannot contain a newline or NUL")

    # Send the private value through stdin and keep only the generated hash.
    result = subprocess.run(
        [str(executable.resolve()), "-c", "-", username],
        input=f"{password}\n{password}\n".encode("utf-8"),
        capture_output=True,
        check=True,
        timeout=10,
    )
    prefix = username.encode("utf-8") + b":"
    hashes = [line for line in result.stdout.splitlines() if line.startswith(prefix + b"$")]
    if len(hashes) != 1:
        raise ValueError("mosquitto_passwd did not produce a password hash")

    PASSWORD_FILE.parent.mkdir(parents=True, exist_ok=True)
    existing = PASSWORD_FILE.read_bytes().splitlines() if PASSWORD_FILE.exists() else []
    lines = [line for line in existing if not line.startswith(prefix)] + hashes
    output = tempfile.NamedTemporaryFile(dir=PASSWORD_FILE.parent, delete=False)
    temporary = Path(output.name)
    try:
        with output:
            output.write(b"\n".join(lines) + b"\n")
        temporary.replace(PASSWORD_FILE)
    finally:
        temporary.unlink(missing_ok=True)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("executable", type=Path, help="Path to mosquitto_passwd.exe")
    args = parser.parse_args()
    try:
        sync_password(args.executable)
    except (OSError, ValueError, subprocess.SubprocessError) as error:
        parser.exit(1, f"Cannot update Mosquitto password file: {error}\n")
    print(f"Mosquitto password file ready: {PASSWORD_FILE}")


if __name__ == "__main__":
    main()
