"""
Unit tests for Voice Manager, Catalog, Multi-Provider, and Model Downloader.
"""

from pathlib import Path
from unittest.mock import MagicMock, patch

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QLabel, QPushButton

from readgoblin.speech.voice_catalog import (
    BUILTIN_PROVIDERS,
    DEFAULT_VOICE_CATALOG,
    VoiceProvider,
    add_custom_provider,
    filter_catalog,
    get_all_providers,
    get_available_languages,
    get_available_providers,
    is_voice_installed,
    load_custom_providers,
    remove_custom_provider,
    scan_local_provider_folder,
    uninstall_voice,
)
from readgoblin.speech.voices import infer_language_from_path_or_name
from readgoblin.ui.voice_manager_dialog import VoiceDownloadWorker, VoiceManagerDialog


def test_default_catalog_validity():
    """Verify that every entry in the default voice catalog is well-formed and carries a license label."""
    assert len({voice.id for voice in DEFAULT_VOICE_CATALOG}) == len(DEFAULT_VOICE_CATALOG)
    from readgoblin.text.languages import supported_codes

    assert all(voice.language in supported_codes() for voice in DEFAULT_VOICE_CATALOG)

    for voice in DEFAULT_VOICE_CATALOG:
        assert voice.id, "Voice ID must not be empty"
        assert voice.name, "Voice name must not be empty"
        assert voice.language, "Voice language must not be empty"
        assert voice.provider, "Voice provider must not be empty"
        assert voice.gender in ("Male", "Female", "Neutral"), f"Gender should be English: {voice.gender}"
        assert voice.size_mb > 0, "Voice size must be greater than 0"
        # The catalog label is not a verdict on the recordings; the lineage lives in voice_licenses.
        assert voice.license, f"Voice {voice.id} must carry a license label"
        assert voice.onnx_url.startswith("https://")
        assert voice.onnx_url.endswith(".onnx")
        assert voice.json_url.startswith("https://")
        assert voice.json_url.endswith(".json") or voice.json_url.endswith(".txt")


def test_builtin_providers_and_github_urls():
    """Verify built-in providers have official GitHub URLs and permissive licenses."""
    assert len(BUILTIN_PROVIDERS) == 2
    provider_names = [p.name for p in BUILTIN_PROVIDERS]
    assert any("Piper" in p for p in provider_names)
    assert any("Sherpa" in p for p in provider_names)

    for p in BUILTIN_PROVIDERS:
        assert p.github_url.startswith("https://github.com/")
        assert p.license in ("MIT", "Apache-2.0")


def test_catalog_filtering():
    """Test filtering catalog entries by language, provider, and search text."""
    # Filter by language
    es_voices = filter_catalog(language_code="es")
    assert all("es" in v.language for v in es_voices)
    assert len(es_voices) >= 2

    # Filter by provider
    piper_voices = filter_catalog(provider="Piper")
    assert len(piper_voices) >= 10
    sherpa_voices = filter_catalog(provider="Sherpa")
    assert len(sherpa_voices) >= 2

    # Filter by search text
    dave_voices = filter_catalog(query="davefx")
    assert len(dave_voices) >= 1
    assert "davefx" in dave_voices[0].id

    # Non-existent query
    empty = filter_catalog(query="nonexistent_voice_xyz_123")
    assert len(empty) == 0


def test_available_languages_and_providers():
    """Test retrieving unique language and provider lists."""
    langs = get_available_languages()
    lang_codes = [code for code, _ in langs]
    assert "es" in lang_codes
    assert "en" in lang_codes
    assert "fr" in lang_codes

    providers = get_available_providers()
    assert any("Piper" in p for p in providers)
    assert any("Sherpa" in p for p in providers)


def test_custom_provider_lifecycle(monkeypatch):
    """Test adding, persisting, and removing custom providers."""
    # Clean QSettings for test
    from PySide6.QtCore import QSettings
    settings = QSettings("ReadGoblin", "ReadGoblin")
    settings.remove("custom_voice_providers")

    test_provider = VoiceProvider(
        id="test_custom_repo_1",
        name="Community HuggingFace Voices",
        github_url="https://github.com/community/piper-voices",
        license="MIT",
        description="Community repository of Piper models",
        is_custom=True,
        source_type="github",
        source_path="https://github.com/community/piper-voices",
    )

    add_custom_provider(test_provider)
    loaded = load_custom_providers()
    assert any(p.id == "test_custom_repo_1" for p in loaded)
    assert any(p.name == "Community HuggingFace Voices" for p in loaded)

    all_provs = get_all_providers()
    assert any(p.id == "test_custom_repo_1" for p in all_provs)

    remove_custom_provider("test_custom_repo_1")
    loaded_after = load_custom_providers()
    assert not any(p.id == "test_custom_repo_1" for p in loaded_after)


