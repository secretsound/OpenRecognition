# OpenRecognition — Home Assistant integration

Custom component for [OpenRecognition](https://github.com/secretsound/OpenRecognition). It lives in this repository under `src/ha`.

Wyoming Assist STT (speaker ID before upstream STT) is provided by the **main OpenRecognition service** — see [docs/wyoming-assist.md](docs/wyoming-assist.md).

## Install

1. Run OpenRecognition (see project root `README.md`). Enable **Integrations → Wyoming** if you use Assist voice.
2. Copy the component into Home Assistant:

   ```bash
   cp -a src/ha/custom_components/openrecognition \
     /config/custom_components/openrecognition
   ```

3. Restart Home Assistant → **Settings → Devices & services → Add integration → OpenRecognition**.
4. Enter the service URL and an API key with `read` + `recognize` scopes (`admin` if webhook auto-registration is enabled).
5. Open **Configure** and map each enrolled label to a Home Assistant `person` entity. Voice and face samples are added in OpenRecognition.

Requires Home Assistant 2024.11 or newer.

## API version

This integration targets OpenRecognition API **v1** (`GET /v1/capabilities`). Pin compatible service versions in `custom_components/openrecognition/manifest.json` (`openrecognition_api_version`).

## Split checklist (future repo)

- [ ] New git repository + `hacs.json` (category: integration)
- [ ] CI: `pytest` in `src/ha/tests`, `ruff`; no ONNX / FastAPI deps
- [ ] Issue tracker separate from core service
- [ ] Document minimum OpenRecognition version per release
- [ ] Remove symlink instructions; publish via HACS default repo

## Layout

| Path | Purpose |
|------|---------|
| `custom_components/openrecognition/` | HA custom component |
| `docs/` | Assist pipeline, automations, Wyoming (core service) |
| `tests/` | API client unit tests (no HA runtime required) |

## Docs

- [Assist voice pipeline](docs/assist-pipeline.md)
- [Automation examples](docs/automations.md)
- [Wyoming Assist STT (core service)](docs/wyoming-assist.md)
