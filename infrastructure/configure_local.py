"""Create a private Compose environment with fresh local secrets; never overwrite it."""
from pathlib import Path
import os
import secrets


def main():
    root = Path(__file__).resolve().parents[1]
    target = root / '.env'
    template = (root / '.env.example').read_text()
    password = secrets.token_hex(24)
    local_settings = {
        "ENVIRONMENT": "development",
        "PUBLIC_URL": "http://localhost:8080",
        "COOKIE_SECURE": "false",
        "SECRET_KEY": secrets.token_hex(32),
        "POSTGRES_PASSWORD": password,
        "DATABASE_URL": f"postgresql+psycopg://tera:{password}@postgres:5432/tera",
        "SMTP_HOST": "mailpit",
        "SMTP_PORT": "1025",
        "SMTP_TLS": "false",
        "MAIL_FROM": "TERA <no-reply@tera.local>",
        "ROUTING_PROVIDER": "straight_line",
    }
    config = []
    for line in template.splitlines():
        key, separator, _ = line.partition("=")
        config.append(f"{key}={local_settings.pop(key)}" if separator and key in local_settings else line)
    config.extend(f"{key}={value}" for key, value in local_settings.items())
    try:
        fd = os.open(target, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    except FileExistsError:
        raise SystemExit('.env already exists; left unchanged. Edit it if you need to change provider settings.')
    with os.fdopen(fd, 'w') as output:
        output.write("\n".join(config) + "\n")
    print('Created private .env with fresh application/database secrets. Add provider credentials locally before starting Compose.')


if __name__ == '__main__':
    main()