def test_scan_local_provider_folder(tmp_path: Path):
    """Test scanning a local directory for ONNX models as custom provider voices."""
    # Create fake onnx voice and metadata
    (tmp_path / "es_ES-custom-narrator.onnx").write_bytes(b"dummy_weights")
    (tmp_path / "es_ES-custom-narrator.onnx.json").write_text('{"language": {"code": "es_ES"}}', encoding="utf-8")

    discovered = scan_local_provider_folder(tmp_path, provider_name="Local Narration")
    assert len(discovered) == 1
    voice = discovered[0]
    assert voice.id == "es_ES-custom-narrator"
    assert voice.language == "es"
    assert voice.provider == "Local Narration"
    assert voice.onnx_url.startswith("file:")


def test_is_voice_installed(tmp_path: Path):
    """Test verification of voice installation in target directory."""
    voice_id = "es_ES-davefx-medium"
    assert not is_voice_installed(voice_id, [tmp_path])

    # Only .onnx -> not installed
    (tmp_path / f"{voice_id}.onnx").write_bytes(b"dummy")
    assert not is_voice_installed(voice_id, [tmp_path])

    # Both .onnx and .onnx.json -> installed
    (tmp_path / f"{voice_id}.onnx.json").write_text("{}", encoding="utf-8")
    assert is_voice_installed(voice_id, [tmp_path])


def test_uninstall_voice(tmp_path: Path):
    """Test deletion of local model files when uninstalling a voice."""
    voice_id = "es_ES-davefx-medium"
    onnx_file = tmp_path / f"{voice_id}.onnx"
    json_file = tmp_path / f"{voice_id}.onnx.json"

    # Non-existent files return False
    assert not uninstall_voice(voice_id, tmp_path)

    # Create dummy files
    onnx_file.write_bytes(b"model")
    json_file.write_text("{}", encoding="utf-8")
    assert is_voice_installed(voice_id, tmp_path)

    # Uninstall removes files
    assert uninstall_voice(voice_id, tmp_path) is True
    assert not onnx_file.exists()
    assert not json_file.exists()
    assert not is_voice_installed(voice_id, tmp_path)


def test_infer_language_from_path_or_name(tmp_path: Path):
    """Test language inference from .onnx.json metadata with regex fallback."""
    # Case 1: .onnx.json with language code
    json_path = tmp_path / "custom_voice.onnx.json"
    json_path.write_text('{"language": {"code": "es_ES"}}', encoding="utf-8")
    onnx_path = tmp_path / "custom_voice.onnx"
    assert infer_language_from_path_or_name(onnx_path) == "es"

    # Case 2: No json file, parse name pattern
    assert infer_language_from_path_or_name(Path("es_MX-ald-medium.onnx")) == "es"
    assert infer_language_from_path_or_name(Path("en_US-lessac-high.onnx")) == "en"

    # Case 3: Fallback unknown -> default "en"
    assert infer_language_from_path_or_name(Path("robot_voice.onnx")) == "en"


def test_voice_download_worker_atomic_success(tmp_path: Path):
    """Test that VoiceDownloadWorker downloads to .tmp files first, then renames upon completion."""
    voice = DEFAULT_VOICE_CATALOG[0]
    worker = VoiceDownloadWorker(voice, target_dir=tmp_path)

    fake_json = b'{"audio": {"sample_rate": 22050}}'
    fake_onnx = b"\x08\x07\x12\x08readgoblin" + b"\x00" * 2048

    mock_resp_json = MagicMock()
    mock_resp_json.geturl.return_value = voice.json_url
    mock_resp_json.headers = {"Content-Length": str(len(fake_json))}
    mock_resp_json.read.side_effect = [fake_json, b""]
    mock_resp_json.__enter__.return_value = mock_resp_json

    mock_resp_onnx = MagicMock()
    mock_resp_onnx.geturl.return_value = voice.onnx_url
    mock_resp_onnx.headers = {"Content-Length": str(len(fake_onnx))}
    mock_resp_onnx.read.side_effect = [fake_onnx, b""]
    mock_resp_onnx.__enter__.return_value = mock_resp_onnx

    mock_opener = MagicMock()
    mock_opener.open.side_effect = [mock_resp_json, mock_resp_onnx]
    with patch("readgoblin.ui.voice_manager_dialog.create_safe_opener", return_value=mock_opener):
        completed_results = []
        progress_values = []

        worker.download_completed.connect(lambda vid, ok, err: completed_results.append((vid, ok, err)))
        worker.progress.connect(lambda pct, d, t: progress_values.append(pct))

        worker.run()

        # Both final files should exist
        assert (tmp_path / f"{voice.id}.onnx").exists()
        assert (tmp_path / f"{voice.id}.onnx.json").exists()

        # No .tmp files left over
        assert not (tmp_path / f"{voice.id}.onnx.tmp").exists()
        assert not (tmp_path / f"{voice.id}.onnx.json.tmp").exists()

        assert len(completed_results) == 1
        assert completed_results[0] == (voice.id, True, "")
        assert len(progress_values) > 0


