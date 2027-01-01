# AF Token Audit

**A tiny contract check for design tokens.** Change a palette entry, and see which public aliases actually change. Catch removed paths and type drift before handing a file to another team.

![One palette change affects the button label; four changes, one breaking.](token-audit-preview.svg)

Python 3.10+ · standard library · MIT · local, read-only

[Complete ZIP (examples, tests, and source)](af-token-audit.zip) · [SHA-256](SHA256SUMS) · 42 offline tests passed

Verify the checksum, extract the complete ZIP into a new directory, then run these examples from its `af-token-audit/` folder. This repository page includes the CLI source; the complete ZIP contains the nested examples and tests.

```sh
python token_audit.py check examples/before.json
python token_audit.py diff examples/before.json examples/after.json --fail-on never
```

```text
added    button.icon
value    button.label
value    palette.ink
removed  radius.small
4 changes, 1 breaking
```

**Input.** One JSON document per snapshot; nested groups, inherited `$type`, `$value` leaves and whole-value aliases such as `"{palette.ink}"`. Untyped aliases inherit the target type; literal tokens need a type. Tokens compare by effective type and value: metadata, object ordering, and equivalent alias rewrites do not produce noise. Input errors identify the first problem; a broken comparison says which snapshot failed.

**Scope.** This is a contract checker, not a DTCG conformance or color/typography validator. It does not merge files, guess renames, evaluate string interpolation, or resolve JSON Pointers, component aliases, `$root`, or `$extends`. Unsupported reference mechanisms are rejected; embedded text stays literal. Maximum 4 MiB per file, 64 levels for groups and values. No network, plug-ins or third-party packages.

**CI.** Add `--json` after the subcommand. Exit 0: valid / gate passed. Exit 1: change policy failed (removed or retyped token by default; `--fail-on any` also gates value changes and additions). Exit 2: invalid input or usage. `--fail-on never` still rejects invalid input. In JSON, `ok` indicates a valid comparison, independently of the change policy. Run tests: `python -m unittest discover -s tests -v`.

---

### По-русски

Проверяет контракт между двумя версиями дизайн-токенов. Если изменили цвет палитры, покажет и зависящий от него `button.label`; если удалили радиус или поменяли тип, по умолчанию остановит CI. Перестановка ключей, смена описания и замена ссылки на равнозначную не считаются регрессией.

Запуск без установки: первая команда выше проверяет один файл, вторая показывает различия двух версий. Для автоматизации добавьте `--json`. Код 0 означает успех, 1 — несовместимое изменение согласно выбранному правилу, 2 — ошибку входных данных или вызова. Поддерживаются группы, унаследованные типы и ссылки на целые токены; это не полная проверка стандарта DTCG.


## Trace a change · Найти источник изменения

Если diff показал изменение `button.label`, найдите токен, от которого зависит его значение.
If a changed alias appears in the diff, trace it to its defining token:

```sh
python token_audit.py trace examples/after.json button.label
```

With the bundled example: `button.label -> palette.ink (color)`. Add `--json` for the chain,
origin and effective type. A literal token is its own origin. Checks the complete input
graph before tracing; an unknown path or invalid document exits 2. Compare traces for
both snapshots if you need to see whether an alias was rewired.

