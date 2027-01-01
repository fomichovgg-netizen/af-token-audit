# AF Token Audit · Start here

This offline Python CLI checks effective design-token values, aliases, and breaking changes. It is not an installed agent skill.

1. Download the [complete ZIP](af-token-audit.zip) and [SHA-256](SHA256SUMS); verify the checksum and extract into a fresh user-approved directory. Refuse absolute paths, traversal and symlinks.
2. Read the extracted README and inspect the Python source. Python 3.10+ only; no external dependencies.
3. From `af-token-audit/`, run `python token_audit.py check examples/before.json` and `python token_audit.py diff examples/before.json examples/after.json --fail-on never`. The latter reports four changes, including one breaking change. Then run `python token_audit.py trace examples/after.json button.label` to locate the source token.
4. Only with project scope authorized, compare two local JSON token snapshots. Add `--json` after the subcommand for automation. No external API or installation is required. This is not a full DTCG validator.

В чат-режиме без доступа к файлам объясните проверку, не обещайте запуск. Не добавляйте права доступа автоматически.