def test_voice_download_worker_cancellation(tmp_path: Path):
    """Test that canceling a download cleans up temporary .tmp files."""
    voice = DEFAULT_VOICE_CATALOG[0]
    worker = VoiceDownloadWorker(voice, target_dir=tmp_path)

    # Pre-create a .tmp file to verify cleanup
    tmp_file = tmp_path / f"{voice.id}.onnx.tmp"
    tmp_file.write_bytes(b"partial")

    worker.cancel()
    assert worker._is_cancelled is True

    # Run should abort immediately
    completed_results = []
    worker.download_completed.connect(lambda vid, ok, err: completed_results.append((vid, ok, err)))
    worker.run()

    assert not tmp_file.exists()


def test_voice_manager_dialog_ui(qapp, tmp_path: Path, monkeypatch):
    """Test VoiceManagerDialog initialization, 6 columns, search filtering, provider buttons, and uninstall."""
    # Pre-install one voice
    installed_id = DEFAULT_VOICE_CATALOG[0].id
    (tmp_path / f"{installed_id}.onnx").write_bytes(b"dummy")
    (tmp_path / f"{installed_id}.onnx.json").write_text("{}", encoding="utf-8")

    monkeypatch.setattr("readgoblin.ui.voice_manager_dialog.get_voices_dir", lambda: tmp_path)

    dlg = VoiceManagerDialog()
    assert "Voice Manager" in dlg.windowTitle()
    assert dlg.tabs.count() == 2
    assert "Catalog" in dlg.tabs.tabText(0)
    assert "Providers" in dlg.tabs.tabText(1)

    # Check Providers tab table (5 columns: Name, Repository, Voices, Status, Actions)
    assert dlg.providers_table.columnCount() == 5
    prov_headers = [dlg.providers_table.horizontalHeaderItem(i).text() for i in range(5)]
    assert prov_headers == [
        "Provider Name",
        "Repository",
        "Voices in Catalog",
        "Status",
        "Actions",
    ]
    assert "License" not in prov_headers
    assert dlg.providers_table.rowCount() >= 2
    # Check default providers are present
    prov_names = [dlg.providers_table.item(r, 0).text() for r in range(dlg.providers_table.rowCount())]
    assert any("Piper" in name for name in prov_names)
    assert any("Sherpa" in name for name in prov_names)

    # Check that repo URL is clean, non-editable text
    repo_item = dlg.providers_table.item(0, 1)
    assert not (repo_item.flags() & Qt.ItemIsEditable)
    assert "github.com" in repo_item.text()

    # Check status toggle button
    status_w = dlg.providers_table.cellWidget(0, 3)
    btn_status = status_w.findChild(QPushButton)
    assert "Connected" in btn_status.text()
    btn_status.click()
    btn_disconnected = dlg.providers_table.cellWidget(0, 3).findChild(QPushButton)
    assert "Disconnected" in btn_disconnected.text()
    btn_disconnected.click()
    btn_reconnected = dlg.providers_table.cellWidget(0, 3).findChild(QPushButton)
    assert "Connected" in btn_reconnected.text()

    # Check repository column contains clickable hyperlink
    repo_w = dlg.providers_table.cellWidget(0, 1)
    lbl = repo_w.findChild(QLabel)
    assert lbl is not None
    assert "<a href=" in lbl.text()
    assert lbl.openExternalLinks() is True

    # Check actions widget contains Source and Delete buttons
    act_w = dlg.providers_table.cellWidget(0, 4)
    btns = act_w.findChildren(QPushButton)
    assert len(btns) == 2
    assert "Source" in btns[0].text()
    assert "Delete" in btns[1].text()

    # Check the Reset Providers button exists
    assert hasattr(dlg, "btn_restore_all")
    assert "Reset Providers" in dlg.btn_restore_all.text()

    # Check 6 columns in Catalog (Gender col 2, Provider col 3)
    assert dlg.table.columnCount() == 6
    headers = [dlg.table.horizontalHeaderItem(i).text() for i in range(6)]
    assert headers == [
        "Voice / Speaker",
        "Language / Accent",
        "Gender",
        "Provider",
        "Size",
        "Action",
    ]

    # Check action buttons exist and toggle based on active tab
    assert hasattr(dlg, "btn_open_folder")
    assert hasattr(dlg, "btn_guide")
    assert not hasattr(dlg, "btn_add_provider")

    # Initially on Catalog tab (index 0): open folder & guide visible
    dlg.tabs.setCurrentIndex(0)
    assert not dlg.btn_open_folder.isHidden()
    assert not dlg.btn_guide.isHidden()

    # Switch to Providers tab (index 1): open folder & guide hidden
    dlg.tabs.setCurrentIndex(1)
    assert dlg.btn_open_folder.isHidden()
    assert dlg.btn_guide.isHidden()

    dlg.close()


