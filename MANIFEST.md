# MANIFEST

Maintainer: Andrew Morrissey (github.com/ASM-21, ORCID 0009-0004-8758-2687).
Personal project, not employer work. See the disclaimer in the README.

This is a single git repository containing three independently installable
studies. The histories of the three were developed separately and merged here
with their commits preserved, so the rescoping of claims against the literature
is inspectable rather than squashed away.

| study | package | tests | checked claims |
|---|---|---|---|
| hc-sweep | `hcsweep` | 57 | 18 |
| carbon-signal-atlas | `gridsignal` | 42 | 15 |
| tariff-explorer | `tarifflab` | 48 | 15 |
| **total** | | **147** | **48** |

## Verification

`./verify_all.sh` builds a throwaway venv, installs all three, and runs every
test suite and README claim guard. The same sequence runs in CI on every push
(`.github/workflows/ci.yml`), which additionally scans for named utilities,
internal-document markers and committed credentials.

## Licensing

Apache-2.0 throughout. `carbon-signal-atlas/data/` redistributes CarbonCast
(Apache-2.0); see `NOTICE`.
