"""AI 推荐后端设置窗。

规则页「AI 设置」按钮弹出：填写 provider / base_url / api_key / model，
保存到 ``%APPDATA%\\SmartOrganizer\\ai_config.json``（由 core.ai_advisor 决定），
保存后 ``suggest_rules`` 立刻生效。没填 api_key 时自动用本地推荐（离线可用）。
"""

from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QComboBox,
    QDialog,
    QDialogButtonBox,
    QFormLayout,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QSpinBox,
    QVBoxLayout,
    QWidget,
)

from core.ai_advisor import AIConfig, load_config, save_config


class AISettingsDialog(QDialog):
    """AI 后端配置小窗。用户点「保存」时写配置文件并关闭。"""

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setWindowTitle("AI 设置 | AI Settings")
        self.setMinimumWidth(440)
        self.setModal(True)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(20, 20, 20, 16)
        layout.setSpacing(14)

        form = QFormLayout()
        form.setSpacing(10)

        self.provider_combo = QComboBox()
        self.provider_combo.addItem("本地推荐（离线，默认） | Local (offline)", "local")
        self.provider_combo.addItem("大模型（OpenAI 兼容接口） | LLM (OpenAI-compatible)", "openai")
        self.provider_combo.addItem("固定示例（调试用） | Mock (debug)", "mock")
        form.addRow("推荐方式 | Provider", self.provider_combo)

        self.base_edit = QLineEdit()
        self.base_edit.setPlaceholderText("如 https://api.deepseek.com/v1 | e.g. https://api.deepseek.com/v1")
        form.addRow("接口地址 | Base URL", self.base_edit)

        self.key_edit = QLineEdit()
        self.key_edit.setEchoMode(QLineEdit.EchoMode.Password)
        self.key_edit.setPlaceholderText("sk-...（只保存在本机） | stored locally only")
        form.addRow("API Key", self.key_edit)

        self.model_edit = QLineEdit()
        self.model_edit.setPlaceholderText("如 deepseek-chat | e.g. deepseek-chat")
        form.addRow("模型 | Model", self.model_edit)

        self.timeout_spin = QSpinBox()
        self.timeout_spin.setRange(5, 120)
        self.timeout_spin.setSuffix(" 秒 | s")
        form.addRow("超时 | Timeout", self.timeout_spin)

        layout.addLayout(form)

        note = QLabel(
            "不配 Key 也能用：推荐自动走本地算法，离线可用。\n"
            "填好大模型后，大模型不可用时也会自动降级到本地推荐。\n"
            "Key 只写入本机配置（%APPDATA%\\SmartOrganizer\\ai_config.json），不会上传或提交。"
        )
        note.setStyleSheet("color: #8a93a5; font-size: 12px;")
        note.setWordWrap(True)
        layout.addWidget(note)

        buttons = QDialogButtonBox(
            QDialogButtonBox.StandardButton.Save | QDialogButtonBox.StandardButton.Cancel
        )
        buttons.button(QDialogButtonBox.StandardButton.Save).setText("保存 | Save")
        buttons.button(QDialogButtonBox.StandardButton.Cancel).setText("取消 | Cancel")
        buttons.accepted.connect(self._on_save)
        buttons.rejected.connect(self.reject)
        row = QHBoxLayout()
        row.addStretch()
        row.addWidget(buttons)
        layout.addLayout(row)

        self._load()

    # ---------------- 内部 ----------------
    def _load(self) -> None:
        cfg = load_config()
        idx = self.provider_combo.findData(cfg.provider)
        self.provider_combo.setCurrentIndex(idx if idx >= 0 else 0)
        self.base_edit.setText(cfg.base_url)
        self.key_edit.setText(cfg.api_key)
        self.model_edit.setText(cfg.model)
        self.timeout_spin.setValue(max(5, int(cfg.timeout or 20)))

    def _on_save(self) -> None:
        cfg = AIConfig(
            provider=str(self.provider_combo.currentData()),
            base_url=self.base_edit.text().strip(),
            api_key=self.key_edit.text().strip(),
            model=self.model_edit.text().strip(),
            timeout=int(self.timeout_spin.value()),
        )
        try:
            path = save_config(cfg)
        except OSError as exc:
            from PySide6.QtWidgets import QMessageBox

            QMessageBox.warning(self, "保存失败 | Save Failed", str(exc))
            return
        self.saved_path = path
        self.accept()