def test_add_provider_dialog(qapp, tmp_path: Path):
    """Test streamlined AddProviderDialog with live detection and essential fields."""
    from PySide6.QtCore import QSettings
    from readgoblin.ui.add_provider_dialog import AddProviderDialog

    settings = QSettings("ReadGoblin", "ReadGoblin")
    settings.remove("custom_voice_providers")

    # Create a local directory with 2 dummy ONNX voices
    vdir = tmp_path / "custom_voices"
    vdir.mkdir()
    (vdir / "voice1.onnx").write_bytes(b"123")
    (vdir / "voice1.onnx.json").write_text("{}", encoding="utf-8")
    (vdir / "voice2.onnx").write_bytes(b"456")

    dlg = AddProviderDialog()
    # Initially default status and default repository
    assert "Enter a model source" in dlg.lbl_status.text()
    assert dlg.repo_input.text() == "Third-party Repo"

    # Enter provider name and folder path
    dlg.name_input.setText("My Local Lab")
    dlg.source_input.setText(str(vdir))

    # Live inspection should detect 2 .onnx models
    assert "Found 2 compatible" in dlg.lbl_status.text()

    # Test web link inspection
    dlg.source_input.setText("https://huggingface.co/my-lab/piper-models")
    assert "Online model source" in dlg.lbl_status.text()

    # Test custom repo
    dlg.repo_input.setText("https://github.com/my-lab/piper-models")

    # Save provider
    emitted_provs = []
    dlg.provider_added.connect(lambda p: emitted_provs.append(p))
    dlg._on_save()

    assert len(emitted_provs) == 1
    assert emitted_provs[0].name == "My Local Lab"
    assert emitted_provs[0].github_url == "https://github.com/my-lab/piper-models"
    assert emitted_provs[0].source_path == "https://huggingface.co/my-lab/piper-models"
    dlg.close()

    settings.remove("custom_voice_providers")


def test_custom_voices_guide_dialog(qapp, tmp_path: Path):
    """Test CustomVoicesGuideDialog initialization, hyperlink in Step 2, and Got it button."""
    from readgoblin.ui.voice_manager_dialog import CustomVoicesGuideDialog

    dlg = CustomVoicesGuideDialog(voices_dir=tmp_path)
    assert "Custom Voices Guide" in dlg.windowTitle()
    # Check that open folder is no longer a bottom QPushButton
    buttons = dlg.findChildren(QPushButton)
    assert not any("Open Voices Folder" in b.text() for b in buttons)
    assert any("Got it!" in b.text() for b in buttons)

    # Test link activation triggers folder creation/opening
    dlg._on_link_activated("open-folder")
    assert tmp_path.exists()
    dlg.close()


def test_provider_enable_disable_and_filter():
    """Test toggling provider enable/disable status and its effect on catalog filtering."""
    from readgoblin.speech.voice_catalog import (
        filter_catalog,
        is_provider_enabled,
        restore_all_provider_defaults,
        set_provider_enabled,
    )

    restore_all_provider_defaults()
    # Initial state should be enabled
    assert is_provider_enabled("piper") is True
    initial_voices = filter_catalog(only_enabled=True)
    assert len(initial_voices) >= 40

    # Disable Piper
    set_provider_enabled("piper", False)
    assert is_provider_enabled("piper") is False

    # Filtered catalog should no longer contain Piper voices
    filtered_voices = filter_catalog(only_enabled=True)
    assert not any("piper" in v.provider.lower() for v in filtered_voices)
    # Sherpa voices should still be present
    assert any("sherpa" in v.provider.lower() for v in filtered_voices)

    # Re-enable Piper
    set_provider_enabled("piper", True)
    assert is_provider_enabled("piper") is True
    re_enabled_voices = filter_catalog(only_enabled=True)
    assert any("piper" in v.provider.lower() for v in re_enabled_voices)


