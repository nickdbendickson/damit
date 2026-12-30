# Licensing

DamIT is **multi-licensed**, because different parts combine with other software in different ways.
This file is the authoritative map. Full license texts are in [`LICENSES/`](LICENSES/); credits for
third-party software, models and data are in [`docs/THIRD-PARTY.md`](docs/THIRD-PARTY.md).

## The two licenses

| Part of the repo | License | SPDX | Why |
|---|---|---|---|
| **The QGIS plugins** — `damit_catalog/`, `damit_core/`, `damit_data/`, `damit_finder/`, `damit_hazard/`, `damit_hazardlite/`, `damit_pmp/`, `damit_runner/`, `damit_screener/`, `damit_setup/` | **GNU GPL v3.0 or later** | `GPL-3.0-or-later` | Each loads inside QGIS and imports the QGIS Python API (`qgis.*`), which is GPL. A QGIS plugin is a combined work with QGIS, so it must be GPL-compatible — this is also the QGIS plugin-repository requirement. GPL permits commercial use but forbids proprietary (closed-source) forks. |
| **The standalone apps** — `damit_crest/` (desktop app) and `damit_ai/` (Heim + Vor) | **PolyForm Noncommercial 1.0.0** | `LicenseRef-PolyForm-Noncommercial-1.0.0` | These do **not** link the QGIS API in-process — Crest drives QGIS only by running `qgis_process` as a separate program, and the AI tools talk to a local Ollama. Because they stand apart from the GPL code, they can carry a noncommercial license: anyone may use, modify and share them for non-commercial purposes; commercial use needs the author's permission. |

**Exception inside `damit_ai/`:** `damit_ai/heim/tools/dump_damit_algorithm_help.py` imports the QGIS
API when run, so that one file is **GPL-3.0-or-later**, not PolyForm. The rest of `damit_ai/` is PolyForm
Noncommercial.

**Exception inside `damit_runner/`:** `damit_runner/boann/` is the Boann flood engine and BoannGrid, a
byte-for-byte copy of DamSafety Core's Boann (itself a copy of
[nickdbendickson/boann](https://github.com/nickdbendickson/boann)). It is **proprietary**, not GPL.
Its terms are in [`damit_runner/BOANN_LICENSE.txt`](damit_runner/BOANN_LICENSE.txt): all rights reserved,
and no use, copying, modification or distribution without the copyright holder's written permission.
The GPL applies to the Runner's own files; it does not apply to, and does not relicense, Boann. A
DamIT Runner zip that carries that folder keeps those terms.

**Exception inside `damit_crest/`:** the Crest engine core, the files listed in
[`damit_crest/scripts/core-manifest.json`](damit_crest/scripts/core-manifest.json), is **proprietary**, not PolyForm. It
is the same engine, byte for byte, as in the proprietary [DamIT Desk](https://github.com/nickdbendickson/damit-desk). Its
terms are in [`damit_crest/ENGINE_CORE_LICENSE.txt`](damit_crest/ENGINE_CORE_LICENSE.txt): all rights reserved, and no use,
copying, modification or distribution without the copyright holder's written permission. The rest of `damit_crest/` stays
PolyForm Noncommercial. The app does not run without the engine core, so running or sharing a current copy of Crest needs
that permission too. Copies published before this notice keep the PolyForm terms they came with.

## What this means in practice

- You can run, study, modify and redistribute the **plugins** freely, including commercially, but any
  distribution must stay open-source under the GPL (no closed-source forks). Because PierreD holds
  the copyright, he may additionally offer commercial licenses for them.
- You may **not** use the **AI tools**, or the parts of **Crest** outside its engine core, for a commercial purpose
  without permission. The **Crest engine core** needs written permission for any use.
- Every **bundled or downloaded third-party component** (Boann, LISFLOOD-FP, gmsh, QGIS, ANUGA, the Ollama models,
  npm/pip packages, data sources) keeps **its own license**. DamIT's licenses never override them. See
  [`docs/THIRD-PARTY.md`](docs/THIRD-PARTY.md).

## The DaMiT name and logo

The **DaMiT** name and the DaMiT logo/wordmark (`docs/img/`, and each plugin's `icon.svg`) are **not**
covered by either code license. All rights reserved; trademark rights reserved.

> This file describes the maintainer's licensing intent; it is not legal advice. For anything you intend to
> enforce, confirm with a lawyer familiar with open-source and GPL combination.
