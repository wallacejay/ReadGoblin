# Building and verifying the portable Windows bundle

The portable build is produced by a public GitHub Actions workflow
([`.github/workflows/release.yml`](../.github/workflows/release.yml)) from a clean Windows machine, so the
`.exe` can be traced back to the exact commit it came from. This page explains how to verify a download and how
to build the same bundle yourself.

## What the bundle contains

- The frozen application (PyInstaller, `ReadGoblin.spec`) and its Python dependencies.
- `piper.exe` from the [Piper 2023.11.14-2 release](https://github.com/rhasspy/piper/releases/tag/2023.11.14-2).
- The English starter voice `en_US-ljspeech-medium`, pinned by SHA-256 in the workflow
  (from [rhasspy/piper-voices](https://huggingface.co/rhasspy/piper-voices), tag `v1.0.0`). Every other voice,
  Spanish included, is installed from the first-run setup or **Tools → Voice Manager**.
- No translation models: install them from **Tools → Manage Translation Models...**.

Everything lives inside the `_internal` folder next to `ReadGoblin.exe`.

## Verify a download

1. **Checksum.** Compare the zip with the `.sha256` file published next to it:
   ```powershell
   Get-FileHash .\ReadGoblin-vX.Y.Z-beta-windows-portable-full.zip -Algorithm SHA256
   ```
2. **Build provenance.** With the [GitHub CLI](https://cli.github.com/), confirm the zip was built by this
   repository's workflow:
   ```powershell
   gh attestation verify .\ReadGoblin-vX.Y.Z-beta-windows-portable-full.zip --repo wallacejay/ReadGoblin
   ```
3. **Read the build log.** Every step of the build is public under the repository's **Actions** tab.

Windows SmartScreen or an antivirus may warn about the `.exe`: it is not code-signed, and PyInstaller bundles are
a common false positive. Verifying the checksum and attestation above is the way to confirm what you downloaded.

## Build it yourself

Requirements: Windows 10/11, Python 3.12, Git.

```powershell
git clone https://github.com/wallacejay/ReadGoblin.git
cd ReadGoblin
git checkout vX.Y.Z-beta

python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -e .
pip install pyinstaller
```

Download Piper and the English starter voice (keep the file names; the workflow lists the expected SHA-256 values):

```powershell
New-Item -ItemType Directory -Force -Path piper_bin, voices
Invoke-WebRequest https://github.com/rhasspy/piper/releases/download/2023.11.14-2/piper_windows_amd64.zip -OutFile piper.zip
Expand-Archive piper.zip -DestinationPath piper_extracted -Force
Move-Item piper_extracted\piper\* piper_bin\ -Force
Invoke-WebRequest https://huggingface.co/rhasspy/piper-voices/resolve/v1.0.0/en/en_US/ljspeech/medium/en_US-ljspeech-medium.onnx -OutFile voices\en_US-ljspeech-medium.onnx
Invoke-WebRequest https://huggingface.co/rhasspy/piper-voices/resolve/v1.0.0/en/en_US/ljspeech/medium/en_US-ljspeech-medium.onnx.json -OutFile voices\en_US-ljspeech-medium.onnx.json
```

Build:

```powershell
pyinstaller ReadGoblin.spec --noconfirm --clean
```

The result is `dist\ReadGoblin\ReadGoblin.exe`. The release workflow then adds `LICENSE`, `THIRD-PARTY-NOTICES.md` and the
`licenses\` folder (GPL/LGPL texts and `scripts\collect_licenses.py` output); do the same for a build you share. `ReadGoblin.spec` bundles only the starter voice listed in
`PORTABLE_VOICES`, whatever else is in your local `voices\` folder, and refuses to build without `piper_bin\piper.exe`.

## Publishing a release (maintainers)

GitHub only creates the attestation in a public repository (Free, Pro and Team plans): in a private
repository the workflow skips that step. Test the build with a manual run first, and push the release
tag once the repository is public so the published zip is attested.

1. Push the release tag (`git push origin vX.Y.Z-beta`). The workflow builds the bundle, attests it and creates a
   **draft** pre-release containing the zip and its checksum.
2. Download the zip from the draft, run `ReadGoblin.exe` and read a short document.
3. Publish the draft.

To test the build without a release, run the workflow manually from the **Actions** tab; the zip is attached to the
run as an artifact for 14 days.