def test_provider_source_url_and_restore_all(qapp):
    """Test getting, setting, and restoring provider model source URLs, and restore all defaults."""
    from readgoblin.speech.voice_catalog import (
        BUILTIN_PROVIDERS,
        get_provider_source_url,
        is_provider_enabled,
        is_provider_source_modified,
        restore_all_provider_defaults,
        set_provider_enabled,
        set_provider_source_url,
    )
    from readgoblin.ui.edit_provider_source_dialog import EditProviderSourceDialog

    # Initial factory URL
    factory_url = get_provider_source_url("piper")
    assert "huggingface.co" in factory_url
    assert not is_provider_source_modified("piper")

    # Set custom source URL
    custom_url = "https://huggingface.co/my-mirror/piper-voices"
    set_provider_source_url("piper", custom_url)
    assert get_provider_source_url("piper") == custom_url
    assert is_provider_source_modified("piper") is True

    # Test EditProviderSourceDialog UI
    prov = BUILTIN_PROVIDERS[0]  # Piper
    dlg = EditProviderSourceDialog(prov)
    assert dlg.source_input.text() == custom_url
    assert dlg.btn_restore.isEnabled() is True

    # Click restore in dialog
    dlg.btn_restore.click()
    assert dlg.source_input.text() == factory_url
    assert dlg.btn_restore.isEnabled() is False
    dlg.close()

    # Disable provider and modify source again to test restore_all_provider_defaults
    set_provider_enabled("piper", False)
    set_provider_source_url("piper", "https://example.com/mirror")
    assert is_provider_enabled("piper") is False

    restore_all_provider_defaults()
    assert is_provider_enabled("piper") is True
    assert get_provider_source_url("piper") == factory_url
    assert not is_provider_source_modified("piper")


def test_delete_provider_and_restore(tmp_path: Path):
    """Test deleting a provider, removing its voices from disk, and restoring with restore_all_provider_defaults."""
    from readgoblin.speech.voice_catalog import (
        delete_provider,
        get_all_providers,
        get_full_catalog,
        is_voice_installed,
        restore_all_provider_defaults,
    )

    restore_all_provider_defaults()

    # Pre-create dummy voice files for a Piper voice
    dummy_onnx = tmp_path / "es_ES-davefx-medium.onnx"
    dummy_json = tmp_path / "es_ES-davefx-medium.onnx.json"
    dummy_onnx.write_bytes(b"dummy")
    dummy_json.write_text("{}", encoding="utf-8")
    assert is_voice_installed("es_ES-davefx-medium", tmp_path) is True

    # Delete Piper provider
    deleted_count = delete_provider("piper", tmp_path)
    assert deleted_count >= 1
    assert not dummy_onnx.exists()
    assert not dummy_json.exists()
    assert is_voice_installed("es_ES-davefx-medium", tmp_path) is False

    # Check Piper is excluded from providers and catalog
    prov_ids = [p.id for p in get_all_providers()]
    assert "piper" not in prov_ids
    assert "sherpa" in prov_ids

    catalog_voices = get_full_catalog()
    assert not any("piper" in v.provider.lower() for v in catalog_voices)
    assert any("sherpa" in v.provider.lower() for v in catalog_voices)

    # Test restoring all defaults restores Piper and its catalog
    restore_all_provider_defaults()
    restored_prov_ids = [p.id for p in get_all_providers()]
    assert "piper" in restored_prov_ids
    assert "sherpa" in restored_prov_ids

    restored_catalog = get_full_catalog()
    assert any("piper" in v.provider.lower() for v in restored_catalog)


def test_voice_manager_dialog_delete_action(qapp, tmp_path: Path):
    """Test clicking Delete button in VoiceManagerDialog triggers confirmation, provider removal, and full restoration."""
    from unittest.mock import patch
    from PySide6.QtWidgets import QMessageBox
    from readgoblin.speech.voice_catalog import restore_all_provider_defaults
    from readgoblin.ui.voice_manager_dialog import VoiceManagerDialog

    restore_all_provider_defaults()
    dlg = VoiceManagerDialog(voices_dir=tmp_path)
    dlg.tabs.setCurrentIndex(1)

    initial_row_count = dlg.providers_table.rowCount()
    assert initial_row_count == 2

    # Click delete on row 0 with Yes confirmation
    deleted_prov_name = dlg.providers_table.item(0, 0).text()
    act_w = dlg.providers_table.cellWidget(0, 4)
    btns = act_w.findChildren(QPushButton)
    btn_delete = next(b for b in btns if "Delete" in b.text())

    with patch.object(QMessageBox, "question", return_value=QMessageBox.Yes):
        btn_delete.click()

    assert dlg.providers_table.rowCount() == initial_row_count - 1
    remaining_names = [dlg.providers_table.item(r, 0).text() for r in range(dlg.providers_table.rowCount())]
    assert deleted_prov_name not in remaining_names

    # Click Reset Providers with Yes confirmation
    with patch.object(QMessageBox, "question", return_value=QMessageBox.Yes):
        dlg.btn_restore_all.click()

    assert dlg.providers_table.rowCount() == initial_row_count
    restored_names = [dlg.providers_table.item(r, 0).text() for r in range(dlg.providers_table.rowCount())]
    assert deleted_prov_name in restored_names

    # Check status of restored providers is Connected
    for r in range(dlg.providers_table.rowCount()):
        status_btn = dlg.providers_table.cellWidget(r, 3).findChild(QPushButton)
        assert "Connected" in status_btn.text()

    # Check catalog table reflects the full catalog
    assert dlg.table.rowCount() == len(DEFAULT_VOICE_CATALOG)
    dlg.close()
    restore_all_provider_defaults()


def test_dialog_close_does_not_cancel_download(qapp, tmp_path: Path):
    """Test that closing VoiceManagerDialog does not cancel an active voice download."""
    from PySide6.QtWidgets import QProgressBar
    from readgoblin.ui.voice_manager_dialog import (
        VoiceManagerDialog,
        _reset_voice_download_manager,
        get_voice_download_manager,
    )

    _reset_voice_download_manager()
    manager = get_voice_download_manager()

    voice = DEFAULT_VOICE_CATALOG[0]
    dlg = VoiceManagerDialog(voices_dir=tmp_path)

    # Mock download worker run method so it doesn't actually hit the network
    with patch.object(VoiceDownloadWorker, "start"):
        dlg._start_download(voice)
        assert manager.is_downloading(voice.id)
        worker = manager._workers[voice.id]
        assert worker._is_cancelled is False

        # Close the dialog
        dlg.close()

        # Download MUST still be running in the manager and worker MUST NOT be cancelled
        assert manager.is_downloading(voice.id)
        assert worker._is_cancelled is False

        # Re-open dialog while download is still running
        dlg2 = VoiceManagerDialog(voices_dir=tmp_path)

        # Find row for this voice and verify action widget has a QProgressBar, not a Download button
        pbar_found = False
        for r in range(dlg2.table.rowCount()):
            cell_w = dlg2.table.cellWidget(r, 5)
            if cell_w:
                pbar = cell_w.findChild(QProgressBar, f"pbar_{voice.id}")
                if pbar is not None:
                    pbar_found = True
                    break
        assert pbar_found, f"Expected QProgressBar for downloading voice {voice.id} in reopened dialog"

        dlg2.close()

    _reset_voice_download_manager()


def test_main_window_voice_download_integration(qapp, tmp_path: Path, monkeypatch):
    """Test MainWindow handles background download completion and cleanup on exit."""
    from PySide6.QtGui import QCloseEvent
    from readgoblin.ui.main_window import MainWindow
    from readgoblin.ui.voice_manager_dialog import (
        _reset_voice_download_manager,
        get_voice_download_manager,
    )

    _reset_voice_download_manager()
    monkeypatch.setattr("readgoblin.speech.voices.get_voices_dir", lambda: tmp_path)

    win = MainWindow()
    manager = get_voice_download_manager()

    refreshed = []
    monkeypatch.setattr(win, "_refresh_voices", lambda: refreshed.append(True))

    # Simulate background download completion
    manager.download_completed.emit("test_voice_1", True, "")
    assert len(refreshed) == 1
    assert "VOICE INSTALLED" in win.lbl_status.text()

    # Simulate closeEvent cleans up manager
    with patch.object(manager, "cancel_all") as mock_cancel:
        event = QCloseEvent()
        win.closeEvent(event)
        assert mock_cancel.called

    win.close()
    _reset_voice_download_manager()


def test_voice_manager_installed_and_connected_colors_adapt_to_theme(qapp, tmp_path):
    """Installed label and connected pill use stylesheet role/variant (no inline colors)."""
    from PySide6.QtWidgets import QLabel, QPushButton

    from readgoblin.speech.voice_catalog import DEFAULT_VOICE_CATALOG
    from readgoblin.ui.theme import get_theme_stylesheet
    from readgoblin.ui.theme_tokens import get_tokens

    voice = DEFAULT_VOICE_CATALOG[0]
    (tmp_path / f"{voice.id}.onnx").write_bytes(b"dummy")
    (tmp_path / f"{voice.id}.onnx.json").write_bytes(b"dummy")

    dlg = VoiceManagerDialog(voices_dir=tmp_path)
    dlg.catalog = [voice]
    dlg._populate_catalog_table()
    dlg._populate_providers_table()

    lbl = dlg.table.cellWidget(0, 5).findChild(QLabel)
    assert lbl is not None
    assert lbl.property("role") == "ok"
    assert lbl.styleSheet() == ""

    btn = dlg.providers_table.cellWidget(0, 3).findChild(QPushButton)
    assert btn is not None
    assert btn.property("variant") == ("pill-ok" if "Connected" in btn.text() else "pill-off")
    assert btn.styleSheet() == ""

    for dark in (True, False):
        sheet = get_theme_stylesheet(dark)
        assert get_tokens(dark)["okText"] in sheet
        assert 'QPushButton[variant="pill-ok"]' in sheet
    dlg.close()


def test_voice_manager_dialog_done_does_not_warn_on_double_disconnect(qapp, tmp_path):
    """Verify closing and subsequently calling done/reject on VoiceManagerDialog does not emit PySide6 disconnect warnings."""
    import warnings

    with warnings.catch_warnings(record=True) as captured:
        warnings.simplefilter("always")
        dlg = VoiceManagerDialog(voices_dir=tmp_path)
        dlg.show()
        qapp.processEvents()
        assert dlg._signals_connected is True

        # Close the dialog, which triggers done() and sets _signals_connected to False
        dlg.close()
        qapp.processEvents()
        assert dlg._signals_connected is False

        # Explicitly call done(0) again to simulate secondary close/reject paths
        dlg.done(0)
        qapp.processEvents()

        # Check that no RuntimeWarning contains "Failed to disconnect"
        disconnect_warnings = [
            str(w.message) for w in captured
            if issubclass(w.category, RuntimeWarning) and "Failed to disconnect" in str(w.message)
        ]
        assert disconnect_warnings == [], f"Unexpected disconnect warnings: {disconnect_warnings}"


def test_deleting_custom_provider_never_uninstalls_official_voices(monkeypatch):
    """A custom provider with a short or generic name must not claim the official catalog voices."""
    import readgoblin.speech.voice_catalog as vc

    removed = []
    monkeypatch.setattr(vc, "uninstall_voice", lambda vid, d=None: removed.append(vid) or True)

    def custom(name):
        return vc.VoiceProvider(id="custom-1", name=name, github_url="", license="MIT", description="",
                                is_custom=True, source_type="web", source_path="")

    for name in ("a", "Piper", "Sherpa", "ONNX", "Piper (Rhasspy / Nabu Casa)"):
        removed.clear()
        monkeypatch.setattr(vc, "load_custom_providers", lambda name=name: [custom(name)])
        assert vc.uninstall_provider_voices("custom-1") == 0
        assert removed == []


def test_provider_enabled_check_uses_exact_provider_match(monkeypatch):
    import readgoblin.speech.voice_catalog as vc

    monkeypatch.setattr(vc, "get_deleted_providers", lambda: {"custom-1"})
    monkeypatch.setattr(
        vc,
        "load_custom_providers",
        lambda: [vc.VoiceProvider(id="custom-1", name="a", github_url="", license="MIT", description="",
                                  is_custom=True, source_type="web", source_path="")],
    )
    # Deleted custom provider "a" must not hide official voices, but still hides its own.
    assert vc.is_voice_provider_enabled("Piper (Rhasspy / Nabu Casa)") is True
    assert vc.is_voice_provider_enabled("a") is False


def test_uninstall_keeps_config_of_locked_model_in_subfolder(tmp_path, monkeypatch):
    """If the model in a subfolder cannot be removed (locked), its config file is kept."""
    import pathlib

    from readgoblin.speech.voice_catalog import uninstall_voice

    sub = tmp_path / "sub"
    sub.mkdir()
    onnx = sub / "xx_XX-test-medium.onnx"
    cfg = sub / "xx_XX-test-medium.onnx.json"
    onnx.write_bytes(b"model")
    cfg.write_text("{}")

    real_unlink = pathlib.Path.unlink

    def fake_unlink(self, *args, **kwargs):
        if self.name.endswith(".onnx"):
            raise PermissionError("locked")
        return real_unlink(self, *args, **kwargs)

    monkeypatch.setattr(pathlib.Path, "unlink", fake_unlink)
    assert uninstall_voice("xx_XX-test-medium", tmp_path) is False
    assert onnx.is_file() and cfg.is_file()


def test_catalog_column_widths_do_not_change_with_the_filters(qapp, tmp_path):
    """Columns 1-4 are sized for the whole catalog, not for the rows a filter leaves on screen."""
    dlg = VoiceManagerDialog(voices_dir=tmp_path)
    widths = lambda: [dlg.table.columnWidth(c) for c in (1, 2, 3, 4)]  # noqa: E731
    all_languages = widths()

    for code in ("de", "en", "es"):
        index = dlg.lang_filter.findData(code)
        assert index >= 0
        dlg.lang_filter.setCurrentIndex(index)
        assert widths() == all_languages, f"widths changed when filtering by {code}"

    dlg.lang_filter.setCurrentIndex(0)
    assert widths() == all_languages
    dlg.close()


def test_reset_providers_resets_only_the_providers(qapp, tmp_path: Path):
    """Reset Providers restores provider defaults, removes custom providers and keeps voices and other settings."""
    from unittest.mock import patch

    from PySide6.QtWidgets import QMessageBox

    from readgoblin.app.settings import app_settings
    from readgoblin.speech import voice_catalog as vc
    from readgoblin.ui.voice_manager_dialog import VoiceManagerDialog

    vc.restore_all_provider_defaults()
    default_repo = vc.get_provider_repo_url("piper", "https://github.com/rhasspy/piper")
    voice_file = tmp_path / "es_ES-sample-medium.onnx"
    voice_file.write_bytes(b"model")
    (tmp_path / "es_ES-sample-medium.onnx.json").write_text("{}", encoding="utf-8")
    custom_dir = tmp_path / "my_voices"
    custom_dir.mkdir()

    vc.set_provider_enabled("sherpa", False)
    vc.set_provider_repo_url("piper", "https://example.org/fork")
    vc.set_provider_source_url("piper", "https://example.org/hub")
    vc.add_custom_provider(
        vc.VoiceProvider(
            id="my_folder", name="My folder", github_url="", license="", description="",
            is_custom=True, source_type="folder", source_path=str(custom_dir),
        )
    )
    app_settings().setValue(vc.SYSTEM_DISABLED_LANGUAGES_KEY, ["es"])
    app_settings().setValue("preferences/is_dark_theme", False)  # unrelated setting

    dlg = VoiceManagerDialog(voices_dir=tmp_path)
    assert "Reset Providers" in dlg.btn_restore_all.text()
    assert "Downloaded voices are kept" in dlg.btn_restore_all.toolTip()
    with patch.object(QMessageBox, "question", return_value=QMessageBox.Yes):
        dlg.btn_restore_all.click()

    assert vc.is_provider_enabled("sherpa")
    assert vc.get_provider_repo_url("piper", "https://github.com/rhasspy/piper") == default_repo
    assert "example.org" not in vc.get_provider_source_url("piper", "")
    assert vc.load_custom_providers() == []
    assert not app_settings().value(vc.SYSTEM_DISABLED_LANGUAGES_KEY)
    names = [dlg.providers_table.item(r, 0).text() for r in range(dlg.providers_table.rowCount())]
    assert "My folder" not in names
    # Nothing else is touched: downloaded voices, the user's own folder and other settings stay.
    assert voice_file.is_file() and (tmp_path / "es_ES-sample-medium.onnx.json").is_file()
    assert custom_dir.is_dir()
    assert str(app_settings().value("preferences/is_dark_theme")).lower() == "false"
    dlg.close()
    vc.restore_all_provider_defaults()


def test_reset_providers_does_nothing_when_not_confirmed(qapp, tmp_path: Path):
    from unittest.mock import patch

    from PySide6.QtWidgets import QMessageBox

    from readgoblin.speech import voice_catalog as vc
    from readgoblin.ui.voice_manager_dialog import VoiceManagerDialog

    vc.restore_all_provider_defaults()
    vc.set_provider_enabled("sherpa", False)
    dlg = VoiceManagerDialog(voices_dir=tmp_path)
    with patch.object(QMessageBox, "question", return_value=QMessageBox.No):
        dlg.btn_restore_all.click()
    assert not vc.is_provider_enabled("sherpa")
    dlg.close()
    vc.restore_all_provider_defaults()
